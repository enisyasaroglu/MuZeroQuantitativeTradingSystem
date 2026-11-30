"""
What the trading service can trade: the six research ETFs plus about a
hundred US large-cap stocks.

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


@dataclass(frozen=True)
class Instrument:
    ticker: str
    name: str
    asset_class: str  # equity, bond, commodity
    kind: str         # etf or stock
    sector: str


_STOCKS = """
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

_ETF_SECTORS = {"equity": "Equity ETF", "bond": "Bond ETF", "commodity": "Commodity ETF"}
# ETFs the service trades beyond the six research ETFs. SH counts as equity for class
# limits although it moves opposite to stocks: it is a bet on the stock market.
_EXTRA_ETFS = (
    Instrument("SH", "ProShares Short S&P500 (inverse)", "equity", "etf", "Inverse Equity ETF"),
    Instrument("AGG", "iShares Core US Aggregate Bond", "bond", "etf", "Bond ETF"),
    Instrument("BIL", "SPDR Bloomberg 1-3 Month T-Bill", "bond", "etf", "Bond ETF"),
)


def _build() -> List[Instrument]:
    items = [Instrument(a.ticker, a.name, a.asset_class.value, "etf", _ETF_SECTORS[a.asset_class.value])
             for a in research_etfs()]
    items.extend(_EXTRA_ETFS)
    for line in _STOCKS.strip().splitlines():
        ticker, name, sector = line.split("|")
        items.append(Instrument(ticker, name, "equity", "stock", sector))
    return items


INSTRUMENTS: List[Instrument] = _build()
BY_TICKER: Dict[str, Instrument] = {i.ticker: i for i in INSTRUMENTS}
ASSET_CLASSES: Dict[str, str] = {i.ticker: i.asset_class for i in INSTRUMENTS}


def is_known(ticker: str) -> bool:
    return ticker in BY_TICKER
