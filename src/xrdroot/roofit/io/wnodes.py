"""Compatibility shim backed by standalone ``pyroofit.io.wnodes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.wnodes import Nodes

__all__ = [
    "Nodes",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.wnodes")
