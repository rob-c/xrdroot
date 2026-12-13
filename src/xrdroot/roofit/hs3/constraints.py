"""Compatibility shim backed by standalone ``pyroofit.hs3.constraints``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.constraints import (
    Constraints,
)

__all__ = [
    "Constraints",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.constraints")
