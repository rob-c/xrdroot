"""Declared C++ class catalogue backed by standalone ``pyrootfile.wdeclared``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.errors import use_error_types as _use_error_types
from pyrootfile.wdeclared import (
    ANY,
    ARRAY_TEMPLATES,
    CARRIED_LAYOUTS,
    CHAR_STAR,
    COMPLEX_TEMPLATES,
    MAPS,
    NO_DIMS,
    OBJECT,
    OFFSET_L,
    OFFSET_P,
    ROOT_TYPEDEFS,
    STL,
    STL_KINDS,
    STL_P,
    Catalogue,
    Declaration,
    Field,
    Spelled,
    _array_shape,
    _counter_of,
    _squash,
    _whole,
    bitset_width,
    class_name,
    complex_declaration,
    normalised,
    pair_name,
    parse_type,
)

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "ANY",
    "ARRAY_TEMPLATES",
    "CARRIED_LAYOUTS",
    "CHAR_STAR",
    "COMPLEX_TEMPLATES",
    "MAPS",
    "NO_DIMS",
    "OBJECT",
    "OFFSET_L",
    "OFFSET_P",
    "ROOT_TYPEDEFS",
    "STL",
    "STL_KINDS",
    "STL_P",
    "Catalogue",
    "Declaration",
    "Field",
    "Spelled",
    "_array_shape",
    "_counter_of",
    "_squash",
    "_whole",
    "bitset_width",
    "class_name",
    "complex_declaration",
    "normalised",
    "pair_name",
    "parse_type",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.wdeclared")
