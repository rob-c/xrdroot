"""Compatibility shim backed by standalone ``pyroofit.io.links``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.links import (
    declarations,
    identity,
    proxies,
    validate,
)

__all__ = [
    "declarations",
    "identity",
    "proxies",
    "validate",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.links")
