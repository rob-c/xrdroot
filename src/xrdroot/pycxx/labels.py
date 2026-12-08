"""``goto`` and its labels, turned into the loop a jump back to one is.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.labels import (
    OWNING as OWNING,
)
from pycxx.labels import (
    Block as Block,
)
from pycxx.labels import (
    Break as Break,
)
from pycxx.labels import (
    Case as Case,
)
from pycxx.labels import (
    Continue as Continue,
)
from pycxx.labels import (
    DoWhile as DoWhile,
)
from pycxx.labels import (
    For as For,
)
from pycxx.labels import (
    Goto as Goto,
)
from pycxx.labels import (
    Label as Label,
)
from pycxx.labels import (
    Lambda as Lambda,
)
from pycxx.labels import (
    Literal as Literal,
)
from pycxx.labels import (
    Node as Node,
)
from pycxx.labels import (
    RangeFor as RangeFor,
)
from pycxx.labels import (
    Refusal as Refusal,
)
from pycxx.labels import (
    Stmt as Stmt,
)
from pycxx.labels import (
    Switch as Switch,
)
from pycxx.labels import (
    Where as Where,
)
from pycxx.labels import (
    While as While,
)
from pycxx.labels import (
    _blocks as _blocks,
)
from pycxx.labels import (
    _headed as _headed,
)
from pycxx.labels import (
    _jumps_to as _jumps_to,
)
from pycxx.labels import (
    _retry as _retry,
)
from pycxx.labels import (
    _within as _within,
)
from pycxx.labels import (
    children as children,
)
from pycxx.labels import (
    lower as lower,
)

from pycxx import labels as _engine

__all__ = [
    "Block",
    "Break",
    "Case",
    "Continue",
    "DoWhile",
    "For",
    "Goto",
    "Label",
    "Lambda",
    "Literal",
    "Node",
    "OWNING",
    "RangeFor",
    "Refusal",
    "Stmt",
    "Switch",
    "Where",
    "While",
    "children",
    "lower",
]

import sys as _sys

_sys.modules[__name__] = _engine
