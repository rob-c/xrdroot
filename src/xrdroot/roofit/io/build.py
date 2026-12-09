"""Compatibility shim backed by standalone ``pyroofit.io.build``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.build import (
    MAKERS,
    Builder,
    dress,
    name_of,
    title_of,
)

__all__ = [
    "Builder",
    "MAKERS",
    "dress",
    "name_of",
    "title_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.build")
