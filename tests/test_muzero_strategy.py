"""MuZero as a service strategy: features match training, decisions are
deterministic and valid, and it runs through the same engine as every
other strategy. Uses the model committed in models/muzero_multi_asset."""

import os

import numpy as np
import pandas as pd
import pytest
import sqlalchemy as sa

from src.service.config import PortfolioConfig
from src.service.daily import backfill
from src.service.market_data import PriceHistory
from src.service.muzero_strategy import MuZeroStrategy, has_model
from src.service.store import SCHEMA_VERSION, Store
from src.service.strategies import InsufficientHistory, StrategyContext, get_strategy
from tests.test_service import TICKERS, FakeMarket, after_close, synthetic_prices

pytestmark = pytest.mark.skipif(not has_model(), reason="MuZero model files not present")

RAW = "data/raw/raw_data_SPY_EFA_EEM_IEF_TLT_GLD_2010-01-01_2026-01-01.csv"
PROCESSED = "data/processed/multi_asset/test_data.csv"


@pytest.fixture(scope="module")
def muzero():
    return get_strategy("muzero")


def holdings(**weights):
    return pd.Series({t: weights.get(t, 0.0) for t in TICKERS})


def test_observation_has_the_trained_shape_and_ends_with_holdings(muzero):
    history = synthetic_prices(300)
    obs = muzero.observation(history, holdings(SPY=0.6, TLT=0.4))
    n = len(TICKERS)
    assert obs.shape == (60, n * len(muzero.feature_cols) + n)
    assert obs.dtype == np.float32 and np.isfinite(obs).all()
    spy, tlt = muzero.required_tickers.index("SPY"), muzero.required_tickers.index("TLT")
    assert (obs[:, -n + spy] == pytest.approx(0.6)) and (obs[:, -n + tlt] == pytest.approx(0.4))


def test_decisions_are_deterministic_and_only_use_past_bars(muzero):
    history = synthetic_prices(300)
    day = history.close.index[-20].date()
    first = muzero.decide(history.up_to(day), holdings())
    assert muzero.decide(history.up_to(day), holdings()) == first
    # Changing a later day's bars cannot change the decision.
    future = {k: v.copy() for k, v in history.bars.items()}
    future["high"].iloc[-10:] *= 1.5
    assert muzero.decide(PriceHistory(history.adjusted, history.close, future).up_to(day), holdings()) == first


@pytest.mark.parametrize("action", range(9))
def test_every_action_gives_long_only_weights(muzero, action):
    weights = muzero.action_weights(action, synthetic_prices(300).adjusted)
    assert (weights >= -1e-12).all() and weights.sum() <= 1 + 1e-9
    assert weights.sum() == pytest.approx(0.0 if action == 0 else 1.0)


def test_target_weights_are_indexed_like_the_prices(muzero):
    history = synthetic_prices(300)
    weights = muzero.target_weights(history.adjusted, StrategyContext(history, holdings()))
    assert list(weights.index) == list(history.adjusted.columns)


def test_it_refuses_other_assets_and_missing_bars(muzero):
    history = synthetic_prices(300)
    with pytest.raises(ValueError, match="trades exactly"):
        part = history.select(TICKERS[:5])
        muzero.target_weights(part.adjusted, StrategyContext(part, holdings()))
    with pytest.raises(InsufficientHistory, match="daily bars"):
        no_bars = PriceHistory(history.adjusted, history.close)
        muzero.target_weights(no_bars.adjusted, StrategyContext(no_bars, holdings()))
    with pytest.raises(ValueError, match="trained on exactly"):
        PortfolioConfig(strategy="muzero", tickers=("SPY", "TLT")).validate()


def test_a_muzero_backtest_reproduces_its_backfill_ledger(settings_for_muzero):
    from src.service.backtest import run_backtest

    settings = settings_for_muzero
    market = FakeMarket(synthetic_prices(330))
    store = Store(settings.database_url)
    days = market.full.close.index[-25:]
    backfill(store, settings, market, days[0].date(), now=after_close(days[-1].date()))

    result = run_backtest(store.portfolio_config("muzero"), days[0].date(), days[-1].date(), store,
                          market_data=None)  # prices and bars from the cache only
    live = [row["equity"] for row in store.equity_curve("muzero")]
    assert [row["equity"] for row in result["curve"]] == pytest.approx(live, rel=1e-12)


@pytest.fixture
def settings_for_muzero(tmp_path):
    from src.service.config import Settings

    return Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS, strategies=("muzero",))


def test_bars_are_cached_and_a_version_3_database_gains_the_table(tmp_path):
    url = f"sqlite:///{tmp_path / 'v3.db'}"
    Store(url)
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.execute(sa.text("DROP TABLE bars"))
        conn.execute(sa.text("UPDATE schema_info SET version = 3"))
    store = Store(url)
    history = synthetic_prices(5)
    store.save_prices(history.adjusted, history.close, history.bars)
    loaded = store.load_bars(TICKERS, "2000-01-01", "2100-01-01")
    pd.testing.assert_frame_equal(loaded["high"], history.bars["high"][list(TICKERS)], check_names=False,
                                  check_freq=False)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version FROM schema_info")).scalar() == SCHEMA_VERSION


@pytest.mark.skipif(not (os.path.exists(RAW) and os.path.exists(PROCESSED)),
                    reason="needs the downloaded and processed multi_asset dataset")
def test_features_match_the_training_pipeline():
    """The service rebuilds the agent's inputs from daily bars; they must match
    the processed dataset the model was evaluated on."""
    raw = pd.read_csv(RAW, parse_dates=["date"])
    wide = {c: raw.pivot(index="date", columns="tic", values=c) for c in ("open", "high", "low", "close", "volume")}
    history = PriceHistory(wide["close"], wide["close"], {k: wide[k] for k in ("open", "high", "low", "volume")})
    processed = pd.read_csv(PROCESSED, parse_dates=["date"])
    strategy = MuZeroStrategy()
    dates = sorted(processed["date"].unique())
    for day in dates[250::60] + [dates[-1]]:
        past = history.up_to(pd.Timestamp(day).date())
        for ticker in strategy.required_tickers:
            mine = strategy.asset_features(past, ticker).iloc[-1]
            ref = processed[(processed["date"] == day) & (processed["tic"] == ticker)].iloc[0]
            assert np.abs(mine.to_numpy() - ref[strategy.feature_cols].to_numpy(float)).max() < 0.01


def test_it_is_listed_first_and_described(muzero):
    from src.service.strategies import all_strategies, describe

    assert next(iter(all_strategies())) == "muzero"
    info = describe(muzero)
    assert info["kind"] == "learned" and info["required_tickers"] == sorted(TICKERS)
    assert info["model"]["trained_until"] == "2021-03-12"
    assert info["params"] == {"seed": 1, "simulations": 150}
    assert {p["name"] for p in info["param_spec"]} == {"seed", "simulations"}
    assert PortfolioConfig(strategy="muzero", tickers=TICKERS).validate()


def test_settings_are_checked_pinned_and_each_loaded_once():
    with pytest.raises(ValueError, match="between"):
        get_strategy("muzero", params={"seed": 9})
    with pytest.raises(ValueError, match="whole number"):
        get_strategy("muzero", params={"simulations": 2.5})
    # An existing portfolio that named "muzero" without settings trades seed 1 with 150 searches.
    pinned = PortfolioConfig(strategy="muzero", tickers=TICKERS).pinned()
    assert pinned.strategy_params == {"seed": 1, "simulations": 150}
    assert get_strategy("muzero", params={"seed": 1, "simulations": 150}) is get_strategy("muzero")
    seed2 = get_strategy("muzero", params={"seed": 2})
    assert seed2 is get_strategy("muzero", params={"seed": 2, "simulations": 150})
    assert seed2.model_dir.endswith("seed_2")


def test_seeds_are_different_networks_and_no_search_takes_the_networks_first_choice():
    import torch

    history = synthetic_prices(300)
    obs_history, held = history.up_to(history.close.index[-1].date()), holdings()
    nets = [get_strategy("muzero", params={"seed": k})._load_agent().network for k in (1, 2, 3)]
    first = [next(n.parameters()).detach() for n in nets]
    assert not torch.equal(first[0], first[1]) and not torch.equal(first[1], first[2])

    plain = get_strategy("muzero", params={"simulations": 0})
    agent = plain._load_agent()
    obs = torch.FloatTensor(plain.observation(obs_history, held)).unsqueeze(0)
    with torch.no_grad():
        logits, _ = agent.network.prediction(agent.network.representation(obs))
    assert plain.decide(obs_history, held) == int(logits.argmax())


def test_a_model_folder_in_the_old_flat_layout_still_loads_as_seed_1(tmp_path):
    import shutil

    from src.service.muzero_strategy import MODEL_DIR, available_seeds

    for name in ("config.json", "muzero.pth"):
        shutil.copy(os.path.join(MODEL_DIR, "seed_1", name), tmp_path / name)
    assert available_seeds(str(tmp_path)) == [1] and has_model(str(tmp_path))
    flat = MuZeroStrategy(str(tmp_path))
    assert flat.model_dir == str(tmp_path) and flat.params == {"seed": 1, "simulations": 150}
