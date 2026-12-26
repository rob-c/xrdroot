"""Compatibility shim: re-exports the same objects as :mod:`xrdroot.roofit.mathsfuncs`."""

from __future__ import annotations

from .mathsfuncs import (
    __all__,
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

__all__ = list(__all__)
_REEXPORTED = (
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
