"""Compatibility shim backed by standalone ``pyroofit.helpers``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.helpers import (
    HijackMessageStream,
    LocalChangeMsgLevel,
    RooHelpers,
)

__all__ = [
    "HijackMessageStream",
    "LocalChangeMsgLevel",
    "RooHelpers",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.helpers")
