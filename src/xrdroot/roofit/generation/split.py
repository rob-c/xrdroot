"""Compatibility shim backed by standalone ``pyroofit.generation.split``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.split import (
    auto_binned,
    binned_events,
    split_events,
    splits,
)

__all__ = [
    "auto_binned",
    "binned_events",
    "split_events",
    "splits",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.split")
