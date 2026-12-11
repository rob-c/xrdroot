"""A ROOT file opened for its RNTuples: the envelope a standalone read needs.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import file as _engine
from pyrootfile.rntuple.file import (
    MAGIC as MAGIC,
)
from pyrootfile.rntuple.file import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrootfile.rntuple.file import (
    Buffer as Buffer,
)
from pyrootfile.rntuple.file import (
    Key as Key,
)
from pyrootfile.rntuple.file import (
    Path as Path,
)
from pyrootfile.rntuple.file import (
    Source as Source,
)
from pyrootfile.rntuple.file import (
    _directory_record as _directory_record,
)
from pyrootfile.rntuple.file import (
    decompress as decompress,
)
from pyrootfile.rntuple.file import (
    locate as locate,
)
from pyrootfile.rntuple.file import (
    read as read,
)
from pyrootfile.rntuple.file import (
    read_keys as read_keys,
)

__all__ = [
    "Buffer",
    "Key",
    "MAGIC",
    "Path",
    "Source",
    "TYPE_CHECKING",
    "decompress",
    "locate",
    "read",
    "read_keys",
]

import sys as _sys

_sys.modules[__name__] = _engine
