"""Compatibility shim backed by standalone ``pyroofit.integratorconfig``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.integratorconfig import (
    configuration,
    configured,
    romberg_settings,
)

__all__ = [
    "configuration",
    "configured",
    "romberg_settings",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.integratorconfig")
