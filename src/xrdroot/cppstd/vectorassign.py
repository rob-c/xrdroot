"""Whole numeric vector copy-assignment keeps the destination object and reserved storage.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import vectorassign as _engine
from pycppstd.vectorassign import (
    _CAPACITIES as _CAPACITIES,
)
from pycppstd.vectorassign import (
    _LAYOUTS as _LAYOUTS,
)
from pycppstd.vectorassign import (
    _array as _array,
)
from pycppstd.vectorassign import (
    _capacity as _capacity,
)
from pycppstd.vectorassign import (
    _layout as _layout,
)
from pycppstd.vectorassign import (
    _original_readers as _original_readers,
)
from pycppstd.vectorassign import (
    _standard_capacity as _standard_capacity,
)
from pycppstd.vectorassign import (
    _storage as _storage,
)
from pycppstd.vectorassign import (
    _writable as _writable,
)
from pycppstd.vectorassign import (
    assigned as assigned,
)
from pycppstd.vectorassign import (
    native as native,
)
from pycppstd.vectorassign import (
    register as register,
)
from pycppstd.vectorassign import (
    register_capacity as register_capacity,
)

__all__ = [
    "assigned",
    "native",
    "register",
    "register_capacity",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
