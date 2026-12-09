"""Compatibility shim backed by standalone ``pyroofit.histfactory.shapes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.shapes import (
    Asimov,
    PreprocessFunction,
    ShapeFactor,
    ShapeSys,
    StatError,
    StatErrorConfig,
)

__all__ = [
    "Asimov",
    "PreprocessFunction",
    "ShapeFactor",
    "ShapeSys",
    "StatError",
    "StatErrorConfig",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.shapes")
