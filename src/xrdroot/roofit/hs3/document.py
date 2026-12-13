"""Compatibility shim backed by standalone ``pyroofit.hs3.document``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.document import (
    DependencyMissingError,
    error,
    number,
    read,
    text,
    warning,
    written,
)

__all__ = [
    "DependencyMissingError",
    "error",
    "number",
    "read",
    "text",
    "warning",
    "written",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.document")
