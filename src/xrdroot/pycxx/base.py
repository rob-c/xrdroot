"""The state every part of the emitter shares: the program, the output, the scopes.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.base import (
    CType as CType,
)
from pycxx.base import (
    EmitterBase as EmitterBase,
)
from pycxx.base import (
    FreeOperator as FreeOperator,
)
from pycxx.base import (
    Node as Node,
)
from pycxx.base import (
    Out as Out,
)
from pycxx.base import (
    P as P,
)
from pycxx.base import (
    Program as Program,
)
from pycxx.base import (
    Refusal as Refusal,
)
from pycxx.base import (
    Scope as Scope,
)
from pycxx.base import (
    Symbol as Symbol,
)
from pycxx.base import (
    Where as Where,
)
from pycxx.base import (
    Writer as Writer,
)
from pycxx.base import (
    active as active,
)
from pycxx.base import (
    contextmanager as contextmanager,
)
from pycxx.base import (
    free_operators as free_operators,
)
from pycxx.base import (
    python_name as python_name,
)
from pycxx.base import (
    python_operator as python_operator,
)
from pycxx.base import (
    taken as taken,
)

from pycxx import base as _engine

__all__ = [
    "CType",
    "EmitterBase",
    "FreeOperator",
    "Node",
    "Out",
    "P",
    "Program",
    "Refusal",
    "Scope",
    "Symbol",
    "Where",
    "Writer",
    "active",
    "contextmanager",
    "free_operators",
    "python_name",
    "python_operator",
    "taken",
]

import sys as _sys

_sys.modules[__name__] = _engine
