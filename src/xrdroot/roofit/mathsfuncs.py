"""Compatibility shim backed by standalone ``pyroofit.mathsfuncs``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.mathsfuncs import (
    approx_erf,
    asinh,
    bernstein,
    bernstein_events,
    bernstein_integral,
    bifurgauss_integral,
    binomial,
    cb_shape,
    cb_shape_integral,
    chebychev,
    chebychev_integral,
    erf,
    erfc,
    exponential_integral,
    gaussian_integral,
    lgamma,
    polynomial,
    polynomial_integral,
)

__all__ = [
    "asinh",
    "approx_erf",
    "bernstein",
    "bernstein_events",
    "bernstein_integral",
    "bifurgauss_integral",
    "binomial",
    "cb_shape",
    "cb_shape_integral",
    "chebychev",
    "chebychev_integral",
    "erf",
    "erfc",
    "exponential_integral",
    "gaussian_integral",
    "lgamma",
    "polynomial",
    "polynomial_integral",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.mathsfuncs")
