"""Bank outlooks (src/service/outlooks.py): every entry linked and labelled, and the summary adds up."""

from src.service.outlooks import OUTLOOKS, consensus, snapshot


def test_every_outlook_has_a_link_a_basis_and_known_stances():
    assert len(OUTLOOKS) == 18 and len({o["firm"] for o in OUTLOOKS}) == 18
    for o in OUTLOOKS:
        assert o["url"].startswith("https://") and "…" not in o["url"]
        assert o["basis"] in ("report", "page", "search")
        assert {o["equities"], o["bonds"]} <= {None, "positive", "neutral", "cautious"}


def test_the_summary_is_computed_from_the_entries():
    c = consensus([{"firm": "A", "equities": "positive", "bonds": None, "sp500_target": 8000, "themes": ["AI"],
                    "risks": []},
                   {"firm": "B", "equities": "neutral", "bonds": "positive", "sp500_target": 9000, "themes": [],
                    "risks": ["Rates"]}])
    assert c["sp500_range"] == [8000, 9000] and c["equities"] == {"positive": 1, "neutral": 1}
    assert c["mentions_ai"] == 1
    assert snapshot()["consensus"]["firms"] == len(OUTLOOKS)
