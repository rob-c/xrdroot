"""C++ typename parser backed by standalone ``pyrootfile.cxx``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.cxx import (
    SEQUENCES,
    Complex,
    Mapping,
    Pair,
    Prim,
    Seq,
    Str,
    _split,
    parse,
    py_name,
)

__all__ = [
    "SEQUENCES",
    "Complex",
    "Mapping",
    "Pair",
    "Prim",
    "Seq",
    "Str",
    "_split",
    "parse",
    "py_name",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.cxx")
