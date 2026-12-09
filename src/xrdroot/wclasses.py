"""Streamer checksum and class-layout builders backed by standalone ``pyrootfile.wclasses``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.errors import use_error_types as _use_error_types
from pyrootfile.wclasses import (
    OBJECT,
    STL,
    TREF,
    TYPES,
    Layout,
    Member,
    _mixed,
    checksum,
    declared,
    harvested,
)

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "OBJECT",
    "STL",
    "TREF",
    "TYPES",
    "Layout",
    "Member",
    "_mixed",
    "checksum",
    "declared",
    "harvested",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.wclasses")
