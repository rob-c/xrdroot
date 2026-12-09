"""Compatibility shim backed by standalone ``pyroofit.pdfs.histfactory``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.histfactory import (
    FlexibleInterpVar,
    ParamHistFunc,
    PiecewiseInterpolation,
    RooBinWidthFunction,
    binned_likelihood,
    interpolate,
)

__all__ = [
    "FlexibleInterpVar",
    "ParamHistFunc",
    "PiecewiseInterpolation",
    "RooBinWidthFunction",
    "binned_likelihood",
    "interpolate",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.histfactory")
