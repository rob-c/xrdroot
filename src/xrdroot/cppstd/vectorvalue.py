"""C++ vector elements are values; a copied pointer still names its original object.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import vectorvalue as _engine
from pycxx.std.vectorvalue import (
    _KINDS as _KINDS,
)
from pycxx.std.vectorvalue import (
    _assign_nested as _assign_nested,
)
from pycxx.std.vectorvalue import (
    _Kind as _Kind,
)
from pycxx.std.vectorvalue import (
    _numeric_storage as _numeric_storage,
)
from pycxx.std.vectorvalue import (
    _original_readers as _original_readers,
)
from pycxx.std.vectorvalue import (
    assigned as assigned,
)
from pycxx.std.vectorvalue import (
    converted as converted,
)
from pycxx.std.vectorvalue import (
    dataclass as dataclass,
)
from pycxx.std.vectorvalue import (
    native as native,
)
from pycxx.std.vectorvalue import (
    numeric_input as numeric_input,
)
from pycxx.std.vectorvalue import (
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
