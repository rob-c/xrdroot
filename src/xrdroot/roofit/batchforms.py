"""Compatibility shim backed by standalone ``pyroofit.batchforms``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.batchforms import (
    argus,
    bifur_gauss,
    cb_shape,
    chi_square,
    landau,
    lognormal,
    poisson,
    polynomial,
)

__all__ = [
    "argus",
    "bifur_gauss",
    "cb_shape",
    "chi_square",
    "landau",
    "lognormal",
    "poisson",
    "polynomial",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.batchforms")
