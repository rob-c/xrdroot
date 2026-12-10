"""Compatibility shim backed by standalone ``pydatabrowse.bench.client``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.client import (
    Delivery,
    InlineService,
    ProcessService,
    Service,
)

__all__ = [
    "Delivery",
    "InlineService",
    "ProcessService",
    "Service",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.client")
