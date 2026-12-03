"""What reading an RNTuple can go wrong with, and how a host gives the reader its own.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import errors as _engine
from pyrntuple.errors import (
    FormatError as FormatError,
)
from pyrntuple.errors import (
    UnsupportedFeatureError as UnsupportedFeatureError,
)
from pyrntuple.errors import (
    use as use,
)

__all__ = [
    "FormatError",
    "UnsupportedFeatureError",
    "use",
]

import sys as _sys

_sys.modules[__name__] = _engine
