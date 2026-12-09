"""Compatibility shim backed by standalone ``pyroofit.histfactory.streamed``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.streamed import (
    stream,
    streamed,
)

__all__ = [
    "stream",
    "streamed",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.streamed")
