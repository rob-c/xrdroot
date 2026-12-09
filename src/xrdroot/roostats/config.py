"""Compatibility shim backed by standalone ``pyroofit.roostats.config``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.config import (
    GetGlobalRooStatsConfig,
    NLLOffsetMode,
    SetNLLOffsetMode,
    UseNLLOffset,
)

__all__ = [
    "GetGlobalRooStatsConfig",
    "NLLOffsetMode",
    "SetNLLOffsetMode",
    "UseNLLOffset",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.config")
