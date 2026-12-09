"""Compatibility shim backed by standalone ``pyroofit.pdfs.anaconv``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.anaconv import (
    DECAY_TYPES,
    CoefVar,
    DecayType,
    RooAbsAnaConvPdf,
    decay_type,
    declares_decay_type,
)

__all__ = [
    "CoefVar",
    "DECAY_TYPES",
    "DecayType",
    "RooAbsAnaConvPdf",
    "decay_type",
    "declares_decay_type",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.anaconv")
