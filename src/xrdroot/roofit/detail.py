"""Compatibility shim backed by standalone ``pyroofit.detail``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.detail import (
    Detail,
    JSONNode,
    JSONTree,
)

__all__ = [
    "Detail",
    "JSONNode",
    "JSONTree",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.detail")
