"""Compatibility shim backed by standalone ``pyroofit.formatting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.formatting import (
    format_command,
    format_var,
)

__all__ = [
    "format_command",
    "format_var",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.formatting")
