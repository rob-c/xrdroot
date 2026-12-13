"""Compatibility shim backed by standalone ``pyroofit.hs3``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3 import (
    JSONIO,
    DependencyMissingError,
    Exporter,
    ExportKeys,
    Importer,
    ImportExpression,
    RooJSONFactoryWSTool,
)

__all__ = [
    "DependencyMissingError",
    "ExportKeys",
    "Exporter",
    "ImportExpression",
    "Importer",
    "JSONIO",
    "RooJSONFactoryWSTool",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3")
