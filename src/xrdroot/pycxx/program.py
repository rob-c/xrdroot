"""The whole macro at a glance, before a line of Python is written.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.program import (
    Binary as Binary,
)
from pycxx.program import (
    Block as Block,
)
from pycxx.program import (
    Call as Call,
)
from pycxx.program import (
    ClassDecl as ClassDecl,
)
from pycxx.program import (
    ClassInfo as ClassInfo,
)
from pycxx.program import (
    CType as CType,
)
from pycxx.program import (
    DeclStmt as DeclStmt,
)
from pycxx.program import (
    EnumDecl as EnumDecl,
)
from pycxx.program import (
    Expr as Expr,
)
from pycxx.program import (
    Function as Function,
)
from pycxx.program import (
    InitList as InitList,
)
from pycxx.program import (
    Lambda as Lambda,
)
from pycxx.program import (
    Literal as Literal,
)
from pycxx.program import (
    Member as Member,
)
from pycxx.program import (
    Name as Name,
)
from pycxx.program import (
    Namespace as Namespace,
)
from pycxx.program import (
    New as New,
)
from pycxx.program import (
    Node as Node,
)
from pycxx.program import (
    Param as Param,
)
from pycxx.program import (
    Program as Program,
)
from pycxx.program import (
    Refusal as Refusal,
)
from pycxx.program import (
    Stmt as Stmt,
)
from pycxx.program import (
    Templates as Templates,
)
from pycxx.program import (
    Typedef as Typedef,
)
from pycxx.program import (
    Unary as Unary,
)
from pycxx.program import (
    Unit as Unit,
)
from pycxx.program import (
    VarDecl as VarDecl,
)
from pycxx.program import (
    _all as _all,
)
from pycxx.program import (
    _declared as _declared,
)
from pycxx.program import (
    _declared_only as _declared_only,
)
from pycxx.program import (
    _merged as _merged,
)
from pycxx.program import (
    _nodes as _nodes,
)
from pycxx.program import (
    _overload_key as _overload_key,
)
from pycxx.program import (
    _partial as _partial,
)
from pycxx.program import (
    _referring as _referring,
)
from pycxx.program import (
    _same_signature as _same_signature,
)
from pycxx.program import (
    _same_type as _same_type,
)
from pycxx.program import (
    _same_type_key as _same_type_key,
)
from pycxx.program import (
    _written as _written,
)
from pycxx.program import (
    active as active,
)
from pycxx.program import (
    by_reference as by_reference,
)
from pycxx.program import (
    children as children,
)
from pycxx.program import (
    dataclass as dataclass,
)
from pycxx.program import (
    field as field,
)
from pycxx.program import (
    sized as sized,
)
from pycxx.program import (
    walk as walk,
)

from pycxx import program as _engine

__all__ = [
    "Binary",
    "Block",
    "CType",
    "Call",
    "ClassDecl",
    "ClassInfo",
    "DeclStmt",
    "EnumDecl",
    "Expr",
    "Function",
    "InitList",
    "Lambda",
    "Literal",
    "Member",
    "Name",
    "Namespace",
    "New",
    "Node",
    "Param",
    "Program",
    "Refusal",
    "Stmt",
    "Templates",
    "Typedef",
    "Unary",
    "Unit",
    "VarDecl",
    "active",
    "by_reference",
    "children",
    "dataclass",
    "field",
    "sized",
    "walk",
]

import sys as _sys

_sys.modules[__name__] = _engine
