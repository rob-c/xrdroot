"""What a name means where it is used: the scopes of a translation and their symbols.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.symbols import (
    RESERVED as RESERVED,
)
from pycxx.symbols import (
    CType as CType,
)
from pycxx.symbols import (
    Scope as Scope,
)
from pycxx.symbols import (
    Symbol as Symbol,
)
from pycxx.symbols import (
    active as active,
)
from pycxx.symbols import (
    dataclass as dataclass,
)
from pycxx.symbols import (
    field as field,
)
from pycxx.symbols import (
    member_name as member_name,
)
from pycxx.symbols import (
    python_name as python_name,
)

from pycxx import symbols as _engine

__all__ = [
    "CType",
    "RESERVED",
    "Scope",
    "Symbol",
    "active",
    "dataclass",
    "field",
    "member_name",
    "python_name",
]

import sys as _sys

_sys.modules[__name__] = _engine
