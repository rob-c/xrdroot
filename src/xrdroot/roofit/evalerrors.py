"""Compatibility shim backed by standalone ``pyroofit.evalerrors``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.evalerrors import (
    clear,
    collecting,
    count,
    record,
    text,
)

__all__ = [
    "clear",
    "collecting",
    "count",
    "record",
    "text",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.evalerrors")
