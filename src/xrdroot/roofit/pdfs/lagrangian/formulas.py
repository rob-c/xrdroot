"""Compatibility shim backed by standalone ``pyroofit.pdfs.lagrangian.formulas``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.lagrangian.formulas import (
    SMALLEST_WEIGHT,
    Samples,
    diagram_of,
    formulas_of,
    inverted,
    matrix_of,
    operators_of,
    polynomials,
    set_parameter,
    set_parameters,
    valid_name,
    weights_of,
)

__all__ = [
    "SMALLEST_WEIGHT",
    "Samples",
    "diagram_of",
    "formulas_of",
    "inverted",
    "matrix_of",
    "operators_of",
    "polynomials",
    "set_parameter",
    "set_parameters",
    "valid_name",
    "weights_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.lagrangian.formulas")
