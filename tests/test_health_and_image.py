"""The health check notices missed sessions, and secrets stay out of the Docker image."""

import io
import json
import re
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.service import api
from src.service.config import Settings
from src.service.market_data import MARKET_TZ
from src.service.store import Store
from tests.test_service import TICKERS, FakeMarket, synthetic_prices

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("now, last_day, status", [
    ("2026-12-28 20:00", "2026-12-24", "ok"),        # the 28th closed 4 hours ago: its run may still be waiting
    ("2026-12-28 20:30", "2026-12-24", "degraded"),  # ... and by now it should have been traded
    ("2026-12-28 20:30", "2026-12-28", "ok"),
    ("2026-12-29 17:00", "2026-12-24", "degraded"),  # the 28th was missed, whatever happens to the 29th
    ("2026-12-27 12:00", "2026-12-24", "ok"),        # Christmas and a weekend: nothing was missed
    ("2026-12-28 12:00", None, "degraded"),
])
def test_health_reports_a_missed_session(tmp_path, monkeypatch, now, last_day, status):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(now).replace(tzinfo=MARKET_TZ).astimezone(tz)

    monkeypatch.setattr(api, "datetime", Clock)
    monkeypatch.setattr(Store, "newest_day", lambda self: last_day)
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'trading.db'}", tickers=TICKERS)
    client = TestClient(api.create_app(Store(settings.database_url), settings, FakeMarket(synthetic_prices(5))))
    response = client.get("/health")
    assert response.status_code == 200  # the dashboard reads the details even when degraded
    assert response.json()["status"] == status and response.json()["stale"] is (status == "degraded")


@pytest.mark.parametrize("status, healthy", [("ok", True), ("degraded", False)])
def test_docker_calls_a_degraded_api_unhealthy(monkeypatch, status, healthy):
    compose = (ROOT / "docker-compose.yml").read_text()
    command = json.loads(re.search(r'test: (\["CMD", "python".*\])', compose).group(1))[-1]
    monkeypatch.setattr("urllib.request.urlopen", lambda url: io.StringIO(json.dumps({"status": status})))
    with pytest.raises(SystemExit) as done:
        exec(command, {})
    assert (not done.value.code) is healthy


def test_env_files_are_kept_out_of_the_docker_image():
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert "**/.env" in ignored and "**/.env.*" in ignored
