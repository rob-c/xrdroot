"""Compatibility shim backed by standalone ``pydatabrowse.bench.fits``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.fits import (
    BUDGET,
    Attempt,
    Estimate,
    Parameter,
    attempt,
    estimates,
    fitted_bins,
    fitted_span,
    measured,
    occupied_span,
    peak_window,
)

__all__ = [
    "Attempt",
    "BUDGET",
    "Estimate",
    "Parameter",
    "attempt",
    "estimates",
    "fitted_bins",
    "fitted_span",
    "measured",
    "occupied_span",
    "peak_window",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.fits")
