"""Compatibility shim backed by standalone ``pyroofit.plot.curves``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.curves import (
    _sampling_hint,
    plot_function,
    plot_pdf,
    style,
)

__all__ = [
    "_sampling_hint",
    "plot_function",
    "plot_pdf",
    "style",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.curves")
