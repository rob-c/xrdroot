"""Hand-written ROOT class decoders backed by standalone ``pyrootfile.known``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.errors import use_error_types as _use_error_types
from pyrootfile.known import (
    HAS_UUID,
    KNOWN,
    STREAMS_ITSELF,
    read_recorder,
    read_tobject,
    read_tref,
    read_trefarray,
)

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "HAS_UUID",
    "KNOWN",
    "STREAMS_ITSELF",
    "read_recorder",
    "read_tobject",
    "read_tref",
    "read_trefarray",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.known")
