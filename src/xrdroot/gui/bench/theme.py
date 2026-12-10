"""Compatibility shim backed by standalone ``pydatabrowse.bench.theme``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.theme import (
    BIRD,
    PAPER,
    kbird,
)

__all__ = [
    "BIRD",
    "PAPER",
    "kbird",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.theme")
