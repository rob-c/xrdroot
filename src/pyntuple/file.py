"""A ROOT file opened for its RNTuples: the envelope a standalone read needs.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import file as _engine
from pyrntuple.file import (
    MAGIC as MAGIC,
)
from pyrntuple.file import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrntuple.file import (
    Buffer as Buffer,
)
from pyrntuple.file import (
    Key as Key,
)
from pyrntuple.file import (
    Path as Path,
)
from pyrntuple.file import (
    Source as Source,
)
from pyrntuple.file import (
    _directory_record as _directory_record,
)
from pyrntuple.file import (
    decompress as decompress,
)
from pyrntuple.file import (
    locate as locate,
)
from pyrntuple.file import (
    read as read,
)
from pyrntuple.file import (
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
