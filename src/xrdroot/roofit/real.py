"""Compatibility shim backed by standalone ``pyroofit.real``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.real import (
    Context,
    RooAbsReal,
    merge_hints,
    names_in,
    value_of,
)

__all__ = [
    "Context",
    "RooAbsReal",
    "merge_hints",
    "names_in",
    "value_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.real")
