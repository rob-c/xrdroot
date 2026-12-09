"""Compatibility shim backed by standalone ``pyroofit.histfactory.channel``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.channel import Channel

__all__ = [
    "Channel",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.channel")
