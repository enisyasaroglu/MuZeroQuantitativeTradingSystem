"""
Strategies written in the Strategy Builder, run through src/service/sandbox.py.

A saved strategy is referred to as "user:<name>@<version>". Portfolios and
backtests always name a version, so editing a strategy never changes what
an existing portfolio or saved backtest ran.

CodeStrategy satisfies the same contract as the built-in strategies
(prices in, target weights out), so risk rules, orders, the ledger and the
UI work unchanged. A live day runs the sandbox once; a backtest computes
every day in a single sandbox run (`targets_for`) for speed.
"""

import json
import os
import re
import subprocess
import sys
from typing import Dict, List, Optional

import pandas as pd

SANDBOX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox.py")
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
REFERENCE = re.compile(r"^user:([a-z0-9][a-z0-9_-]{1,62})@(\d+)$")
MAX_CODE_CHARS = 50_000
TIMEOUT_SECONDS = 90


class StrategyCodeError(ValueError):
    """The strategy code failed to compile, run or return valid weights."""

    def __init__(self, message: str, line: Optional[int] = None, logs: str = ""):
        super().__init__(message if line is None else f"line {line}: {message}")
        self.line, self.logs, self.detail = line, logs, message


def reference(name: str, version: int) -> str:
    return f"user:{name}@{version}"


def parse_reference(text: str):
    match = REFERENCE.match(text)
    return (match[1], int(match[2])) if match else None


def run_sandbox(code: str, assets: List[str], prices: Optional[pd.DataFrame] = None,
                dates: Optional[List[str]] = None, timeout: int = TIMEOUT_SECONDS) -> dict:
    """Run `code` in a separate Python process and return its JSON response."""
    if len(code) > MAX_CODE_CHARS:
        raise StrategyCodeError(f"Code is longer than {MAX_CODE_CHARS} characters")
    payload = {"code": code, "assets": list(assets), "dates": list(dates or [])}
    if prices is not None and not prices.empty:
        table = prices.copy()
        table.index = table.index.strftime("%Y-%m-%d")
        payload["prices"] = json.loads(table.to_json(orient="split"))
    env = {"PATH": os.environ.get("PATH", ""), "SANDBOX_CPU_SECONDS": str(timeout),
           "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    try:
        done = subprocess.run([sys.executable, "-I", SANDBOX], input=json.dumps(payload), capture_output=True,
                              text=True, timeout=timeout + 10, env=env)
    except subprocess.TimeoutExpired:
        raise StrategyCodeError(f"The strategy took longer than {timeout} seconds") from None
    if done.returncode != 0 or not done.stdout:
        reason = "it ran out of CPU time" if done.returncode in (-9, -24, 152) else done.stderr.strip()[-500:]
        raise StrategyCodeError(f"The strategy process stopped: {reason or 'no output'}")
    response = json.loads(done.stdout)
    if not response["ok"]:
        raise StrategyCodeError(response["error"], response.get("error_line"), response.get("logs", ""))
    return response


class CodeStrategy:
    """A user strategy, pinned to one saved version."""

    def __init__(self, name: str, version: int, code: str, lookback: int, assets: Optional[List[str]] = None):
        self.name = reference(name, version)
        self.code = code
        self.lookback = lookback
        self.assets = assets
        self.params = {"version": version, "lookback_days": lookback}

    def _assets(self, prices: pd.DataFrame) -> List[str]:
        return list(prices.columns)

    def target_weights(self, prices: pd.DataFrame) -> pd.Series:
        day = prices.index[-1].date().isoformat()
        response = run_sandbox(self.code, self._assets(prices), prices, [day])
        return pd.Series(response["targets"][day], dtype=float).reindex(prices.columns).fillna(0.0)

    def targets_for(self, prices: pd.DataFrame, days) -> Dict[str, pd.Series]:
        """Weights for many days in one sandbox run; each day sees prices up to itself only."""
        wanted = [d.date().isoformat() if hasattr(d, "date") else str(d) for d in days]
        response = run_sandbox(self.code, self._assets(prices), prices, wanted,
                               timeout=TIMEOUT_SECONDS + len(wanted) // 10)
        return {day: pd.Series(response["targets"][day], dtype=float).reindex(prices.columns).fillna(0.0)
                for day in wanted}


class PrecomputedStrategy:
    """Serves weights computed in advance (by CodeStrategy.targets_for)."""

    def __init__(self, base: CodeStrategy, targets: Dict[str, pd.Series]):
        self.name, self.lookback, self.params = base.name, base.lookback, base.params
        self.targets = targets

    def target_weights(self, prices: pd.DataFrame) -> pd.Series:
        return self.targets[prices.index[-1].date().isoformat()]


def inspect_code(code: str, assets: List[str]) -> dict:
    """Compile and initialise the strategy without prices: returns lookback and assets."""
    response = run_sandbox(code, assets, timeout=15)
    return {"lookback": response["lookback"], "assets": response["assets"], "logs": response["logs"]}
