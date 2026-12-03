"""Column encodings: how a page's bytes become values, and back.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import columns as _engine
from pyrntuple.columns import (
    ENCODINGS as ENCODINGS,
)
from pyrntuple.columns import (
    SWITCH as SWITCH,
)
from pyrntuple.columns import (
    Encoding as Encoding,
)
from pyrntuple.columns import (
    _bitfield as _bitfield,
)
from pyrntuple.columns import (
    _packbits as _packbits,
)
from pyrntuple.columns import (
    _quantized as _quantized,
)
from pyrntuple.columns import (
    _real32 as _real32,
)
from pyrntuple.columns import (
    _truncated as _truncated,
)
from pyrntuple.columns import (
    _unsplit as _unsplit,
)
from pyrntuple.columns import (
    _unzigzag as _unzigzag,
)
from pyrntuple.columns import (
    decode as decode,
)
from pyrntuple.columns import (
    element_bytes as element_bytes,
)
from pyrntuple.columns import (
    encode as encode,
)
from pyrntuple.columns import (
    encoding as encoding,
)
from pyrntuple.columns import (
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
