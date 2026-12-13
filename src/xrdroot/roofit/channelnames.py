"""Compatibility shim backed by standalone ``pyroofit.channelnames``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.channelnames import (
    called,
    in_channel,
    made_before,
    variable,
)

__all__ = [
    "called",
    "in_channel",
    "made_before",
    "variable",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.channelnames")
