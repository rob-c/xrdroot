"""ROOT block compression codecs backed by standalone ``pyrootfile.compression``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.compression import (
    BLOCK,
    CODES,
    HEADER,
    LEVELS,
    METHODS,
    NUMBERED,
    TAGS,
    _checksum,
    _lz4,
    _lz4_pack,
    _packed,
    _xxh64,
    _zstd_pack,
    algorithm,
    compress,
    decompress,
    old_block,
    spelled,
)
from pyrootfile.errors import use_error_types as _use_error_types

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "BLOCK",
    "CODES",
    "HEADER",
    "LEVELS",
    "METHODS",
    "NUMBERED",
    "TAGS",
    "_checksum",
    "_lz4",
    "_lz4_pack",
    "_packed",
    "_xxh64",
    "_zstd_pack",
    "algorithm",
    "compress",
    "decompress",
    "old_block",
    "spelled",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.compression")
