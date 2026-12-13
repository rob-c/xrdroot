"""Compatibility shim backed by standalone ``pyroofit.hs3.formulae``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.formulae import (
    factors_of,
    systematic_of,
)

__all__ = [
    "factors_of",
    "systematic_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.formulae")
