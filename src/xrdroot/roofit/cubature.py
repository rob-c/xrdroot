"""Compatibility shim backed by standalone ``pyroofit.cubature``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.cubature import (
    MAX_EVAL_2D,
    MAX_EVAL_3D,
    MAX_EVAL_ND,
    MAX_WARN,
    Cubature,
    adaptive_integral,
    integrate_nd,
    max_evaluations,
    not_converged_warning,
    suppressed_warnings_summary,
    suppressing_further_warnings,
)

__all__ = [
    "Cubature",
    "MAX_EVAL_2D",
    "MAX_EVAL_3D",
    "MAX_EVAL_ND",
    "MAX_WARN",
    "adaptive_integral",
    "integrate_nd",
    "max_evaluations",
    "not_converged_warning",
    "suppressed_warnings_summary",
    "suppressing_further_warnings",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.cubature")
