"""Compatibility shim backed by standalone ``pyroofit.fitting.parameterbatch``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.parameterbatch import evaluate

__all__ = [
    "evaluate",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.parameterbatch")
