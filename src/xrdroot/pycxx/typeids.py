"""What ``typeid`` needs of a type: its full C++ spelling, and whether it is polymorphic.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.typeids import (
    ClassDecl as ClassDecl,
)
from pycxx.typeids import (
    ClassInfo as ClassInfo,
)
from pycxx.typeids import (
    CType as CType,
)
from pycxx.typeids import (
    EnumDecl as EnumDecl,
)
from pycxx.typeids import (
    Namespace as Namespace,
)
from pycxx.typeids import (
    Stmt as Stmt,
)
from pycxx.typeids import (
    _argument as _argument,
)
from pycxx.typeids import (
    polymorphic as polymorphic,
)
from pycxx.typeids import (
    qualified_names as qualified_names,
)
from pycxx.typeids import (
    spelled as spelled,
)

from pycxx import typeids as _engine

__all__ = [
    "CType",
    "ClassDecl",
    "ClassInfo",
    "EnumDecl",
    "Namespace",
    "Stmt",
    "polymorphic",
    "qualified_names",
    "spelled",
]

import sys as _sys

_sys.modules[__name__] = _engine
