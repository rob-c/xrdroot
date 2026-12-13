"""Compatibility shim backed by standalone ``pyroofit.hs3.writing``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.writing import (
    Writing,
    models_of,
    top_level,
)

__all__ = [
    "Writing",
    "models_of",
    "top_level",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.writing")
