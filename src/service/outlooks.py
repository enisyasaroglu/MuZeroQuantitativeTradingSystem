"""
Alternative data: what banks and asset managers forecast for 2027.

Facts and short paraphrases only, each with a link to the original; the
reports themselves are copyrighted and are not stored. Collected on
2026-12-10. `basis` says how each entry was obtained:

  report   the report's own text was read
  page     the firm's web page about the report was read
  search   the firm's site refuses automated reading, so the entry comes from
           a search engine's summary of the firm's own pages: check the link
           before relying on a number

Use it as context, not as a signal: year-ahead targets from banks have a poor
record, and a consensus is usually already in the price. Nothing here feeds a
trading strategy.
"""

from collections import Counter
from typing import List, Optional

YEAR = 2027
COLLECTED = "2026-12-10"


def _o(firm, title, published, url, basis, equities=None, bonds=None, sp500_target=None, sp500=None, us_growth=None,
       rates=None, inflation=None, other=None, themes=(), risks=()) -> dict:
    return dict(firm=firm, title=title, published=published, url=url, basis=basis, equities=equities, bonds=bonds,
                sp500_target=sp500_target, sp500=sp500, us_growth=us_growth, rates=rates, inflation=inflation,
                other=other, themes=list(themes), risks=list(risks))


OUTLOOKS: List[dict] = [
    _o("J.P. Morgan Asset Management (US)", "2027 Year-Ahead Investment Outlook", "Nov 2026",
       "https://cdn.jpmorganfunds.com/content/dam/jpm-am-aem/americas/us/en/insights/market-insights/"
       "investment-outlooks/2027/2027%20Year-Ahead%20Investment%20Outlook.pdf", "report", bonds="positive",
       us_growth="1.6% over the next four quarters", rates="One or two more Fed hikes, then on hold; 10-year "
       "Treasury mostly 4.75–5.25%", inflation="Consumption deflator 2.3% by Q4 2027",
       themes=["Moderating growth and inflation", "Slower AI buildout", "Bonds for real income", "Broader earnings"]),
    _o("J.P. Morgan Asset Management (global)", "2027 Investment Outlook: Still up, but a bumpier path", "Nov 2026",
       "https://am.jpmorgan.com/content/dam/jpm-am-aem/global/en/insights/market-insights/investment-outlook-2027.pdf",
       "report", equities="positive", bonds="positive",
       rates="Yields relatively stable at attractive levels; little need for much higher rates",
       other="Prefers the diversified US market over hardware-heavy emerging markets; expects Europe to do well",
       themes=["AI moving from build-out to adoption", "Treasuries preferred in fixed income", "Broadening returns"],
       risks=["Stagflation", "A fiscal-driven bond sell-off", "AI returns disappointing"]),
    _o("J.P. Morgan Private Bank", "Outlook 2027: The Price of Progress", "late 2026",
       "https://privatebank.jpmorgan.com/nam/en/insights/latest-and-featured/outlook", "page", equities="positive",
       bonds="positive", sp500_target=8600, sp500="8,600 base case, mid-teens total return", us_growth="1.5–2%",
       rates="A hike in December 2026 and one in Q1 2027, then done", inflation="Core PCE easing to about 2.25–2.5%",
       themes=["Hyperscalers over semiconductors", "Security and defence", "Korea, Taiwan, Mexico and Japan",
               "Locking in yields"],
       risks=["AI spending slowdown", "Weak enterprise AI adoption", "Stagflation"]),
    _o("Morgan Stanley", "2027 Investment Outlook: Embrace Risk, but Favor Quality", "2026-11-18",
       "https://www.morganstanley.com/insights/articles/stock-market-investment-outlook-2027", "search",
       equities="positive", bonds="neutral", sp500_target=8700, sp500="8,700 by end-2027 (maximum overweight equities)",
       rates="Fed, ECB and Bank of Japan keep hiking into early 2027, then hold",
       other="Global growth 3.3%; modestly stronger dollar; gold the top commodity pick; oil drifting towards $75",
       themes=["Quality over low-quality risk", "AI capital spending", "Stronger dollar"],
       risks=["A Gulf energy shock", "AI spending shortfall", "More central bank tightening"]),
    _o("UBS Global Wealth Management", "Year Ahead 2027: Sustaining resilience", "2026-11-18",
       "https://www.ubs.com/global/en/media/display-page-ndp/en-20261118-ubs-year-ahead-2027.html", "page",
       equities="neutral", bonds="positive", sp500_target=8200,
       sp500="8,200 base case in December 2027; scenarios from 5,500 (AI bust) to 9,500",
       rates="Fed funds 4.50% in December 2027; 10-year Treasury 4.75%",
       other="Cut global equities from Attractive to Neutral; prefers the Eurozone; gold $5,000; EUR/USD 1.16",
       themes=["Rebalance into bonds", "Diversify sources of return", "AI, power and longevity"],
       risks=["AI bust", "Sticky inflation and a yield reset", "Government debt"]),
    _o("Goldman Sachs Research (equities)", "US stocks predicted to extend their rally as gains moderate", "2026-11-17",
       "https://www.goldmansachs.com/insights/articles/us-stocks-predicted-to-extend-historic-rally-as-gains-moderate",
       "search", equities="positive", sp500="18% total return through the end of 2027; earnings growth 11%",
       other="Japan's TOPIX +24%, emerging markets +21%, Europe's STOXX 600 +13% in dollars; favours the US and Japan",
       themes=["Earnings drive returns, not valuations", "Performance broadening"],
       risks=["A weaker 2028 earnings outlook"]),
    _o("Goldman Sachs (macro)", "Steady global growth in 2027, risks tilted to the downside", "Nov 2026",
       "https://www.goldmansachs.com/pdfs/insights/goldman-sachs-exchanges/"
       "steady-global-economic-growth-in-2027-outlook-but-risks-tilted-to-downside/transcript.pdf", "search",
       us_growth="2.4% (Q4 on Q4), above consensus", rates="One more Fed hike in early 2027, most likely in March",
       inflation="Core PCE about 2.4% by the end of 2027", themes=["Steady global growth"],
       risks=["Downside risks dominate", "Housing the weakest part of the US economy"]),
    _o("Barclays Private Bank", "Outlook 2027: Until the music stops", "2026-11-16",
       "https://privatebank.barclays.com/insights/outlook-2027-11-2026/", "page", equities="neutral", bonds="neutral",
       us_growth="2.1% (from 2.4% in 2026)",
       other="Positive on US equities; cautious on the Eurozone and Japan; investment grade over high yield",
       themes=["AI-dependent earnings leadership", "Income from higher yields", "Hedge funds and private assets"],
       risks=["A sovereign bond sell-off", "AI concentration", "Energy and rate shocks"]),
    _o("PGIM", "2027 Global Market Outlook: Growth Without Goldilocks", "Nov 2026",
       "https://www.pgim.com/content/dam/pgim/us/en/pgim-center/active/documents/campaigns/"
       "PGIM_2027%20Global%20Market%20Outlook.pdf", "report",
       rates="100 basis points more Fed hikes, to a 5% peak", other="US overheating is the base case; a resumption of "
       "full Middle East war (30% chance) could push oil well above $120",
       themes=["Selective carry over long duration", "AI broadening to Asia, memory and power", "Private credit"],
       risks=["Recession odds rising towards 25%", "Middle East war", "Fiscal pressure"]),
    _o("DWS", "10 themes for the year ahead", "2026-10-27",
       "https://www.deutsche-am.com/en-us/insights/cio-view/macro/10-themes-for-the-year-ahead/", "search",
       themes=["End of cheap money", "From AI adoption to returns", "Emerging markets growth", "Europe's AI exposure",
               "Water and space infrastructure"]),
    _o("HSBC Private Bank", "2027 Investment Outlook: Artificial Intelligence, Real Returns", "2026-11-12",
       "https://www.privatebanking.hsbc.com/wih/investments-Insights/House-views/"
       "investment-outlook-q1-2027-artificial-intelligence/", "page", equities="positive", bonds="positive",
       other="Risk-on over 6–12 months, led by the US, Japan, South Korea and Hong Kong; quality medium-term credit",
       themes=["AI investment cycle", "Defence and energy security", "Quality balance sheets"],
       risks=["Rates high for longer", "Persistent volatility"]),
    _o("Santander Research", "The Year Ahead 2027: From Resilience to Growth", "late 2026",
       "https://www.santander.com/en/press-room/the-year-ahead-2027", "page",
       themes=["AI, ageing, energy transition and security", "A global investment gap of about €30tn to 2030",
               "Europe's defence and capital markets"],
       risks=["The financing gap", "Uncertain size and timing of AI's benefits"]),
    _o("Invesco", "2027 Investment Outlook: Beyond Concentration", "2026-12-03",
       "https://www.invesco.com/corporate/en/news-and-insights/thought-leadership/2027-investment-outlook.html", "page",
       equities="positive", bonds="positive",
       other="Favours non-AI US large and mid caps, other developed markets and emerging markets",
       themes=["Markets broadening beyond mega-cap tech", "Selective bond carry", "AI spending growing more slowly"]),
    _o("ING", "Global Outlook 2027: Power Play", "2026-11-03",
       "https://think.ing.com/reports/ing-global-outlook-power-play-report/", "report", us_growth="2.3%",
       rates="Fed funds 4.00% at the end of 2027; 10-year Treasury 4.75%", inflation="US CPI 2.4% on average",
       other="Brent averaging $77; EUR/USD 1.18 at the end of 2027",
       themes=["Energy prices decide a soft landing", "AI investment easing but broadening", "European elections"],
       risks=["Central banks forced to tighten", "European political fragmentation", "Fiscal dominance"]),
    _o("Neuberger Berman", "Solving for 2027", "2026-11-16",
       "https://www.nb.com/insights/webinar-replay-solving-for-2027", "search",
       other="US nominal growth levelling off at 4–5%; favours shorter bonds and selective private markets",
       themes=["From funding AI to proving returns", "Selectivity", "Higher real yields"],
       risks=["Heavy debt burdens"]),
    _o("ABN AMRO", "Global Outlook 2027: How resilient is resilience?", "Nov 2026",
       "https://www.abnamro.com/research/en/our-research/global-outlook-how-resilient-is-resilience", "search",
       rates="Fed holds for most of 2027 after a December hike, then eases late in the year",
       themes=["Trend growth with regional divergence", "Fading energy shock"], risks=["An AI bust"]),
    _o("EFG International", "Outlook 2027: ten themes", "late 2026",
       "https://www.efginternational.com/us/insights/outlook-2027.html", "search", other="Global growth about 3.5%",
       themes=["AI capital-spending supercycle", "Rise of the middle powers", "Healthcare and biotech"],
       risks=["Markets over-reacting to rates"]),
    _o("Columbia Threadneedle", "2027 multi-asset and equity outlooks", "Sep–Nov 2026",
       "https://www.columbiathreadneedle.com/en/global-outlooks-2027/", "report", equities="positive",
       sp500="Earnings growth in the mid-teens (no index target)",
       themes=["Technology tailwind, geopolitical headwind", "Earnings broadening", "Emerging markets"],
       risks=["AI spending slowdown", "Middle East conflict", "Concentration"]),
]


def consensus(outlooks: Optional[List[dict]] = None) -> dict:
    """Counts and ranges across the firms, from the recorded facts only."""
    rows = OUTLOOKS if outlooks is None else outlooks
    targets = sorted((o["sp500_target"], o["firm"]) for o in rows if o["sp500_target"])
    return {
        "firms": len(rows),
        "equities": dict(Counter(o["equities"] for o in rows if o["equities"])),
        "bonds": dict(Counter(o["bonds"] for o in rows if o["bonds"])),
        "sp500_targets": [{"firm": f, "target": t} for t, f in targets],
        "sp500_range": [targets[0][0], targets[-1][0]] if targets else None,
        "mentions_ai": sum(1 for o in rows if any("AI" in t for t in o["themes"] + o["risks"])),
    }


def snapshot() -> dict:
    return {"year": YEAR, "collected": COLLECTED, "outlooks": OUTLOOKS, "consensus": consensus()}
