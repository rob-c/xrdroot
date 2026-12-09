"""Compatibility shim backed by standalone ``pyroofit.roostats.modelconfig``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.modelconfig import (
    ModelConfig,
    quieted,
)

__all__ = [
    "ModelConfig",
    "quieted",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.modelconfig")
