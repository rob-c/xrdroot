"""Compatibility shim backed by standalone ``pyroofit.matrix``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.matrix import (
    TMatrixDSym,
    TVectorD,
    matrix_text,
)

__all__ = [
    "TMatrixDSym",
    "TVectorD",
    "matrix_text",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.matrix")
