"""Dual-path backend selector for CostAnatomy (optional Rust `costanatomy_native` + 100% pure-Python stdlib fallback).

Zero mandatory external dependencies (`dependencies = []`).
Uses Python stdlib `importlib` so air-gapped browser AI sandboxes (`ChatGPT`, `Claude`, `Gemini`)
and `dist/costanatomy-skill.zip` run 100% pure-Python stdlib with zero native compilation, while
local environments with `costanatomy_native` installed (`pip install costanatomy[fast]`) automatically
accelerate batch sensitivity sweeps, quantity breakpoints, full Cost Graph evaluation, and native
`rust_xlsxwriter` OOXML generation with `0.00`-minor-unit parity.

Instant kill-switch: set `COSTANATOMY_FORCE_PURE_PY=1` to force the pure-Python stdlib engine at runtime.
"""

from __future__ import annotations

import importlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from . import __version__


_NATIVE_MODULE: Any = None
_PANIC_EXC_TYPES: tuple[type[BaseException], ...] = ()

try:
    _NATIVE_MODULE = importlib.import_module("costanatomy_native")
    _panic_cls = getattr(_NATIVE_MODULE, "PanicException", None)
    if isinstance(_panic_cls, type) and issubclass(_panic_cls, BaseException):
        _PANIC_EXC_TYPES = (_panic_cls,)
except ImportError:
    _NATIVE_MODULE = None
    _PANIC_EXC_TYPES = ()


def is_force_pure_python() -> bool:
    """Return True when runtime environment forces the pure-Python stdlib engine."""
    if os.environ.get("COSTANATOMY_FORCE_PURE_PY", "").strip() in ("1", "true", "TRUE", "yes", "YES"):
        return True
    if os.environ.get("COSTANATOMY_BACKEND", "").strip().lower() in ("python", "pure_python", "stdlib"):
        return True
    return False


def has_rust_extension() -> bool:
    """Return True if the compiled `costanatomy_native` PyO3 wheel is importable in this Python process."""
    return _NATIVE_MODULE is not None


def is_rust_active() -> bool:
    """Return True when `costanatomy_native` is installed and not disabled via kill-switch."""
    return (_NATIVE_MODULE is not None) and (not is_force_pure_python())


def get_active_backend() -> str:
    """Return `'rust'` when the native Rust kernel is active, else `'python'`."""
    return "rust" if is_rust_active() else "python"


def get_backend_version() -> str:
    """Return active kernel version string."""
    if is_rust_active() and _NATIVE_MODULE is not None:
        ver_fn = getattr(_NATIVE_MODULE, "core_version", None)
        if callable(ver_fn):
            try:
                return str(ver_fn())
            except _PANIC_EXC_TYPES:
                return __version__
    return __version__


def rust_evaluate_cost_graph(
    data: dict[str, Any],
    include_sensitivity: bool = True,
) -> dict[str, Any] | None:
    """Evaluate a Cost Graph dict directly inside the Rust `costanatomy-core` kernel.

    Returns `None` when the Rust extension is unavailable, disabled via `COSTANATOMY_FORCE_PURE_PY=1`,
    or raises an unexpected `PanicException` (triggering transparent pure-Python fallback).
    Raises `ValueError` on schema/domain validation failures when Rust is active.
    """
    if not is_rust_active() or _NATIVE_MODULE is None:
        return None
    try:
        raw_bytes = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid Cost Graph JSON payload: {exc}") from exc

    try:
        out_str = _NATIVE_MODULE.evaluate_cost_graph_json(raw_bytes, bool(include_sensitivity))
        parsed = json.loads(out_str)
        return parsed if isinstance(parsed, dict) else None
    except _PANIC_EXC_TYPES:
        return None


def rust_compute_fast_analytics(
    data: dict[str, Any],
    include_sensitivity: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    """Compute `quantity_breakpoints` and `sensitivity` via the Rust fast-path (`py.detach`).

    Returns `None` cleanly if Rust is unavailable, disabled, or encounters a panic unwind,
    allowing `engine.analyze_cost_graph` to fall back transparently to pure Python.
    """
    if not is_rust_active() or _NATIVE_MODULE is None:
        return None
    try:
        raw_bytes = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        out_str = _NATIVE_MODULE.compute_fast_analytics_json(raw_bytes, bool(include_sensitivity))
        parsed = json.loads(out_str)
        if not isinstance(parsed, dict):
            return None
        qb = parsed.get("quantity_breakpoints")
        sens = parsed.get("sensitivity")
        if isinstance(qb, dict) and isinstance(sens, list):
            return qb, sens
        return None
    except (TypeError, ValueError, RuntimeError):
        return None
    except _PANIC_EXC_TYPES:
        return None


def rust_export_rate_buildup_xlsx(
    result: dict[str, Any],
    output_path: str | Path,
) -> Path | None:
    """Render an evaluated CostAnatomy result dict to `.xlsx` using native Rust `rust_xlsxwriter`.

    Returns `None` if `costanatomy_native` is unavailable or disabled.
    """
    if not is_rust_active() or _NATIVE_MODULE is None:
        return None
    raw_bytes = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
    try:
        xlsx_bytes = bytes(_NATIVE_MODULE.render_rate_buildup_xlsx_bytes(raw_bytes))
    except _PANIC_EXC_TYPES:
        return None

    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ca_rs_xlsx_", suffix=".tmp", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(xlsx_bytes)
        os.replace(tmp_name, dest)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            tmp_path = Path(tmp_name)
        raise
    return dest
