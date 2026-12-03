"""The blocks a ROOT file (and so an RNTuple's pages) are compressed into, undone.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import compress as _engine
from pyrntuple.compress import (
    HEADER as HEADER,
)
from pyrntuple.compress import (
    NAMES as NAMES,
)
from pyrntuple.compress import (
    LZ4BlockError as LZ4BlockError,
)
from pyrntuple.compress import (
    ZstdDecompressor as ZstdDecompressor,
)
from pyrntuple.compress import (
    _lz4 as _lz4,
)
from pyrntuple.compress import (
    _lz4_fast as _lz4_fast,
)
from pyrntuple.compress import (
    _lz4_length as _lz4_length,
)
from pyrntuple.compress import (
    _lz4_match as _lz4_match,
)
from pyrntuple.compress import (
    _lzma as _lzma,
)
from pyrntuple.compress import (
    _old as _old,
)
from pyrntuple.compress import (
    _unpack_lz4 as _unpack_lz4,
)
from pyrntuple.compress import (
    _xxh64_fast as _xxh64_fast,
)
from pyrntuple.compress import (
    _zstd as _zstd,
)
from pyrntuple.compress import (
    algorithm as algorithm,
)
from pyrntuple.compress import (
    decompress as decompress,
)

__all__ = [
    "HEADER",
    "LZ4BlockError",
    "NAMES",
    "ZstdDecompressor",
    "algorithm",
    "decompress",
]

import sys as _sys

_sys.modules[__name__] = _engine
