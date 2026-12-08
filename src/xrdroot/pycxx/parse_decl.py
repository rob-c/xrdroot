"""Reading a macro's declarations: functions, classes, enums, namespaces, templates.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.parse_decl import (
    ACCESS as ACCESS,
)
from pycxx.parse_decl import (
    AFTER_PARAMETERS as AFTER_PARAMETERS,
)
from pycxx.parse_decl import (
    CONSTRUCTOR_WORDS as CONSTRUCTOR_WORDS,
)
from pycxx.parse_decl import (
    Base as Base,
)
from pycxx.parse_decl import (
    Block as Block,
)
from pycxx.parse_decl import (
    Call as Call,
)
from pycxx.parse_decl import (
    ClassDecl as ClassDecl,
)
from pycxx.parse_decl import (
    CType as CType,
)
from pycxx.parse_decl import (
    DeclStmt as DeclStmt,
)
from pycxx.parse_decl import (
    Empty as Empty,
)
from pycxx.parse_decl import (
    EnumDecl as EnumDecl,
)
from pycxx.parse_decl import (
    Expr as Expr,
)
from pycxx.parse_decl import (
    ExprStmt as ExprStmt,
)
from pycxx.parse_decl import (
    Function as Function,
)
from pycxx.parse_decl import (
    Literal as Literal,
)
from pycxx.parse_decl import (
    Member as Member,
)
from pycxx.parse_decl import (
    Namespace as Namespace,
)
from pycxx.parse_decl import (
    NoParse as NoParse,
)
from pycxx.parse_decl import (
    Param as Param,
)
from pycxx.parse_decl import (
    Parser as Parser,
)
from pycxx.parse_decl import (
    Specifiers as Specifiers,
)
from pycxx.parse_decl import (
    Stmt as Stmt,
)
from pycxx.parse_decl import (
    StmtParser as StmtParser,
)
from pycxx.parse_decl import (
    Token as Token,
)
from pycxx.parse_decl import (
    Typedef as Typedef,
)
from pycxx.parse_decl import (
    Unit as Unit,
)
from pycxx.parse_decl import (
    VarDecl as VarDecl,
)
from pycxx.parse_decl import (
    Where as Where,
)
from pycxx.parse_decl import (
    _aligned_name as _aligned_name,
)
from pycxx.parse_decl import (
    _declared_type as _declared_type,
)
from pycxx.parse_decl import (
    _enumerator_values as _enumerator_values,
)
from pycxx.parse_decl import (
    _reached as _reached,
)
from pycxx.parse_decl import (
    _templated as _templated,
)
from pycxx.parse_decl import (
    parse as parse,
)

from pycxx import parse_decl as _engine

__all__ = [
    "ACCESS",
    "AFTER_PARAMETERS",
    "Base",
    "Block",
    "CONSTRUCTOR_WORDS",
    "CType",
    "Call",
    "ClassDecl",
    "DeclStmt",
    "Empty",
    "EnumDecl",
    "Expr",
    "ExprStmt",
    "Function",
    "Literal",
    "Member",
    "Namespace",
    "NoParse",
    "Param",
    "Parser",
    "Specifiers",
    "Stmt",
    "StmtParser",
    "Token",
    "Typedef",
    "Unit",
    "VarDecl",
    "Where",
    "parse",
]

import sys as _sys

_sys.modules[__name__] = _engine
