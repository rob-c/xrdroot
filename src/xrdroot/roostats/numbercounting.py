"""Compatibility shim backed by standalone ``pyroofit.roostats.numbercounting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.numbercounting import NumberCountingPdfFactory

__all__ = [
    "NumberCountingPdfFactory",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.numbercounting")
