"""Column encodings: how a page's bytes become values, and back.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import columns as _engine
from pyrootfile.rntuple.columns import (
    ENCODINGS as ENCODINGS,
)
from pyrootfile.rntuple.columns import (
    SWITCH as SWITCH,
)
from pyrootfile.rntuple.columns import (
    Encoding as Encoding,
)
from pyrootfile.rntuple.columns import (
    _bitfield as _bitfield,
)
from pyrootfile.rntuple.columns import (
    _packbits as _packbits,
)
from pyrootfile.rntuple.columns import (
    _quantized as _quantized,
)
from pyrootfile.rntuple.columns import (
    _real32 as _real32,
)
from pyrootfile.rntuple.columns import (
    _truncated as _truncated,
)
from pyrootfile.rntuple.columns import (
    _unsplit as _unsplit,
)
from pyrootfile.rntuple.columns import (
    _unzigzag as _unzigzag,
)
from pyrootfile.rntuple.columns import (
    decode as decode,
)
from pyrootfile.rntuple.columns import (
    element_bytes as element_bytes,
)
from pyrootfile.rntuple.columns import (
    encode as encode,
)
from pyrootfile.rntuple.columns import (
    encoding as encoding,
)
from pyrootfile.rntuple.columns import (
    stored_size as stored_size,
)

__all__ = [
    "ENCODINGS",
    "Encoding",
    "SWITCH",
    "decode",
    "element_bytes",
    "encode",
    "encoding",
    "stored_size",
]

import sys as _sys

_sys.modules[__name__] = _engine
