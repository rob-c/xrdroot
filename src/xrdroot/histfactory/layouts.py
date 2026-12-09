"""Compatibility shim backed by standalone ``pyroofit.histfactory.layouts``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.layouts import (
    CHECKSUMS,
    LAYOUTS,
    described,
    full,
    kind_type,
)

__all__ = [
    "CHECKSUMS",
    "LAYOUTS",
    "described",
    "full",
    "kind_type",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.layouts")
