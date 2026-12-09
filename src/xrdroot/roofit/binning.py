"""Compatibility shim backed by standalone ``pyroofit.binning``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.binning import (
    EVALUATING,
    RooAbsBinning,
    RooBinning,
    RooParamBinning,
    RooRangeBinning,
    RooUniformBinning,
    evaluating,
)

__all__ = [
    "EVALUATING",
    "RooAbsBinning",
    "RooBinning",
    "RooParamBinning",
    "RooRangeBinning",
    "RooUniformBinning",
    "evaluating",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.binning")
