"""Compatibility shim backed by standalone ``pyroofit.configfile``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.configfile import (
    read_file,
    read_text,
    write_file,
    write_text,
)

__all__ = [
    "read_file",
    "read_text",
    "write_file",
    "write_text",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.configfile")
