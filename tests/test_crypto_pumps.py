"""The crypto pump-short test (docs/evaluations/short_crypto_pumps.md), on made-up prices."""

import numpy as np
import pandas as pd
import pytest

from src.service import crypto_pump_backtest as cpb
from src.service.crypto_pump_backtest import Panel, Rules

DAYS = pd.date_range("2021-01-01", periods=300, freq="D")
SIGNAL = 240                       # the pump ends at this day's close


def panel(paths: dict, btc_falling=True, funding=0.0, highs: dict = None, opens: dict = None) -> Panel:
    """Coins with the given closes; each opens at the previous close and trades 1% above and below it."""
    close = pd.DataFrame(paths, index=DAYS)
    open_ = close.shift(1).fillna(close)
    for symbol, values in (opens or {}).items():
        for day, value in values.items():
            open_.loc[DAYS[day], symbol] = value
    high = np.maximum(open_, close) * 1.01
    for symbol, values in (highs or {}).items():
        for day, value in values.items():
            high.loc[DAYS[day], symbol] = value
    low = np.minimum(open_, close) * 0.99
    trend = np.linspace(60000, 20000, len(DAYS)) if btc_falling else np.linspace(20000, 60000, len(DAYS))
    return Panel(open_, high, low, close, pd.DataFrame(20e6, index=DAYS, columns=close.columns),
                 pd.DataFrame(funding, index=DAYS, columns=close.columns), pd.Series(trend, index=DAYS))


def flat_then_pump(rise=0.40, level=1.0):
    path = np.full(len(DAYS), level)
    path[SIGNAL - 2:SIGNAL + 1] = level * np.array([1 + rise / 3, 1 + 2 * rise / 3, 1 + rise])
    path[SIGNAL + 1:] = level * (1 + rise)
    return path


RULES = Rules(start=DAYS[220].date(), end=DAYS[-1].date())


def test_a_pump_is_shorted_at_the_next_open_and_held_ten_days():
    p = panel({"AUSDT": flat_then_pump(), "BUSDT": np.full(len(DAYS), 1.0)})
    result = cpb.run(p, RULES)
    (trade,) = result.trades
    assert trade.symbol == "AUSDT" and trade.entry_day == DAYS[SIGNAL + 1]
    assert trade.entry == pytest.approx(p.open.at[DAYS[SIGNAL + 1], "AUSDT"])
    assert trade.exit_day == DAYS[SIGNAL + 10] and trade.reason == "expired"


def test_the_stop_buys_back_at_16_percent_or_at_a_gap_open():
    entry = 1.40
    stopped = panel({"AUSDT": flat_then_pump()}, highs={"AUSDT": {SIGNAL + 3: entry * 1.20}})
    (trade,) = cpb.run(stopped, RULES).trades
    assert trade.reason == "stop" and trade.exit == pytest.approx(entry * 1.16)
    gapped = panel({"AUSDT": flat_then_pump()}, opens={"AUSDT": {SIGNAL + 3: entry * 1.30}},
                   highs={"AUSDT": {SIGNAL + 3: entry * 1.35}})
    (trade,) = cpb.run(gapped, RULES).trades
    assert trade.reason == "stop" and trade.exit == pytest.approx(entry * 1.30)


def test_at_most_ten_shorts_and_the_biggest_pumps_first():
    paths = {f"C{i:02d}USDT": flat_then_pump(rise=0.31 + 0.01 * i) for i in range(12)}
    trades = cpb.run(panel(paths), RULES).trades
    assert len(trades) == 10
    assert {t.symbol for t in trades} == {f"C{i:02d}USDT" for i in range(2, 12)}  # the two smallest left out


def test_shorts_receive_positive_funding_and_pay_costs():
    received = cpb.run(panel({"AUSDT": flat_then_pump()}, funding=0.001), RULES).trades[0]
    none = cpb.run(panel({"AUSDT": flat_then_pump()}, funding=0.0), RULES).trades[0]
    assert received.funding > 0 and none.funding == 0
    assert none.costs == pytest.approx(none.qty * none.entry * 0.001 + none.qty * none.exit * 0.001)


def test_no_shorts_while_bitcoin_is_above_its_200_day_average_unless_the_filter_is_off():
    rising = panel({"AUSDT": flat_then_pump()}, btc_falling=False)
    assert cpb.run(rising, RULES).trades == []
    from dataclasses import replace
    assert len(cpb.run(rising, replace(RULES, regime=False)).trades) == 1


def test_small_pumps_btc_eth_and_thin_coins_are_left_out():
    p = panel({"AUSDT": flat_then_pump(rise=0.20), "ETHUSDT": flat_then_pump(), "CUSDT": flat_then_pump()})
    p.volume.loc[:, "CUSDT"] = 1e6
    assert cpb.run(p, RULES).trades == []


def test_at_10x_a_10_percent_rise_loses_the_whole_margin():
    from dataclasses import replace
    entry = 1.40
    p = panel({"AUSDT": flat_then_pump()}, highs={"AUSDT": {SIGNAL + 2: entry * 1.11}})
    result = cpb.run(p, replace(RULES, leverage=10.0))
    (trade,) = result.trades
    assert trade.reason == "liquidated" and trade.pnl == pytest.approx(-trade.margin)
    assert trade.margin == pytest.approx(0.10, rel=0.01)   # 10% of the account


def test_the_control_shorts_every_coin_and_gains_when_they_all_fall():
    falling = {f"C{i}USDT": 100 * 0.99 ** np.arange(len(DAYS)) for i in range(3)}
    daily = cpb.control(panel(falling), RULES)
    on_days = daily[daily.index > DAYS[225]]
    assert (on_days > 0).all()
    assert on_days.iloc[5] == pytest.approx(0.01, abs=0.0005)   # about 1% a day, before small costs


def test_a_wiped_out_account_stops_at_zero_and_trades_no_more():
    from dataclasses import replace
    entry = 1.40
    p = panel({"AUSDT": flat_then_pump()}, highs={"AUSDT": {SIGNAL + 2: entry * 1.11}})
    result = cpb.run(p, replace(RULES, leverage=10.0, size=1.0))   # the whole account as margin
    assert result.equity.min() == 0.0 and result.equity.iloc[-1] == 0.0
    assert [t.reason for t in result.trades] == ["liquidated"]
