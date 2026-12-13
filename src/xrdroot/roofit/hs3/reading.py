"""Compatibility shim backed by standalone ``pyroofit.hs3.reading``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.reading import (
    Reading,
)

__all__ = [
    "Reading",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.reading")
