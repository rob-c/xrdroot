"""Compatibility shim backed by standalone ``pyroofit.hs3.samples``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.samples import (
    Channel,
    Modifier,
    PerBin,
    Sample,
    read_channel,
)

__all__ = [
    "Channel",
    "Modifier",
    "PerBin",
    "Sample",
    "read_channel",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.samples")
