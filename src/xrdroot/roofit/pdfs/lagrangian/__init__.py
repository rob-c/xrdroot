"""Compatibility shim backed by standalone ``pyroofit.pdfs.lagrangian``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.lagrangian import (
    RooLagrangianMorphFunc,
)

__all__ = [
    "RooLagrangianMorphFunc",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.lagrangian")
