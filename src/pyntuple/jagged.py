"""Rows and entry selections shared by column readers and numerical analysis.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import jagged as _engine
from pyrntuple.jagged import (
    Jagged as Jagged,
)
from pyrntuple.jagged import (
    _bounds as _bounds,
)
from pyrntuple.jagged import (
    concatenate as concatenate,
)
from pyrntuple.jagged import (
    scattered as scattered,
)
from pyrntuple.jagged import (
    take as take,
)

__all__ = [
    "Jagged",
    "concatenate",
    "scattered",
    "take",
]

import sys as _sys

_sys.modules[__name__] = _engine
