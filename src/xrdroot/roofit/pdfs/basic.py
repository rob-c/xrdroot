"""Compatibility shim backed by standalone ``pyroofit.pdfs.basic``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.basic import (
    RooBernstein,
    RooChebychev,
    RooExponential,
    RooGaussian,
    RooPolynomial,
    RooPowerSum,
    RooUniform,
    ref,
)

__all__ = [
    "RooBernstein",
    "RooChebychev",
    "RooExponential",
    "RooGaussian",
    "RooPolynomial",
    "RooPowerSum",
    "RooUniform",
    "ref",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.basic")
