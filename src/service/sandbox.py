"""
Runs one user strategy in its own process (started by code_strategy.py).

Input (JSON on stdin): code, assets, the price table and the days to
evaluate. Output (JSON on stdout): lookback, assets, target weights per
day, captured print output, or an error with its line number.

Guards against mistakes, not against a determined attacker:
  * separate process with a CPU-time and memory limit and a wall-clock
    timeout in the parent;
  * only safe built-ins (no open, eval, exec, compile, input);
  * imports limited to math, statistics, numpy and pandas;
  * names and attributes starting with "__" are rejected before running.
Python cannot be sandboxed reliably from inside Python. This is fine for
a single-user app on your own machine; a hosted service would run user
code in a locked-down container instead.
"""

import ast
import builtins
import io
import json
import math
import os
import sys
import traceback

ALLOWED_MODULES = {"math", "statistics", "numpy", "pandas", "datetime"}
SAFE_BUILTINS = ["abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int", "isinstance",
                 "len", "list", "map", "max", "min", "pow", "range", "reversed", "round", "set", "sorted",
                 "str", "sum", "tuple", "zip", "Exception", "ValueError", "KeyError", "IndexError",
                 "ZeroDivisionError", "TypeError", "True", "False", "None", "__build_class__"]
CPU_SECONDS = int(os.environ.get("SANDBOX_CPU_SECONDS", "60"))
# Address space, not resident memory: numpy 2.4 and scipy 1.17 map more than 1.5 GB just to import.
MEMORY_BYTES = 4_000_000_000


class CodeError(Exception):
    def __init__(self, message, line=None):
        super().__init__(message)
        self.line = line


def check_source(code: str):
    """Reject code that reaches for interpreter internals or forbidden modules."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise CodeError(f"Syntax error: {exc.msg}", exc.lineno) from None
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise CodeError(f"Names starting with '__' are not allowed ({node.id})", node.lineno)
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise CodeError(f"Private attributes are not allowed (.{node.attr})", node.lineno)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                if name.split(".")[0] not in ALLOWED_MODULES:
                    raise CodeError(f"Import of '{name}' is not allowed; available: "
                                    f"{', '.join(sorted(ALLOWED_MODULES))}", node.lineno)
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            raise CodeError("global/nonlocal are not allowed; keep state in context", node.lineno)
    return tree


def _limited_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0 or name.split(".")[0] not in ALLOWED_MODULES:
        raise ImportError(f"Import of '{name}' is not allowed")
    return builtins.__import__(name, globals, locals, fromlist, level)


def _user_line(exc) -> int:
    for frame in reversed(traceback.extract_tb(exc.__traceback__)):
        if frame.filename == "<strategy>":
            return frame.lineno
    return None


def _set_limits():
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS + 5))
        try:
            resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
        except (ValueError, OSError):
            pass  # not supported on macOS; the CPU limit and parent timeout still apply
    except ImportError:
        pass  # Windows: rely on the parent's timeout


def _clean_weights(raw, assets, day):
    import pandas as pd

    if raw is None:
        return {}
    if isinstance(raw, pd.Series):
        raw = raw.to_dict()
    if not isinstance(raw, dict):
        raise CodeError(f"{day}: target_weights must return a dict of weights, got {type(raw).__name__}")
    weights = {}
    for asset, value in raw.items():
        if asset not in assets:
            raise CodeError(f"{day}: '{asset}' is not one of the strategy's assets")
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise CodeError(f"{day}: weight for {asset} is {value}; weights must be finite and >= 0 (long-only)")
        if value > 0:
            weights[asset] = value
    total = sum(weights.values())
    if total > 1.0 + 1e-6:
        raise CodeError(f"{day}: weights add up to {total:.3f}; they may add up to at most 1 (no leverage)")
    return weights


def run(request: dict) -> dict:
    import numpy as np
    import pandas as pd

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from src.service import strategy_library as lib

    logs = io.StringIO()
    result = {"ok": False, "logs": "", "targets": {}, "error": None, "error_line": None}
    try:
        tree = check_source(request["code"])
        frame = pd.DataFrame(**request["prices"]) if request.get("prices") else pd.DataFrame()
        if not frame.empty:
            frame.index = pd.to_datetime(frame.index)
        assets = list(request["assets"])

        safe = {name: getattr(builtins, name) for name in SAFE_BUILTINS if hasattr(builtins, name)}
        safe["__import__"] = _limited_import
        safe["print"] = lambda *a, **k: print(*a, **{**k, "file": logs})
        namespace = {"__builtins__": safe, "__name__": "strategy", "np": np, "pd": pd, "math": math,
                     **lib.LIBRARY}
        _set_limits()
        exec(compile(tree, "<strategy>", "exec"), namespace)  # noqa: S102 - the point of this module
        if not callable(namespace.get("target_weights")):
            raise CodeError("The strategy must define target_weights(context, data)")

        context = lib.Context(assets)
        if callable(namespace.get("initialize")):
            namespace["initialize"](context)
        chosen = [a for a in context.assets if a in assets]
        if not chosen:
            raise CodeError("context.assets has none of the selected assets")
        lookback = int(context.lookback)
        if not 1 <= lookback <= 2000:
            raise CodeError("context.lookback must be between 1 and 2000 days")
        result.update(lookback=lookback, assets=chosen)

        for day in request.get("dates", []):
            window = frame.loc[:pd.Timestamp(day)]
            if len(window) < lookback:
                raise CodeError(f"{day}: needs {lookback} days of history, only {len(window)} available")
            data = lib.Data(window, chosen, lookback)
            result["targets"][day] = _clean_weights(namespace["target_weights"](context, data), chosen, day)
        result["ok"] = True
    except CodeError as exc:
        result.update(error=str(exc), error_line=exc.line)
    except MemoryError:
        result.update(error="The strategy used too much memory")
    except Exception as exc:  # the user's code raised
        result.update(error=f"{type(exc).__name__}: {exc}", error_line=_user_line(exc))
    result["logs"] = logs.getvalue()[-20_000:]
    return result


if __name__ == "__main__":
    out = sys.stdout
    sys.stdout = io.StringIO()  # anything printed outside the captured print goes nowhere
    response = run(json.load(sys.stdin))
    out.write(json.dumps(response))
