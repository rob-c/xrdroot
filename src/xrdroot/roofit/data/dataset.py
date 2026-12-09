"""Compatibility shim backed by standalone ``pyroofit.data.dataset``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.data.dataset import (
    RooDataSet,
    as_set,
)

__all__ = [
    "RooDataSet",
    "as_set",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.data.dataset")
