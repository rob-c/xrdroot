"""``std::bitset<N>``: ``N`` bits held as an integer, bit 0 the lowest, as C++ holds them.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import bitset as _engine
from pycxx.std.bitset import (
    Bitset as Bitset,
)
from pycxx.std.bitset import (
    _BitsetTemplate as _BitsetTemplate,
)
from pycxx.std.bitset import (
    bitset as bitset,
)

__all__ = [
    "Bitset",
    "bitset",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
