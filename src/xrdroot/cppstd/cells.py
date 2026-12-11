"""Addresses across the Python boundary: what ``&x`` becomes when ``x`` is a number.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import cells as _engine
from pycxx.std.cells import (
    NUMBERS as NUMBERS,
)
from pycxx.std.cells import (
    SEEN as SEEN,
)
from pycxx.std.cells import (
    AttrRef as AttrRef,
)
from pycxx.std.cells import (
    Cell as Cell,
)
from pycxx.std.cells import (
    Dangling as Dangling,
)
from pycxx.std.cells import (
    ItemRef as ItemRef,
)
from pycxx.std.cells import (
    ObjectAddress as ObjectAddress,
)
from pycxx.std.cells import (
    ObjectBytes as ObjectBytes,
)
from pycxx.std.cells import (
    Static as Static,
)
from pycxx.std.cells import (
    _further as _further,
)
from pycxx.std.cells import (
    _member_at as _member_at,
)
from pycxx.std.cells import (
    _member_starts as _member_starts,
)
from pycxx.std.cells import (
    _only_zero as _only_zero,
)
from pycxx.std.cells import (
    address_of as address_of,
)
from pycxx.std.cells import (
    byte_offset as byte_offset,
)
from pycxx.std.cells import (
    integer_cast as integer_cast,
)
from pycxx.std.cells import (
    load as load,
)
from pycxx.std.cells import (
    pointer_at as pointer_at,
)
from pycxx.std.cells import (
    pointer_now as pointer_now,
)
from pycxx.std.cells import (
    store as store,
)

__all__ = [
    "AttrRef",
    "Cell",
    "Dangling",
    "ItemRef",
    "NUMBERS",
    "ObjectAddress",
    "ObjectBytes",
    "SEEN",
    "Static",
    "address_of",
    "byte_offset",
    "integer_cast",
    "load",
    "pointer_at",
    "pointer_now",
    "store",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
