"""When FRED refuses a download: saved rates are used, and it is not asked again for every portfolio."""

import pandas as pd
import pytest

from src.pipeline.macro import FredSource
from src.service import alternative


def save(folder, start, end, value):
    days = pd.bdate_range(start, end)
    pd.DataFrame({"observation_date": days.strftime("%Y-%m-%d"), "DTB3": value}).to_csv(
        folder / f"fred_DTB3_{start}_{end}.csv", index=False)


@pytest.fixture
def asked(monkeypatch):
    calls = []

    def refuse(self, series, start, end):
        calls.append((series, start, end))
        raise RuntimeError("HTTP Error 403: Forbidden")
    monkeypatch.setattr(FredSource, "_download", refuse)
    return calls


def test_the_newest_saved_file_covering_the_period_is_used_and_fred_is_asked_once(tmp_path, asked):
    save(tmp_path, "2020-01-01", "2026-12-10", 4.0)
    save(tmp_path, "2020-01-01", "2026-12-17", 4.3)
    save(tmp_path, "2026-01-01", "2026-12-18", 9.9)   # newer, but starts too late
    fetch = alternative.fred_fetcher(str(tmp_path))
    for start in ("2021-03-01", "2022-03-01"):
        rates = fetch("DTB3", start, "2026-12-18")
        assert rates.index[0] >= pd.Timestamp(start) and rates.index[-1] == pd.Timestamp("2026-12-17")
        assert set(rates) == {4.3}
    assert len(asked) == 1


def test_without_a_recent_saved_file_the_error_is_raised_and_fred_is_asked_again_later(tmp_path, asked, monkeypatch):
    save(tmp_path, "2020-01-01", "2026-11-30", 4.0)
    fetch = alternative.fred_fetcher(str(tmp_path))
    for _ in range(2):
        with pytest.raises(RuntimeError, match="403"):
            fetch("DTB3", "2021-03-01", "2026-12-18")
    assert len(asked) == 1
    monkeypatch.setattr(alternative, "RETRY_SECONDS", -1)
    with pytest.raises(RuntimeError):
        fetch("DTB3", "2021-03-01", "2026-12-18")
    assert len(asked) == 2
