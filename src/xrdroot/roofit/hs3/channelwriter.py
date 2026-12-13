"""Compatibility shim backed by standalone ``pyroofit.hs3.channelwriter``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.channelwriter import (
    write_channel,
)

__all__ = [
    "write_channel",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.channelwriter")
