"""Compatibility shim backed by standalone ``pyroofit.bindings``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.bindings import (
    REGISTERED,
    bind_function,
    bind_pdf,
)

__all__ = [
    "REGISTERED",
    "bind_function",
    "bind_pdf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.bindings")
