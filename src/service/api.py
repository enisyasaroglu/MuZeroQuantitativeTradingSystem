"""
REST API and dashboard for the trading service.

Read endpoints are open (the service holds paper money and is meant to
sit behind a private network or a login proxy). The one endpoint that
changes state, the kill switch, needs `Authorization: Bearer <token>`
matching TRADING_API_TOKEN; with no token configured it is refused.

    GET  /health                              liveness + database + data freshness
    GET  /api/portfolios                      every portfolio with headline metrics
    GET  /api/portfolios/{id}/equity          daily equity curve
    GET  /api/portfolios/{id}/positions       latest holdings
    GET  /api/portfolios/{id}/targets         latest strategy vs approved weights
    GET  /api/portfolios/{id}/orders          recent orders and fills
    GET  /api/portfolios/{id}/risk-events     recent risk rules that fired
    GET  /api/runs                            recent job attempts
    POST /api/portfolios/{id}/kill-switch     {"engaged": true, "reason": "..."}
    GET  /                                    the dashboard
"""

import hmac
import os
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.service.config import Settings
from src.service.market_data import MAX_STALENESS_DAYS, last_finished_session
from src.service.store import Store
from src.utils import metrics

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


class KillSwitchRequest(BaseModel):
    engaged: bool
    reason: str = Field(min_length=3, max_length=500)


def summarise(portfolio: dict, curve: list) -> dict:
    values = [portfolio["initial_cash"]] + [row["equity"] for row in curve]
    live = [row for row in curve if row["source"] == "live"]
    summary = {
        "portfolio_id": portfolio["portfolio_id"],
        "strategy": portfolio["strategy"],
        "kill_switch": bool(portfolio["kill_switch"]),
        "kill_reason": portfolio["kill_reason"],
        "initial_cash": portfolio["initial_cash"],
        "days": len(curve),
        "live_days": len(live),
        "live_since": live[0]["date"] if live else None,
        "last_date": curve[-1]["date"] if curve else None,
        "equity": values[-1],
        "cash": curve[-1]["cash"] if curve else portfolio["initial_cash"],
        "drawdown": curve[-1]["drawdown"] if curve else 0.0,
    }
    if len(values) >= 3:
        summary.update(total_return=metrics.total_return(values), cagr=metrics.cagr(values),
                       volatility=metrics.annualized_volatility(values), sharpe=metrics.sharpe_ratio(values),
                       max_drawdown=metrics.max_drawdown(values))
    return summary


def create_app(store: Store, settings: Settings) -> FastAPI:
    app = FastAPI(title="Trading service", version="1.0",
                  description="Paper-trading portfolios: equity, positions, orders and risk.")

    def portfolio_or_404(portfolio_id: str) -> dict:
        row = store.portfolio(portfolio_id)
        if row is None:
            raise HTTPException(404, f"No portfolio {portfolio_id!r}")
        return dict(row)

    def require_token(authorization: Optional[str] = Header(default=None)):
        if not settings.api_token:
            raise HTTPException(403, "State-changing calls are disabled: TRADING_API_TOKEN is not set")
        expected = f"Bearer {settings.api_token}"
        if authorization is None or not hmac.compare_digest(authorization, expected):
            raise HTTPException(401, "Missing or wrong bearer token")

    @app.get("/health")
    def health():
        try:
            database_ok, newest = store.ping(), store.newest_day()
        except Exception:
            database_ok, newest = False, None
        expected = last_finished_session(datetime.now(timezone.utc))
        stale = newest is None or (expected - date.fromisoformat(newest)).days > MAX_STALENESS_DAYS
        status = "ok" if database_ok and not stale else "degraded"
        return {"status": status, "database": database_ok, "last_trading_day": newest,
                "expected_trading_day": expected.isoformat(), "stale": stale}

    @app.get("/api/portfolios")
    def list_portfolios():
        return [summarise(p, store.equity_curve(p["portfolio_id"])) for p in store.list_portfolios()]

    @app.get("/api/portfolios/{portfolio_id}/equity")
    def equity_curve(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.equity_curve(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/positions")
    def latest_positions(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.latest_positions(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/targets")
    def latest_targets(portfolio_id: str):
        portfolio_or_404(portfolio_id)
        return store.latest_targets(portfolio_id)

    @app.get("/api/portfolios/{portfolio_id}/orders")
    def recent_orders(portfolio_id: str, limit: int = 50):
        portfolio_or_404(portfolio_id)
        return store.recent_orders(portfolio_id, min(max(limit, 1), 500))

    @app.get("/api/portfolios/{portfolio_id}/risk-events")
    def recent_risk_events(portfolio_id: str, limit: int = 50):
        portfolio_or_404(portfolio_id)
        return store.recent_risk_events(portfolio_id, min(max(limit, 1), 500))

    @app.get("/api/runs")
    def recent_runs(limit: int = 50):
        return store.recent_runs(min(max(limit, 1), 500))

    @app.post("/api/portfolios/{portfolio_id}/kill-switch", dependencies=[Depends(require_token)])
    def kill_switch(portfolio_id: str, request: KillSwitchRequest):
        portfolio_or_404(portfolio_id)
        store.set_kill_switch(portfolio_id, request.engaged, request.reason)
        return summarise(portfolio_or_404(portfolio_id), store.equity_curve(portfolio_id))

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))

    return app
