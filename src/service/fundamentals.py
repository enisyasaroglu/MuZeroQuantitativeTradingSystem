"""
Company financials from SEC EDGAR, point in time.

EDGAR's companyfacts file holds every figure a company has filed in its
10-K and 10-Q reports, each with its period and the date it was filed. On
any past date we use only figures filed by then, as first reported, so a
history built from them has no lookahead.

Flows (revenue, profit, cash flow) are made trailing-twelve-month (TTM):
the last annual figure plus this year's year-to-date minus last year's
same year-to-date. Balance-sheet items (debt, cash, equity, shares) are
the latest reported. Figures older than STALE_DAYS count as missing.

Fair access: SEC asks for at most 10 requests a second and a User-Agent
with a contact. Set your own in TRADING_SEC_USER_AGENT.
"""

import os
import time
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
DEFAULT_AGENT = "QMind paper-trading research tool admin@example.com"
STALE_DAYS = 200

# Each item tries these reported names in order; companies label the same thing differently.
FLOWS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "operating_income": ["OperatingIncomeLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
}
INSTANTS = {
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "short_investments": ["ShortTermInvestments", "MarketableSecuritiesCurrent",
                          "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "long_term_debt": ["LongTermDebt", "LongTermDebtNoncurrent"],
    "current_debt": ["LongTermDebtCurrent", "DebtCurrent"],
    "short_borrowings": ["ShortTermBorrowings", "CommercialPaper"],
    "shares": ["CommonStockSharesOutstanding"],
}
SHARES_FALLBACK = "WeightedAverageNumberOfDilutedSharesOutstanding"


@dataclass(frozen=True)
class Fact:
    start: Optional[date]  # None for a balance-sheet figure (an instant)
    end: date
    value: float
    filed: date

    @property
    def days(self) -> int:
        return 0 if self.start is None else (self.end - self.start).days + 1


class Facts:
    """One company's figures, as first reported, by item name."""

    def __init__(self, items: Dict[str, List[Fact]], foreign: bool = False):
        self.items = items
        self.foreign = foreign  # files 20-F / 40-F reports, not 10-K / 10-Q: not covered yet

    @classmethod
    def from_companyfacts(cls, data: dict) -> "Facts":
        gaap = data.get("facts", {}).get("us-gaap", {})
        dei = data.get("facts", {}).get("dei", {})
        wanted = {n for names in (*FLOWS.values(), *INSTANTS.values()) for n in names} | {SHARES_FALLBACK}
        items = {name: _first_reported(gaap[name]) for name in wanted if name in gaap}
        cover = dei.get("EntityCommonStockSharesOutstanding")
        if cover:  # one figure per share class on the cover page: add them up per filing
            by_filing: Dict[tuple, list] = {}
            for e in cover.get("units", {}).get("shares", []):
                by_filing.setdefault((e["accn"], e["end"]), []).append(e)
            summed = [{**rows[0], "val": sum(r["val"] for r in rows)} for rows in by_filing.values()]
            items["dei:shares"] = _first_reported({"units": {"shares": summed}})
        forms = {e.get("form") for taxonomy in data.get("facts", {}).values() for concept in taxonomy.values()
                 for entries in concept.get("units", {}).values() for e in entries}
        foreign = not forms & {"10-K", "10-Q"} and bool(forms & {"20-F", "40-F", "6-K"})
        return cls(items, foreign)

    def flow(self, item: str, on: date) -> Optional[float]:
        """Trailing twelve months known on `on`, from the first reported name that has it."""
        for name in FLOWS[item]:
            value = _ttm([f for f in self.items.get(name, []) if f.start is not None and f.filed <= on], on)
            if value is not None:
                return value
        return None

    def instant(self, item: str, on: date) -> Optional[float]:
        for name in INSTANTS[item]:
            value = _latest(self.items.get(name, []), on)
            if value is not None:
                return value
        return None

    def shares(self, on: date) -> Optional[tuple]:
        """(shares, the date they were counted), from the cover page, the balance sheet or
        the diluted average, whichever is known."""
        for name in ("dei:shares", "CommonStockSharesOutstanding"):
            known = [f for f in self.items.get(name, []) if f.filed <= on and (on - f.end).days <= STALE_DAYS]
            if known:
                last = max(known, key=lambda f: (f.end, f.filed))
                return last.value, last.end
        known = [f for f in self.items.get(SHARES_FALLBACK, []) if f.filed <= on
                 and (on - f.end).days <= STALE_DAYS and f.days < 100]
        if known:
            last = max(known, key=lambda f: (f.end, f.filed))
            return last.value, last.end
        return None

    def debt(self, on: date) -> float:
        """Borrowings: long-term debt (with its current part if reported apart) plus short-term
        borrowings. An approximation: leases and other obligations are left out."""
        total = _latest(self.items.get("LongTermDebt", []), on)  # usually includes the current part
        if total is None:
            total = (_latest(self.items.get("LongTermDebtNoncurrent", []), on) or 0.0) \
                + (self.instant("current_debt", on) or 0.0)
        return total + (self.instant("short_borrowings", on) or 0.0)


def _first_reported(concept: dict) -> List[Fact]:
    """Each period's figure as first filed (10-K and 10-Q only); later restatements are ignored,
    so a past date sees what was known then."""
    first: Dict[tuple, Fact] = {}
    for entries in concept.get("units", {}).values():
        for e in entries:
            if e.get("form") not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                continue
            fact = Fact(date.fromisoformat(e["start"]) if "start" in e else None, date.fromisoformat(e["end"]),
                        float(e["val"]), date.fromisoformat(e["filed"]))
            key = (fact.start, fact.end)
            if key not in first or fact.filed < first[key].filed:
                first[key] = fact
        break  # one unit per concept (USD or shares)
    return sorted(first.values(), key=lambda f: (f.end, f.filed))


def _latest(facts: List[Fact], on: date) -> Optional[float]:
    known = [f for f in facts if f.start is None and f.filed <= on and (on - f.end).days <= STALE_DAYS]
    return max(known, key=lambda f: (f.end, f.filed)).value if known else None


def _near(a: date, b: date, days: int = 12) -> bool:
    return abs((a - b).days) <= days


def _ttm(facts: List[Fact], on: date) -> Optional[float]:
    if not facts:
        return None
    end = max(f.end for f in facts)
    if (on - end).days > STALE_DAYS:
        return None
    latest = max((f for f in facts if f.end == end), key=lambda f: f.days)  # year-to-date, not the quarter
    if 350 <= latest.days <= 380:
        return latest.value
    annual = [f for f in facts if 350 <= f.days <= 380 and _near(f.end, latest.start - timedelta(days=1))]
    prior = [f for f in facts if _near(f.end, latest.end - timedelta(days=365))
             and abs(f.days - latest.days) <= 20]
    if annual and prior:
        return annual[-1].value + latest.value - prior[-1].value
    quarters = []  # fallback: four consecutive quarters
    cursor = latest.end
    for _ in range(4):
        q = [f for f in facts if 80 <= f.days <= 100 and _near(f.end, cursor)]
        if not q:
            return None
        quarters.append(q[-1].value)
        cursor = q[-1].start - timedelta(days=1)
    return sum(quarters)


class Edgar:
    """Downloads from SEC EDGAR, politely (under 10 requests a second)."""

    def __init__(self, agent: Optional[str] = None, fetch: Optional[Callable[[str], dict]] = None):
        self.agent = agent or os.environ.get("TRADING_SEC_USER_AGENT") or DEFAULT_AGENT
        self._fetch = fetch or self._download
        self._last = 0.0

    def _download(self, url: str) -> dict:
        wait = 0.15 - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        # httpx, not urllib: through some proxies urllib's reads of large files fail almost every time.
        import httpx

        response = httpx.get(url, headers={"User-Agent": self.agent}, timeout=60, follow_redirects=True)
        self._last = time.monotonic()
        response.raise_for_status()
        return response.json()

    def ciks(self) -> Dict[str, int]:
        return {row["ticker"].upper(): int(row["cik_str"]) for row in self._fetch(TICKERS_URL).values()}

    def facts(self, cik: int) -> Facts:
        return Facts.from_companyfacts(self._fetch(FACTS_URL.format(cik=cik)))
