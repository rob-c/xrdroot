"""XXH3-64, the checksum every RNTuple envelope, page and anchor carries.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import checksum as _engine
from pyrntuple.checksum import (
    _ACC0 as _ACC0,
)
from pyrntuple.checksum import (
    _KEYS as _KEYS,
)
from pyrntuple.checksum import (
    _LOW as _LOW,
)
from pyrntuple.checksum import (
    _SWAP as _SWAP,
)
from pyrntuple.checksum import (
    _WORDS as _WORDS,
)
from pyrntuple.checksum import (
    BLOCK as BLOCK,
)
from pyrntuple.checksum import (
    M64 as M64,
)
from pyrntuple.checksum import (
    MX1 as MX1,
)
from pyrntuple.checksum import (
    MX2 as MX2,
)
from pyrntuple.checksum import (
    P32_1 as P32_1,
)
from pyrntuple.checksum import (
    P32_2 as P32_2,
)
from pyrntuple.checksum import (
    P32_3 as P32_3,
)
from pyrntuple.checksum import (
    P64_1 as P64_1,
)
from pyrntuple.checksum import (
    P64_2 as P64_2,
)
from pyrntuple.checksum import (
    P64_3 as P64_3,
)
from pyrntuple.checksum import (
    P64_4 as P64_4,
)
from pyrntuple.checksum import (
    P64_5 as P64_5,
)
from pyrntuple.checksum import (
    SECRET as SECRET,
)
from pyrntuple.checksum import (
    STRIPE as STRIPE,
)
from pyrntuple.checksum import (
    STRIPES_PER_BLOCK as STRIPES_PER_BLOCK,
)
from pyrntuple.checksum import (
    _avalanche as _avalanche,
)
from pyrntuple.checksum import (
    _fast as _fast,
)
from pyrntuple.checksum import (
    _fold as _fold,
)
from pyrntuple.checksum import (
    _long as _long,
)
from pyrntuple.checksum import (
    _mix16 as _mix16,
)
from pyrntuple.checksum import (
    _rotl as _rotl,
)
from pyrntuple.checksum import (
    _rrmxmx as _rrmxmx,
)
from pyrntuple.checksum import (
    _scramble as _scramble,
)
from pyrntuple.checksum import (
    _short as _short,
)
from pyrntuple.checksum import (
    _stripes as _stripes,
)
from pyrntuple.checksum import (
    _u32 as _u32,
)
from pyrntuple.checksum import (
    _u64 as _u64,
)
from pyrntuple.checksum import (
    _upto3 as _upto3,
)
from pyrntuple.checksum import (
    _upto8 as _upto8,
)
from pyrntuple.checksum import (
    _upto16 as _upto16,
)
from pyrntuple.checksum import (
    _upto128 as _upto128,
)
from pyrntuple.checksum import (
    _upto240 as _upto240,
)
from pyrntuple.checksum import (
    _xxh64_avalanche as _xxh64_avalanche,
)
from pyrntuple.checksum import (
    checksum as checksum,
)
from pyrntuple.checksum import (
    verifying as verifying,
)
from pyrntuple.checksum import (
    xxh3_64 as xxh3_64,
)

__all__ = [
    "BLOCK",
    "M64",
    "MX1",
    "MX2",
    "P32_1",
    "P32_2",
    "P32_3",
    "P64_1",
    "P64_2",
    "P64_3",
    "P64_4",
    "P64_5",
    "SECRET",
    "STRIPE",
    "STRIPES_PER_BLOCK",
    "checksum",
    "verifying",
    "xxh3_64",
]

import sys as _sys

_sys.modules[__name__] = _engine
