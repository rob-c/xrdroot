"""Addresses across the Python boundary: what ``&x`` becomes when ``x`` is a number.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import cells as _engine
from pycppstd.cells import (
    NUMBERS as NUMBERS,
)
from pycppstd.cells import (
    SEEN as SEEN,
)
from pycppstd.cells import (
    AttrRef as AttrRef,
)
from pycppstd.cells import (
    Cell as Cell,
)
from pycppstd.cells import (
    Dangling as Dangling,
)
from pycppstd.cells import (
    ItemRef as ItemRef,
)
from pycppstd.cells import (
    ObjectAddress as ObjectAddress,
)
from pycppstd.cells import (
    ObjectBytes as ObjectBytes,
)
from pycppstd.cells import (
    Static as Static,
)
from pycppstd.cells import (
    _further as _further,
)
from pycppstd.cells import (
    _member_at as _member_at,
)
from pycppstd.cells import (
    _member_starts as _member_starts,
)
from pycppstd.cells import (
    _only_zero as _only_zero,
)
from pycppstd.cells import (
    address_of as address_of,
)
from pycppstd.cells import (
    byte_offset as byte_offset,
)
from pycppstd.cells import (
    integer_cast as integer_cast,
)
from pycppstd.cells import (
    load as load,
)
from pycppstd.cells import (
    pointer_at as pointer_at,
)
from pycppstd.cells import (
    pointer_now as pointer_now,
)
from pycppstd.cells import (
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
