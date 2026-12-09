"""Compatibility shim backed by standalone ``pyroofit.histfactory.assemble``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.assemble import (
    dataset,
    finish,
    log_fatal,
    total_expected,
)

__all__ = [
    "dataset",
    "finish",
    "log_fatal",
    "total_expected",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.assemble")
