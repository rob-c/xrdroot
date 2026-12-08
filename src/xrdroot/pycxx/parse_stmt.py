"""Reading C++ statements: blocks, declarations, the loops and branches, and the jumps.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.parse_stmt import (
    DECLARATOR_ENDS as DECLARATOR_ENDS,
)
from pycxx.parse_stmt import (
    KEYWORDS as KEYWORDS,
)
from pycxx.parse_stmt import (
    Block as Block,
)
from pycxx.parse_stmt import (
    Break as Break,
)
from pycxx.parse_stmt import (
    Case as Case,
)
from pycxx.parse_stmt import (
    ClassDecl as ClassDecl,
)
from pycxx.parse_stmt import (
    Continue as Continue,
)
from pycxx.parse_stmt import (
    CType as CType,
)
from pycxx.parse_stmt import (
    DeclStmt as DeclStmt,
)
from pycxx.parse_stmt import (
    DoWhile as DoWhile,
)
from pycxx.parse_stmt import (
    Empty as Empty,
)
from pycxx.parse_stmt import (
    EnumDecl as EnumDecl,
)
from pycxx.parse_stmt import (
    Expr as Expr,
)
from pycxx.parse_stmt import (
    ExprParser as ExprParser,
)
from pycxx.parse_stmt import (
    ExprStmt as ExprStmt,
)
from pycxx.parse_stmt import (
    For as For,
)
from pycxx.parse_stmt import (
    Goto as Goto,
)
from pycxx.parse_stmt import (
    Handler as Handler,
)
from pycxx.parse_stmt import (
    If as If,
)
from pycxx.parse_stmt import (
    Label as Label,
)
from pycxx.parse_stmt import (
    Literal as Literal,
)
from pycxx.parse_stmt import (
    NoParse as NoParse,
)
from pycxx.parse_stmt import (
    Param as Param,
)
from pycxx.parse_stmt import (
    RangeFor as RangeFor,
)
from pycxx.parse_stmt import (
    Return as Return,
)
from pycxx.parse_stmt import (
    Specifiers as Specifiers,
)
from pycxx.parse_stmt import (
    Stmt as Stmt,
)
from pycxx.parse_stmt import (
    StmtParser as StmtParser,
)
from pycxx.parse_stmt import (
    Switch as Switch,
)
from pycxx.parse_stmt import (
    Try as Try,
)
from pycxx.parse_stmt import (
    Typedef as Typedef,
)
from pycxx.parse_stmt import (
    VarDecl as VarDecl,
)
from pycxx.parse_stmt import (
    Where as Where,
)
from pycxx.parse_stmt import (
    While as While,
)
from pycxx.parse_stmt import (
    _decayed as _decayed,
)

from pycxx import parse_stmt as _engine

__all__ = [
    "Block",
    "Break",
    "CType",
    "Case",
    "ClassDecl",
    "Continue",
    "DECLARATOR_ENDS",
    "DeclStmt",
    "DoWhile",
    "Empty",
    "EnumDecl",
    "Expr",
    "ExprParser",
    "ExprStmt",
    "For",
    "Goto",
    "Handler",
    "If",
    "KEYWORDS",
    "Label",
    "Literal",
    "NoParse",
    "Param",
    "RangeFor",
    "Return",
    "Specifiers",
    "Stmt",
    "StmtParser",
    "Switch",
    "Try",
    "Typedef",
    "VarDecl",
    "Where",
    "While",
]

import sys as _sys

_sys.modules[__name__] = _engine
