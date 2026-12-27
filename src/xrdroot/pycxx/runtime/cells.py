"""Compatibility imports retain the generic C++ implementation and type identities.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import cells as _engine
from pycxx.runtime.cells import (
    AttrRef as AttrRef,
)
from pycxx.runtime.cells import (
    Cell as Cell,
)
from pycxx.runtime.cells import (
    Dangling as Dangling,
)
from pycxx.runtime.cells import (
    ItemRef as ItemRef,
)
from pycxx.runtime.cells import (
    ObjectAddress as ObjectAddress,
)
from pycxx.runtime.cells import (
    Static as Static,
)
from pycxx.runtime.cells import (
    _only_zero as _only_zero,
)
from pycxx.runtime.cells import (
    address_of as address_of,
)
from pycxx.runtime.cells import (
    address_order as address_order,
)
from pycxx.runtime.cells import (
    byte_offset as byte_offset,
)
from pycxx.runtime.cells import (
    integer_cast as integer_cast,
)
from pycxx.runtime.cells import (
    load as load,
)
from pycxx.runtime.cells import (
    pointer_at as pointer_at,
)
from pycxx.runtime.cells import (
    pointer_now as pointer_now,
)
from pycxx.runtime.cells import (
    store as store,
)

__all__ = [
    "AttrRef",
    "Cell",
    "Dangling",
    "ItemRef",
    "ObjectAddress",
    "Static",
    "address_of",
    "address_order",
    "byte_offset",
    "integer_cast",
    "load",
    "pointer_at",
    "pointer_now",
    "store",
]

import sys as _sys

_sys.modules[__name__] = _engine
