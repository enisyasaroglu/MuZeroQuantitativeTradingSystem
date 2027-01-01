"""
Downloads what MuZero version four needs, once (docs/evaluations/muzero_v4.md):

    python -m scripts.muzero_v4_data

Saved: every stock's daily returns with dividends, its cheapness score at each month-end
(from filings public by then), SPY, the T-bill rate and two economic series.
"""

import sys
from datetime import date

import pandas as pd

from src.service.alternative import fred_fetcher
from src.service.fundamentals import Edgar
from src.service.market_data import YahooMarketData
from src.service.universe import INSTRUMENTS
from src.service.valuation import fetch_facts
from src.service.valuation_backtest import month_ends, scores_on, yield_panel

PANEL, SERIES = "data/raw/muzero_v4/panel.pkl", ["BAA10Y", "VIXCLS"]
FIRST, FIRST_SCORE, END = "2008-01-01", "2011-06-01", "2026-12-24"  # SEC's figures start in 2009


def main():
    stocks, failed = [i for i in INSTRUMENTS if i.kind == "stock"], []

    def note(line):
        print(line, flush=True)
        if "download failed" in line:
            failed.append(line)
    facts = fetch_facts(Edgar(), stocks, note)
    if len(failed) > 0.02 * len(stocks):  # failed downloads must not pass for a test on fewer stocks
        sys.exit(f"{len(failed)} stocks' SEC downloads failed. Run it again.")
    prices = YahooMarketData().history(sorted(facts) + ["SPY"], date.fromisoformat(FIRST), date.fromisoformat(END))
    days, sectors = prices.close.index, {i.ticker: i.sector for i in stocks}
    dates = [pd.Timestamp(d) for d in month_ends(days)][:-1]  # December 2026 has not ended
    yields = yield_panel(facts, prices.close, prices.splits, sectors, dates)
    scores = pd.DataFrame({d: scores_on(yields, dates, i, sectors) for i, d in enumerate(dates)
                           if d >= pd.Timestamp(FIRST_SCORE)}).T.reindex(columns=sorted(facts))
    fetch = fred_fetcher()
    economy = pd.DataFrame({s: fetch(s, "1999-01-01", END).reindex(days).ffill() for s in SERIES})
    cash = fetch("DTB3", "1999-01-01", END).reindex(days).ffill().shift(1).bfill() / 100 / 252
    returns = prices.adjusted.pct_change(fill_method=None).iloc[1:]
    pd.to_pickle({"returns": returns[sorted(facts)], "spy": returns["SPY"], "scores": scores,
                  "economy": economy.iloc[1:], "cash": cash.iloc[1:]}, PANEL)
    print(len(returns), "days;", len(facts), "stocks; scored:",
          scores.notna().sum(axis=1).iloc[[0, 7, 43, -1]].to_dict())


if __name__ == "__main__":
    main()
