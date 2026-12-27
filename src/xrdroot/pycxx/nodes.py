"""The syntax tree of a macro: what the parser builds and the emitter walks.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.nodes import (
    Assign as Assign,
)
from pycxx.nodes import (
    Base as Base,
)
from pycxx.nodes import (
    Binary as Binary,
)
from pycxx.nodes import (
    Block as Block,
)
from pycxx.nodes import (
    Break as Break,
)
from pycxx.nodes import (
    Call as Call,
)
from pycxx.nodes import (
    Capture as Capture,
)
from pycxx.nodes import (
    Case as Case,
)
from pycxx.nodes import (
    Cast as Cast,
)
from pycxx.nodes import (
    ClassDecl as ClassDecl,
)
from pycxx.nodes import (
    Comma as Comma,
)
from pycxx.nodes import (
    Continue as Continue,
)
from pycxx.nodes import (
    CType as CType,
)
from pycxx.nodes import (
    Decl as Decl,
)
from pycxx.nodes import (
    DeclStmt as DeclStmt,
)
from pycxx.nodes import (
    Delete as Delete,
)
from pycxx.nodes import (
    DoWhile as DoWhile,
)
from pycxx.nodes import (
    Empty as Empty,
)
from pycxx.nodes import (
    EnumDecl as EnumDecl,
)
from pycxx.nodes import (
    Expr as Expr,
)
from pycxx.nodes import (
    ExprStmt as ExprStmt,
)
from pycxx.nodes import (
    For as For,
)
from pycxx.nodes import (
    Function as Function,
)
from pycxx.nodes import (
    Goto as Goto,
)
from pycxx.nodes import (
    Handler as Handler,
)
from pycxx.nodes import (
    If as If,
)
from pycxx.nodes import (
    Index as Index,
)
from pycxx.nodes import (
    InitList as InitList,
)
from pycxx.nodes import (
    Label as Label,
)
from pycxx.nodes import (
    Lambda as Lambda,
)
from pycxx.nodes import (
    Literal as Literal,
)
from pycxx.nodes import (
    Member as Member,
)
from pycxx.nodes import (
    Name as Name,
)
from pycxx.nodes import (
    Namespace as Namespace,
)
from pycxx.nodes import (
    New as New,
)
from pycxx.nodes import (
    Node as Node,
)
from pycxx.nodes import (
    Param as Param,
)
from pycxx.nodes import (
    RangeFor as RangeFor,
)
from pycxx.nodes import (
    Return as Return,
)
from pycxx.nodes import (
    SizeOf as SizeOf,
)
from pycxx.nodes import (
    Stmt as Stmt,
)
from pycxx.nodes import (
    Switch as Switch,
)
from pycxx.nodes import (
    Ternary as Ternary,
)
from pycxx.nodes import (
    This as This,
)
from pycxx.nodes import (
    Throw as Throw,
)
from pycxx.nodes import (
    Try as Try,
)
from pycxx.nodes import (
    Typedef as Typedef,
)
from pycxx.nodes import (
    TypeId as TypeId,
)
from pycxx.nodes import (
    Unary as Unary,
)
from pycxx.nodes import (
    Unit as Unit,
)
from pycxx.nodes import (
    UsingDecl as UsingDecl,
)
from pycxx.nodes import (
    VarDecl as VarDecl,
)
from pycxx.nodes import (
    Where as Where,
)
from pycxx.nodes import (
    While as While,
)
from pycxx.nodes import (
    dataclass as dataclass,
)
from pycxx.nodes import (
    field as field,
)

from pycxx import nodes as _engine

__all__ = [
    "Assign",
    "Base",
    "Binary",
    "Block",
    "Break",
    "CType",
    "Call",
    "Capture",
    "Case",
    "Cast",
    "ClassDecl",
    "Comma",
    "Continue",
    "Decl",
    "DeclStmt",
    "Delete",
    "DoWhile",
    "Empty",
    "EnumDecl",
    "Expr",
    "ExprStmt",
    "For",
    "Function",
    "Goto",
    "Handler",
    "If",
    "Index",
    "InitList",
    "Label",
    "Lambda",
    "Literal",
    "Member",
    "Name",
    "Namespace",
    "New",
    "Node",
    "Param",
    "RangeFor",
    "Return",
    "SizeOf",
    "Stmt",
    "Switch",
    "Ternary",
    "This",
    "Throw",
    "Try",
    "TypeId",
    "Typedef",
    "Unary",
    "Unit",
    "UsingDecl",
    "VarDecl",
    "Where",
    "While",
    "dataclass",
    "field",
]

import sys as _sys

_sys.modules[__name__] = _engine
