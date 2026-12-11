"""The blocks a ROOT file (and so an RNTuple's pages) are compressed into, undone.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import compress as _engine
from pyrootfile.rntuple.compress import (
    HEADER as HEADER,
)
from pyrootfile.rntuple.compress import (
    NAMES as NAMES,
)

# zstandard arrives as a package the engine asks for only where it is installed - Python's
# own zlib fills the RNTuple read in otherwise - so a clean environment imports without
# this name, and the wrapper follows it. The lz4 names are always bound, ``None`` where
# the codec is absent, and stay plain re-exports.
try:
    from pyrootfile.rntuple.compress import (
        ZstdDecompressor as ZstdDecompressor,
    )
except ImportError:  # pragma: no cover - before 3.14, where zstandard fills in
    pass
from pyrootfile.rntuple.compress import (
    LZ4BlockError as LZ4BlockError,
)
from pyrootfile.rntuple.compress import (
    _lz4 as _lz4,
)
from pyrootfile.rntuple.compress import (  # type: ignore[attr-defined]  # the lz4 codec's fast path,
    # None where the extra is absent, which an as-import cannot tell the checker
    _lz4_fast as _lz4_fast,
)
from pyrootfile.rntuple.compress import (
    _lz4_length as _lz4_length,
)
from pyrootfile.rntuple.compress import (
    _lz4_match as _lz4_match,
)
from pyrootfile.rntuple.compress import (
    _lzma as _lzma,
)
from pyrootfile.rntuple.compress import (
    _old as _old,
)
from pyrootfile.rntuple.compress import (
    _unpack_lz4 as _unpack_lz4,
)
from pyrootfile.rntuple.compress import (
    _xxh64_fast as _xxh64_fast,
)
from pyrootfile.rntuple.compress import (
    _zstd as _zstd,
)
from pyrootfile.rntuple.compress import (
    algorithm as algorithm,
)
from pyrootfile.rntuple.compress import (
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
