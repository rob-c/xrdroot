"""Compatibility shim backed by standalone ``pydatabrowse.bench.snapshot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.snapshot import (
    FileRow,
    Snapshot,
    Toggles,
    carried,
)

__all__ = [
    "FileRow",
    "Snapshot",
    "Toggles",
    "carried",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.snapshot")
