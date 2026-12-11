"""A cursor over the bytes of a record, counted from wherever ROOT counts from.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import buffer as _engine
from pyrootfile.rntuple.buffer import (
    Buffer as Buffer,
)

__all__ = [
    "Buffer",
]

import sys as _sys

_sys.modules[__name__] = _engine
