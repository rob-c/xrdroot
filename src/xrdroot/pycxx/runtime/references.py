"""What a translation calls to write through a reference: the standard's, over :mod:`cppstd`.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import references as _engine
from pycxx.runtime.references import (
    IGNORE as IGNORE,
)
from pycxx.runtime.references import (
    Tie as Tie,
)
from pycxx.runtime.references import (
    _vector_assigned as _vector_assigned,
)
from pycxx.runtime.references import (
    assign_call as assign_call,
)
from pycxx.runtime.references import (
    assign_into as assign_into,
)
from pycxx.runtime.references import (
    assign_method as assign_method,
)
from pycxx.runtime.references import (
    assign_vector as assign_vector,
)
from pycxx.runtime.references import (
    increment_reference as increment_reference,
)
from pycxx.runtime.references import (
    reinterpreted as reinterpreted,
)
from pycxx.runtime.references import (
    store_reference as store_reference,
)
from pycxx.runtime.references import (
    store_through as store_through,
)
from pycxx.runtime.references import (
    tie as tie,
)

__all__ = [
    "IGNORE",
    "Tie",
    "assign_call",
    "assign_into",
    "assign_method",
    "assign_vector",
    "increment_reference",
    "reinterpreted",
    "store_reference",
    "store_through",
    "tie",
]

import sys as _sys

_sys.modules[__name__] = _engine
