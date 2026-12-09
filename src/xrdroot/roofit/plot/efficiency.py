"""Compatibility shim backed by standalone ``pyroofit.plot.efficiency``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.efficiency import (
    binomial_interval,
    from_efficiency,
)

__all__ = [
    "binomial_interval",
    "from_efficiency",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.efficiency")
