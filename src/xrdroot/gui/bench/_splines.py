"""Compatibility shim backed by standalone ``pydatabrowse.bench.splines``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.splines import (
    CUBIC,
    HOPELESS,
    LEAST,
    PROBABILITY,
    QUINTIC,
    SplineCurve,
    attempt,
    boxed,
    counted,
    drawn_span,
    found,
    is_spline,
    kind_of,
    order_of,
    pulled,
)

__all__ = [
    "CUBIC",
    "HOPELESS",
    "LEAST",
    "PROBABILITY",
    "QUINTIC",
    "SplineCurve",
    "attempt",
    "boxed",
    "counted",
    "drawn_span",
    "found",
    "is_spline",
    "kind_of",
    "order_of",
    "pulled",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.splines")
