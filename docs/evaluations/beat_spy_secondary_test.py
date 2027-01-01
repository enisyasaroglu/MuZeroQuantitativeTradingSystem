"""Pre-registered secondary test: scale each candidate's daily returns to SPY's volatility,
borrowing the extra exposure at the T-bill rate + 1%/year, and compare CAGR with SPY's."""
import json
import sys

import numpy as np
import pandas as pd

from src.service.evaluation import (BENCHMARK, TRADING_DAYS, EvaluationSpec, daily_returns, load_snapshot,
                                    simulate)
from src.service.store import Store
from src.service.strategies import get_strategy

spec_file, report_file, db = sys.argv[1:4]
spec = EvaluationSpec.from_dict(json.load(open(spec_file)))
report = json.load(open(report_file))
history, rf = load_snapshot(report["provenance"]["snapshot"])
days = history.close.index[history.close.index >= pd.Timestamp(spec.start)]
days = days[days <= pd.Timestamp(spec.end)]
rf = rf.reindex(days).fillna(0.0)
history = history.with_cash_rate(rf * TRADING_DAYS)
store = Store(db)
spy = history.adjusted[BENCHMARK].loc[days]
bench = (spy / spy.iloc[0]).pct_change().fillna(0.0)


def cagr(r):
    return float((1 + r).prod() ** (TRADING_DAYS / len(r)) - 1)


target = bench.std()
print(f"SPY: CAGR {cagr(bench):+.2%}, volatility {target * np.sqrt(TRADING_DAYS):.1%}")
for item in spec.strategies:
    config = spec.config(item, 1.0, item.params)
    r = daily_returns(simulate(config, history, days, store, get_strategy(item.strategy, store, item.params)),
                      spec.initial_cash)
    k = target / r.std()
    borrow = (k - 1) * (rf + 0.01 / TRADING_DAYS) if k > 1 else 0.0
    scaled = k * r - borrow
    print(f"{item.label}: CAGR {cagr(r):+.2%} -> scaled x{k:.2f}: CAGR {cagr(scaled):+.2%} "
          f"(beats SPY: {cagr(scaled) > cagr(bench)}), max drawdown scaled "
          f"{((1 + scaled).cumprod() / (1 + scaled).cumprod().cummax() - 1).min():.1%}")
