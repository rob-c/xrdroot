"""Compatibility shim backed by standalone ``pyroofit.data.datahist``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.data.datahist import RooDataHist

__all__ = [
    "RooDataHist",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.data.datahist")
