"""Compatibility shim backed by standalone ``pyroofit.pdfs.shapes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.shapes import (
    RooArgusBG,
    RooBifurGauss,
    RooBreitWigner,
    RooCBShape,
    RooLandau,
    RooLognormal,
    RooPoisson,
    _dawson,
    _poisson_single,
)

__all__ = [
    "RooArgusBG",
    "RooBifurGauss",
    "RooBreitWigner",
    "RooCBShape",
    "RooLandau",
    "RooLognormal",
    "RooPoisson",
    "_dawson",
    "_poisson_single",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.shapes")
