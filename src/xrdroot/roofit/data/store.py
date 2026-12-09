"""Compatibility shim backed by standalone ``pyroofit.data.store``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.data.store import (
    RooAbsData,
    copies_of,
    is_arg,
    value_text,
)

__all__ = [
    "RooAbsData",
    "copies_of",
    "is_arg",
    "value_text",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.data.store")
