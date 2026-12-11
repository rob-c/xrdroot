"""C++ reference stores and copy-assignment preserve their destination lvalues.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import references as _engine
from pycxx.std.references import (
    IGNORE as IGNORE,
)
from pycxx.std.references import (
    Tie as Tie,
)
from pycxx.std.references import (
    _Ignore as _Ignore,
)
from pycxx.std.references import (
    _vector_assigned as _vector_assigned,
)
from pycxx.std.references import (
    assign_call as assign_call,
)
from pycxx.std.references import (
    assign_into as assign_into,
)
from pycxx.std.references import (
    assign_vector as assign_vector,
)
from pycxx.std.references import (
    increment_reference as increment_reference,
)
from pycxx.std.references import (
    store_reference as store_reference,
)
from pycxx.std.references import (
    store_through as store_through,
)
from pycxx.std.references import (
    tie as tie,
)
from pycxx.std.references import (
    value_copy as value_copy,
)

__all__ = [
    "IGNORE",
    "Tie",
    "assign_call",
    "assign_into",
    "assign_vector",
    "increment_reference",
    "store_reference",
    "store_through",
    "tie",
    "value_copy",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
