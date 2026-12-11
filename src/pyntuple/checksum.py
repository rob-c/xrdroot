"""XXH3-64, the checksum every RNTuple envelope, page and anchor carries.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import checksum as _engine
from pyrootfile.rntuple.checksum import (
    _ACC0 as _ACC0,
)
from pyrootfile.rntuple.checksum import (
    _KEYS as _KEYS,
)
from pyrootfile.rntuple.checksum import (
    _LOW as _LOW,
)
from pyrootfile.rntuple.checksum import (
    _SWAP as _SWAP,
)
from pyrootfile.rntuple.checksum import (
    _WORDS as _WORDS,
)
from pyrootfile.rntuple.checksum import (
    BLOCK as BLOCK,
)
from pyrootfile.rntuple.checksum import (
    M64 as M64,
)
from pyrootfile.rntuple.checksum import (
    MX1 as MX1,
)
from pyrootfile.rntuple.checksum import (
    MX2 as MX2,
)
from pyrootfile.rntuple.checksum import (
    P32_1 as P32_1,
)
from pyrootfile.rntuple.checksum import (
    P32_2 as P32_2,
)
from pyrootfile.rntuple.checksum import (
    P32_3 as P32_3,
)
from pyrootfile.rntuple.checksum import (
    P64_1 as P64_1,
)
from pyrootfile.rntuple.checksum import (
    P64_2 as P64_2,
)
from pyrootfile.rntuple.checksum import (
    P64_3 as P64_3,
)
from pyrootfile.rntuple.checksum import (
    P64_4 as P64_4,
)
from pyrootfile.rntuple.checksum import (
    P64_5 as P64_5,
)
from pyrootfile.rntuple.checksum import (
    SECRET as SECRET,
)
from pyrootfile.rntuple.checksum import (
    STRIPE as STRIPE,
)
from pyrootfile.rntuple.checksum import (
    STRIPES_PER_BLOCK as STRIPES_PER_BLOCK,
)
from pyrootfile.rntuple.checksum import (
    _avalanche as _avalanche,
)
from pyrootfile.rntuple.checksum import (
    _fast as _fast,
)
from pyrootfile.rntuple.checksum import (
    _fold as _fold,
)
from pyrootfile.rntuple.checksum import (
    _long as _long,
)
from pyrootfile.rntuple.checksum import (
    _mix16 as _mix16,
)
from pyrootfile.rntuple.checksum import (
    _rotl as _rotl,
)
from pyrootfile.rntuple.checksum import (
    _rrmxmx as _rrmxmx,
)
from pyrootfile.rntuple.checksum import (
    _scramble as _scramble,
)
from pyrootfile.rntuple.checksum import (
    _short as _short,
)
from pyrootfile.rntuple.checksum import (
    _stripes as _stripes,
)
from pyrootfile.rntuple.checksum import (
    _u32 as _u32,
)
from pyrootfile.rntuple.checksum import (
    _u64 as _u64,
)
from pyrootfile.rntuple.checksum import (
    _upto3 as _upto3,
)
from pyrootfile.rntuple.checksum import (
    _upto8 as _upto8,
)
from pyrootfile.rntuple.checksum import (
    _upto16 as _upto16,
)
from pyrootfile.rntuple.checksum import (
    _upto128 as _upto128,
)
from pyrootfile.rntuple.checksum import (
    _upto240 as _upto240,
)
from pyrootfile.rntuple.checksum import (
    _xxh64_avalanche as _xxh64_avalanche,
)
from pyrootfile.rntuple.checksum import (
    checksum as checksum,
)
from pyrootfile.rntuple.checksum import (
    verifying as verifying,
)
from pyrootfile.rntuple.checksum import (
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
