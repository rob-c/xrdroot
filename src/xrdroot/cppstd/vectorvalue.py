"""C++ vector elements are values; a copied pointer still names its original object.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import vectorvalue as _engine
from pycppstd.vectorvalue import (
    _KINDS as _KINDS,
)
from pycppstd.vectorvalue import (
    _assign_nested as _assign_nested,
)
from pycppstd.vectorvalue import (
    _Kind as _Kind,
)
from pycppstd.vectorvalue import (
    _numeric_storage as _numeric_storage,
)
from pycppstd.vectorvalue import (
    _original_readers as _original_readers,
)
from pycppstd.vectorvalue import (
    assigned as assigned,
)
from pycppstd.vectorvalue import (
    converted as converted,
)
from pycppstd.vectorvalue import (
    dataclass as dataclass,
)
from pycppstd.vectorvalue import (
    native as native,
)
from pycppstd.vectorvalue import (
    numeric_input as numeric_input,
)
from pycppstd.vectorvalue import (
    register as register,
)

__all__ = [
    "assigned",
    "converted",
    "dataclass",
    "native",
    "numeric_input",
    "register",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
