"""
Asset universe for the multi-asset experiment.

Six liquid ETFs that cover the main asset classes, all trading since
before 2010 so every one has the full 2010-2025 history:

    SPY  US large-cap equities      EEM  emerging-market equities
    EFA  developed ex-US equities   IEF  7-10 year US Treasuries
    TLT  20+ year US Treasuries     GLD  gold

Why ETFs and not individual stocks: a list such as AAPL, NVDA and TSLA is
chosen with hindsight (they are the famous winners of this period), which
builds survivorship and selection bias into any result. Broad ETFs avoid
that, and their small trading costs suit the flat cost model.
"""
from dataclasses import dataclass
from enum import Enum


class AssetClass(str, Enum):
    """Descriptive label used to filter the universe."""
    EQUITY = "equity"
    BOND = "bond"
    COMMODITY = "commodity"


@dataclass(frozen=True)
class Asset:
    ticker: str
    name: str
    asset_class: AssetClass
    provider: str = "yahoo"


UNIVERSE = [
    Asset("SPY", "SPDR S&P 500 ETF", AssetClass.EQUITY),
    Asset("EFA", "iShares MSCI EAFE ETF", AssetClass.EQUITY),
    Asset("EEM", "iShares MSCI Emerging Markets ETF", AssetClass.EQUITY),
    Asset("IEF", "iShares 7-10 Year Treasury Bond ETF", AssetClass.BOND),
    Asset("TLT", "iShares 20+ Year Treasury Bond ETF", AssetClass.BOND),
    Asset("GLD", "SPDR Gold Shares", AssetClass.COMMODITY),
]


def get_universe(asset_class: AssetClass = None) -> list:
    """Full universe, or filtered to one asset class."""
    if asset_class is None:
        return list(UNIVERSE)
    return [a for a in UNIVERSE if a.asset_class == asset_class]


def get_tickers(asset_class: AssetClass = None) -> list:
    return [a.ticker for a in get_universe(asset_class)]
