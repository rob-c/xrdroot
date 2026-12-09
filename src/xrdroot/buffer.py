"""Big-endian ROOT object-stream reader backed by standalone ``pyrootfile.buffer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.buffer import (
    BYTE_COUNT_MASK,
    CLASS_MASK,
    IS_REFERENCED,
    MAP_OFFSET,
    NEW_CLASS_TAG,
    Buffer,
    Clones,
    Listed,
    Named,
    Written,
    as_datetime,
    gather,
    numbers,
)
from pyrootfile.errors import use_error_types as _use_error_types

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "BYTE_COUNT_MASK",
    "CLASS_MASK",
    "IS_REFERENCED",
    "MAP_OFFSET",
    "NEW_CLASS_TAG",
    "Buffer",
    "Clones",
    "Listed",
    "Named",
    "Written",
    "as_datetime",
    "gather",
    "numbers",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.buffer")
