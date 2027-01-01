"""
What the trading service can trade: the six research ETFs, 34 more
ETFs, and about 565 stocks: the S&P 500, the rest of the Nasdaq-100 and
other major US-listed companies (stock_list.py).

CORE_STOCKS is the earlier list of about a hundred large caps. It stays
fixed: MuZero's stock-allocator dataset was built on it, and the live
dashboard quotes only these (quoting every stock each 30 seconds would
hit Yahoo's rate limits).

Kept separate from src/pipeline/asset_registry.py so the research
datasets keep their fixed six-ETF universe.

Survivorship bias: this list is today's large caps. A backtest over past
years on it looks better than reality, because companies that shrank or
disappeared are not in it. A point-in-time constituent list (paid data)
is the fix; until then, treat stock backtests as optimistic.
"""

from dataclasses import dataclass
from typing import Dict, List

from src.pipeline.asset_registry import get_universe as research_etfs
from src.service.stock_list import STOCKS as STOCK_LIST


@dataclass(frozen=True)
class Instrument:
    ticker: str
    name: str
    asset_class: str  # equity, bond, commodity
    kind: str         # etf or stock
    sector: str
    group: str = ""   # stocks: S&P 500, Nasdaq-100 or other


_CORE_STOCKS = """
AAPL|Apple|Information Technology
MSFT|Microsoft|Information Technology
NVDA|NVIDIA|Information Technology
AVGO|Broadcom|Information Technology
ORCL|Oracle|Information Technology
CRM|Salesforce|Information Technology
ADBE|Adobe|Information Technology
AMD|Advanced Micro Devices|Information Technology
CSCO|Cisco Systems|Information Technology
ACN|Accenture|Information Technology
TXN|Texas Instruments|Information Technology
INTU|Intuit|Information Technology
IBM|IBM|Information Technology
QCOM|Qualcomm|Information Technology
NOW|ServiceNow|Information Technology
AMAT|Applied Materials|Information Technology
ADI|Analog Devices|Information Technology
PANW|Palo Alto Networks|Information Technology
MU|Micron Technology|Information Technology
INTC|Intel|Information Technology
LRCX|Lam Research|Information Technology
KLAC|KLA|Information Technology
SNPS|Synopsys|Information Technology
CDNS|Cadence Design Systems|Information Technology
GOOGL|Alphabet|Communication Services
META|Meta Platforms|Communication Services
NFLX|Netflix|Communication Services
DIS|Walt Disney|Communication Services
CMCSA|Comcast|Communication Services
VZ|Verizon|Communication Services
T|AT&T|Communication Services
AMZN|Amazon|Consumer Discretionary
TSLA|Tesla|Consumer Discretionary
HD|Home Depot|Consumer Discretionary
MCD|McDonald's|Consumer Discretionary
LOW|Lowe's|Consumer Discretionary
BKNG|Booking Holdings|Consumer Discretionary
TJX|TJX Companies|Consumer Discretionary
SBUX|Starbucks|Consumer Discretionary
NKE|Nike|Consumer Discretionary
WMT|Walmart|Consumer Staples
COST|Costco|Consumer Staples
PG|Procter & Gamble|Consumer Staples
KO|Coca-Cola|Consumer Staples
PEP|PepsiCo|Consumer Staples
PM|Philip Morris|Consumer Staples
MDLZ|Mondelez|Consumer Staples
MO|Altria|Consumer Staples
BRK-B|Berkshire Hathaway|Financials
JPM|JPMorgan Chase|Financials
V|Visa|Financials
MA|Mastercard|Financials
BAC|Bank of America|Financials
WFC|Wells Fargo|Financials
GS|Goldman Sachs|Financials
MS|Morgan Stanley|Financials
SPGI|S&P Global|Financials
BLK|BlackRock|Financials
AXP|American Express|Financials
C|Citigroup|Financials
SCHW|Charles Schwab|Financials
CB|Chubb|Financials
MRSH|Marsh McLennan|Financials
USB|U.S. Bancorp|Financials
LLY|Eli Lilly|Health Care
UNH|UnitedHealth|Health Care
JNJ|Johnson & Johnson|Health Care
ABBV|AbbVie|Health Care
MRK|Merck|Health Care
TMO|Thermo Fisher|Health Care
ABT|Abbott|Health Care
DHR|Danaher|Health Care
AMGN|Amgen|Health Care
PFE|Pfizer|Health Care
ISRG|Intuitive Surgical|Health Care
ELV|Elevance Health|Health Care
SYK|Stryker|Health Care
MDT|Medtronic|Health Care
VRTX|Vertex|Health Care
GILD|Gilead|Health Care
REGN|Regeneron|Health Care
CI|Cigna|Health Care
BMY|Bristol-Myers Squibb|Health Care
ZTS|Zoetis|Health Care
CVS|CVS Health|Health Care
XOM|Exxon Mobil|Energy
CVX|Chevron|Energy
COP|ConocoPhillips|Energy
GE|General Electric|Industrials
CAT|Caterpillar|Industrials
UNP|Union Pacific|Industrials
RTX|RTX|Industrials
HON|Honeywell|Industrials
DE|Deere|Industrials
LMT|Lockheed Martin|Industrials
ADP|ADP|Industrials
UPS|UPS|Industrials
BA|Boeing|Industrials
LIN|Linde|Materials
NEE|NextEra Energy|Utilities
SO|Southern Company|Utilities
DUK|Duke Energy|Utilities
PLD|Prologis|Real Estate
"""

COUNTRIES = {"EWJ": "Japan", "EWG": "Germany", "EWU": "United Kingdom", "EWC": "Canada", "EWA": "Australia",
             "EWH": "Hong Kong", "EWZ": "Brazil", "EWY": "South Korea", "EWT": "Taiwan", "EWW": "Mexico",
             "EWS": "Singapore", "EWQ": "France", "EWP": "Spain"}
_ETF_SECTORS = {"equity": "Equity ETF", "bond": "Bond ETF", "commodity": "Commodity ETF"}
# ETFs the service trades beyond the six research ETFs. SH counts as equity for class
# limits although it moves opposite to stocks: it is a bet on the stock market.
_EXTRA_ETFS = (
    Instrument("SH", "ProShares Short S&P500 (inverse)", "equity", "etf", "Inverse Equity ETF"),
    Instrument("AGG", "iShares Core US Aggregate Bond", "bond", "etf", "Bond ETF"),
    Instrument("BIL", "SPDR Bloomberg 1-3 Month T-Bill", "bond", "etf", "Bond ETF"),
    # The nine original Select Sector SPDRs (full history since 1998), for sector strategies.
    *(Instrument(t, n, "equity", "etf", "Sector ETF") for t, n in (
        ("XLB", "Materials Select Sector SPDR"), ("XLE", "Energy Select Sector SPDR"),
        ("XLF", "Financial Select Sector SPDR"), ("XLI", "Industrial Select Sector SPDR"),
        ("XLK", "Technology Select Sector SPDR"), ("XLP", "Consumer Staples Select Sector SPDR"),
        ("XLU", "Utilities Select Sector SPDR"), ("XLV", "Health Care Select Sector SPDR"),
        ("XLY", "Consumer Discretionary Select Sector SPDR"))),
    # The rest of MuZero version three's 34 funds (docs/evaluations/muzero_v3.md).
    Instrument("MDY", "SPDR S&P MidCap 400", "equity", "etf", "Equity ETF"),
    Instrument("IWM", "iShares Russell 2000 (small caps)", "equity", "etf", "Equity ETF"),
    Instrument("IYR", "iShares US Real Estate", "equity", "etf", "Sector ETF"),
    *(Instrument(t, f"iShares MSCI {n}", "equity", "etf", "Country ETF") for t, n in COUNTRIES.items()),
    Instrument("LQD", "iShares Investment Grade Corporate Bond", "bond", "etf", "Bond ETF"),
    Instrument("TIP", "iShares TIPS (inflation-linked bonds)", "bond", "etf", "Bond ETF"),
    Instrument("SLV", "iShares Silver Trust", "commodity", "etf", "Commodity ETF"),
    Instrument("DBC", "Invesco DB Commodity Index", "commodity", "etf", "Commodity ETF"),
    Instrument("USO", "United States Oil Fund", "commodity", "etf", "Commodity ETF"),
    # A currency; it counts as a commodity for class limits, as gold does.
    Instrument("FXE", "Invesco CurrencyShares Euro", "commodity", "etf", "Currency ETF"),
)


def _build() -> List[Instrument]:
    items = [Instrument(a.ticker, a.name, a.asset_class.value, "etf", _ETF_SECTORS[a.asset_class.value])
             for a in research_etfs()]
    items.extend(_EXTRA_ETFS)
    for line in STOCK_LIST.strip().splitlines():
        ticker, name, sector, group = line.split("|")
        items.append(Instrument(ticker, name, "equity", "stock", sector, group))
    return items


INSTRUMENTS: List[Instrument] = _build()
BY_TICKER: Dict[str, Instrument] = {i.ticker: i for i in INSTRUMENTS}
ASSET_CLASSES: Dict[str, str] = {i.ticker: i.asset_class for i in INSTRUMENTS}
CORE_STOCKS: List[str] = [line.split("|")[0] for line in _CORE_STOCKS.strip().splitlines()]


# What each ETF adds to a portfolio's description; other ETFs are described by asset class.
_ETF_SCOPE = {"SPY": "US stocks", "EFA": "international stocks", "EEM": "emerging-market stocks",
              "IEF": "US Treasuries", "TLT": "US Treasuries", "AGG": "US bonds", "BIL": "T-bills",
              "GLD": "gold", "SH": "short S&P 500", "MDY": "US stocks", "IWM": "US stocks", "IYR": "US sectors",
              "LQD": "US bonds", "TIP": "US Treasuries", "SLV": "commodities", "DBC": "commodities",
              "USO": "commodities", "FXE": "currencies", **{t: "single countries" for t in COUNTRIES},
              **{t: "US sectors" for t in ("XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY")}}


def describe(tickers) -> str:
    """What a portfolio trades in a few words: "US stocks, gold · 2 ETFs", "109 US stocks"."""
    tickers = list(tickers)
    stocks = [t for t in tickers if t in BY_TICKER and BY_TICKER[t].kind == "stock"]
    etfs = [t for t in tickers if t not in stocks]
    parts = []
    if stocks:
        parts.append(f"{len(stocks)} US stock{'s' if len(stocks) > 1 else ''}")
    if etfs:
        kinds = list(dict.fromkeys(_ETF_SCOPE.get(t) or (f"{BY_TICKER[t].asset_class}" if t in BY_TICKER else t)
                                   for t in etfs))
        parts.append(f"{', '.join(kinds)} · {len(etfs)} ETF{'s' if len(etfs) > 1 else ''}")
    return " + ".join(parts)


def is_known(ticker: str) -> bool:
    return ticker in BY_TICKER
