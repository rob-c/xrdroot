"""Compatibility shim backed by standalone ``pyroofit.io.processids``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.processids import (
    MAX_UID,
    SESSION,
    Session,
)

__all__ = [
    "MAX_UID",
    "SESSION",
    "Session",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.processids")
