"""
Data and broker providers the service knows about, and their status.

Only Yahoo Finance (prices) and FRED (macro data, used by the research
pipeline) are wired today. The others are listed so the Data Integration
page shows the plan honestly: what each would add, which environment
variables it needs, and whether those are set. Keys are read from the
environment only, never stored in the database or sent to the browser.
"""

import os
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    category: str               # market data, broker, or both
    provides: str
    realtime: str
    env_vars: Tuple[str, ...]   # needed to enable it; empty = no key needed
    wired: bool                 # integration built and in use
    docs: str
    note: str = ""


PROVIDERS = (
    Provider("yahoo", "Yahoo Finance", "market data",
             "Daily and intraday prices for stocks, ETFs and indices; fundamentals; news headlines",
             "Delayed (seconds to 15 minutes); unofficial, no service guarantee", (), True,
             "https://finance.yahoo.com", "Used for all prices today."),
    Provider("fred", "FRED (St. Louis Fed)", "market data",
             "Macro series: Treasury yields, VIX, CPI, unemployment, GDP",
             "Daily or slower; official", (), True, "https://fred.stlouisfed.org",
             "Used by the research pipeline's extended dataset."),
    Provider("alpaca", "Alpaca", "both",
             "Real-time US stock quotes (IEX feed on the free plan) and a paper-trading account for orders",
             "Real-time over websocket", ("ALPACA_API_KEY_ID", "ALPACA_API_SECRET_KEY"), False,
             "https://alpaca.markets/docs/", "Planned: live quotes and paper order routing."),
    Provider("ibkr", "Interactive Brokers", "both",
             "Global stocks, options, futures; real-money and paper accounts",
             "Real-time (market data subscriptions apply)", ("IBKR_HOST", "IBKR_PORT", "IBKR_CLIENT_ID"), False,
             "https://interactivebrokers.github.io/tws-api/",
             "Connects through a locally running TWS or IB Gateway rather than an API key."),
    Provider("binance", "Binance", "both",
             "Crypto prices and order books; spot trading",
             "Real-time over websocket; public market data needs no key",
             ("BINANCE_API_KEY", "BINANCE_API_SECRET"), False, "https://developers.binance.com/",
             "Keys are only needed for trading, not for prices."),
    Provider("finnhub", "Finnhub", "market data",
             "Real-time quotes, company news, fundamentals, earnings calendar",
             "Real-time over websocket (free tier rate-limited)", ("FINNHUB_API_KEY",), False,
             "https://finnhub.io/docs/api"),
    Provider("polygon", "Polygon.io", "market data",
             "Stocks, options, forex and crypto: bars, trades, quotes, reference data",
             "Free plan delayed; paid plans real-time", ("POLYGON_API_KEY",), False, "https://polygon.io/docs"),
    Provider("alphavantage", "Alpha Vantage", "market data",
             "Daily and intraday prices, fundamentals, economic indicators",
             "Delayed; free tier allows few requests per day", ("ALPHAVANTAGE_API_KEY",), False,
             "https://www.alphavantage.co/documentation/"),
    Provider("tiingo", "Tiingo", "market data",
             "Clean end-of-day prices, IEX intraday, news", "End of day and IEX intraday",
             ("TIINGO_API_KEY",), False, "https://www.tiingo.com/documentation/"),
    Provider("nasdaq_data_link", "Nasdaq Data Link", "market data",
             "Formerly Quandl: datasets incl. survivorship-bias-free fundamentals (Sharadar, paid)",
             "End of day", ("NASDAQ_DATA_LINK_API_KEY",), False, "https://docs.data.nasdaq.com/"),
)


def provider_status(env=None) -> list:
    env = os.environ if env is None else env
    rows = []
    for p in PROVIDERS:
        missing = [v for v in p.env_vars if not env.get(v)]
        if p.wired:
            status = "active"
        elif not missing and p.env_vars:
            status = "configured"  # keys present, integration still to be built
        else:
            status = "not connected"
        rows.append({"id": p.id, "name": p.name, "category": p.category, "provides": p.provides,
                     "realtime": p.realtime, "env_vars": list(p.env_vars), "missing_env_vars": missing,
                     "wired": p.wired, "status": status, "docs": p.docs, "note": p.note})
    return rows
