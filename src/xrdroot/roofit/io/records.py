"""Compatibility shim backed by standalone ``pyroofit.io.records``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.records import (
    named,
    put,
    record,
)

__all__ = [
    "named",
    "put",
    "record",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.records")
