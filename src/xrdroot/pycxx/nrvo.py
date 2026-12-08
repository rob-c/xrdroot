"""Choose a small, statically certified subset of optional named return-value elision.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.nrvo import (
    _CONTAINERS as _CONTAINERS,
)
from pycxx.nrvo import (
    Assign as Assign,
)
from pycxx.nrvo import (
    Candidate as Candidate,
)
from pycxx.nrvo import (
    ClassDecl as ClassDecl,
)
from pycxx.nrvo import (
    CType as CType,
)
from pycxx.nrvo import (
    DeclStmt as DeclStmt,
)
from pycxx.nrvo import (
    Expr as Expr,
)
from pycxx.nrvo import (
    Function as Function,
)
from pycxx.nrvo import (
    Lambda as Lambda,
)
from pycxx.nrvo import (
    Name as Name,
)
from pycxx.nrvo import (
    Node as Node,
)
from pycxx.nrvo import (
    Program as Program,
)
from pycxx.nrvo import (
    Return as Return,
)
from pycxx.nrvo import (
    Try as Try,
)
from pycxx.nrvo import (
    Unary as Unary,
)
from pycxx.nrvo import (
    VarDecl as VarDecl,
)
from pycxx.nrvo import (
    _alias_write as _alias_write,
)
from pycxx.nrvo import (
    _binding as _binding,
)
from pycxx.nrvo import (
    _body as _body,
)
from pycxx.nrvo import (
    _declaration as _declaration,
)
from pycxx.nrvo import (
    _family as _family,
)
from pycxx.nrvo import (
    _fresh as _fresh,
)
from pycxx.nrvo import (
    _function as _function,
)
from pycxx.nrvo import (
    _named as _named,
)
from pycxx.nrvo import (
    _native_type as _native_type,
)
from pycxx.nrvo import (
    _qualified as _qualified,
)
from pycxx.nrvo import (
    _rebound as _rebound,
)
from pycxx.nrvo import (
    _references as _references,
)
from pycxx.nrvo import (
    _same_type as _same_type,
)
from pycxx.nrvo import (
    _tail as _tail,
)
from pycxx.nrvo import (
    _unique_binding as _unique_binding,
)
from pycxx.nrvo import (
    active as active,
)
from pycxx.nrvo import (
    candidate as candidate,
)
from pycxx.nrvo import (
    dataclass as dataclass,
)
from pycxx.nrvo import (
    walk as walk,
)

from pycxx import nrvo as _engine

__all__ = [
    "Assign",
    "CType",
    "Candidate",
    "ClassDecl",
    "DeclStmt",
    "Expr",
    "Function",
    "Lambda",
    "Name",
    "Node",
    "Program",
    "Return",
    "Try",
    "Unary",
    "VarDecl",
    "active",
    "candidate",
    "dataclass",
    "walk",
]

import sys as _sys

_sys.modules[__name__] = _engine
