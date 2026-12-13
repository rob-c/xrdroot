"""Compatibility shim backed by standalone ``pyroofit.hs3.jsonio``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.jsonio import (
    JSONIO,
    Exporter,
    ExportKeys,
    Importer,
    ImportExpression,
)

__all__ = [
    "ExportKeys",
    "Exporter",
    "ImportExpression",
    "Importer",
    "JSONIO",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.jsonio")
