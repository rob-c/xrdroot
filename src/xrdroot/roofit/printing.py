"""Compatibility shim backed by standalone ``pyroofit.printing``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.printing import (
    NULL_POINTER,
    PRECISION,
    RooPrintable,
    address,
    g,
    kAddress,
    kArgs,
    kClassName,
    kCollectionHeader,
    kExtras,
    kInline,
    kName,
    kSingleLine,
    kStandard,
    kTitle,
    kTreeStructure,
    kValue,
    kVerbose,
    style_of,
)

__all__ = [
    "NULL_POINTER",
    "PRECISION",
    "RooPrintable",
    "address",
    "g",
    "kAddress",
    "kArgs",
    "kClassName",
    "kCollectionHeader",
    "kExtras",
    "kInline",
    "kName",
    "kSingleLine",
    "kStandard",
    "kTitle",
    "kTreeStructure",
    "kValue",
    "kVerbose",
    "style_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.printing")
