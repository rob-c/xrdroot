"""Compatibility shim backed by standalone ``pyroofit.cout``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.cout import (
    line,
    write,
)

__all__ = [
    "line",
    "write",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.cout")
