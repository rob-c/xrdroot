"""C++ statements as Python statements, one C++ line's worth at a time.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_stmt import (
    _INHERITED_READ as _INHERITED_READ,
)
from pycxx.emit_stmt import (
    _STRING_STATEMENTS as _STRING_STATEMENTS,
)
from pycxx.emit_stmt import (
    CHAR_OPERATORS as CHAR_OPERATORS,
)
from pycxx.emit_stmt import (
    NARROW as NARROW,
)
from pycxx.emit_stmt import (
    STOPS as STOPS,
)
from pycxx.emit_stmt import (
    Assign as Assign,
)
from pycxx.emit_stmt import (
    Binary as Binary,
)
from pycxx.emit_stmt import (
    Block as Block,
)
from pycxx.emit_stmt import (
    Break as Break,
)
from pycxx.emit_stmt import (
    Call as Call,
)
from pycxx.emit_stmt import (
    CallEmitter as CallEmitter,
)
from pycxx.emit_stmt import (
    Case as Case,
)
from pycxx.emit_stmt import (
    ClassDecl as ClassDecl,
)
from pycxx.emit_stmt import (
    Comma as Comma,
)
from pycxx.emit_stmt import (
    Continue as Continue,
)
from pycxx.emit_stmt import (
    CType as CType,
)
from pycxx.emit_stmt import (
    DeclStmt as DeclStmt,
)
from pycxx.emit_stmt import (
    Delete as Delete,
)
from pycxx.emit_stmt import (
    DoWhile as DoWhile,
)
from pycxx.emit_stmt import (
    Empty as Empty,
)
from pycxx.emit_stmt import (
    EnumDecl as EnumDecl,
)
from pycxx.emit_stmt import (
    Expr as Expr,
)
from pycxx.emit_stmt import (
    ExprStmt as ExprStmt,
)
from pycxx.emit_stmt import (
    For as For,
)
from pycxx.emit_stmt import (
    Goto as Goto,
)
from pycxx.emit_stmt import (
    If as If,
)
from pycxx.emit_stmt import (
    Index as Index,
)
from pycxx.emit_stmt import (
    InitList as InitList,
)
from pycxx.emit_stmt import (
    Label as Label,
)
from pycxx.emit_stmt import (
    Literal as Literal,
)
from pycxx.emit_stmt import (
    Loop as Loop,
)
from pycxx.emit_stmt import (
    Member as Member,
)
from pycxx.emit_stmt import (
    Name as Name,
)
from pycxx.emit_stmt import (
    P as P,
)
from pycxx.emit_stmt import (
    RangeFor as RangeFor,
)
from pycxx.emit_stmt import (
    Refusal as Refusal,
)
from pycxx.emit_stmt import (
    Return as Return,
)
from pycxx.emit_stmt import (
    Stmt as Stmt,
)
from pycxx.emit_stmt import (
    StmtEmitter as StmtEmitter,
)
from pycxx.emit_stmt import (
    Switch as Switch,
)
from pycxx.emit_stmt import (
    Throw as Throw,
)
from pycxx.emit_stmt import (
    Try as Try,
)
from pycxx.emit_stmt import (
    Typedef as Typedef,
)
from pycxx.emit_stmt import (
    Unary as Unary,
)
from pycxx.emit_stmt import (
    VarDecl as VarDecl,
)
from pycxx.emit_stmt import (
    Where as Where,
)
from pycxx.emit_stmt import (
    While as While,
)
from pycxx.emit_stmt import (
    _appended as _appended,
)
from pycxx.emit_stmt import (
    _assigned as _assigned,
)
from pycxx.emit_stmt import (
    _changing_statement as _changing_statement,
)
from pycxx.emit_stmt import (
    _cleared as _cleared,
)
from pycxx.emit_stmt import (
    _counter as _counter,
)
from pycxx.emit_stmt import (
    _erased as _erased,
)
from pycxx.emit_stmt import (
    _inserted as _inserted,
)
from pycxx.emit_stmt import (
    _is_default as _is_default,
)
from pycxx.emit_stmt import (
    _items as _items,
)
from pycxx.emit_stmt import (
    _moved_pointer as _moved_pointer,
)
from pycxx.emit_stmt import (
    _popped as _popped,
)
from pycxx.emit_stmt import (
    _replaced as _replaced,
)
from pycxx.emit_stmt import (
    _resized as _resized,
)
from pycxx.emit_stmt import (
    _string_statement as _string_statement,
)
from pycxx.emit_stmt import (
    _texts as _texts,
)
from pycxx.emit_stmt import (
    _twice as _twice,
)
from pycxx.emit_stmt import (
    active as active,
)
from pycxx.emit_stmt import (
    assigned_names as assigned_names,
)
from pycxx.emit_stmt import (
    bound_of as bound_of,
)
from pycxx.emit_stmt import (
    cases as cases,
)
from pycxx.emit_stmt import (
    dataclass as dataclass,
)
from pycxx.emit_stmt import (
    ends_in_jump as ends_in_jump,
)
from pycxx.emit_stmt import (
    field as field,
)
from pycxx.emit_stmt import (
    is_literal_step as is_literal_step,
)
from pycxx.emit_stmt import (
    jumps as jumps,
)
from pycxx.emit_stmt import (
    stable as stable,
)
from pycxx.emit_stmt import (
    without_break as without_break,
)

from pycxx import emit_stmt as _engine

__all__ = [
    "Assign",
    "Binary",
    "Block",
    "Break",
    "CHAR_OPERATORS",
    "CType",
    "Call",
    "CallEmitter",
    "Case",
    "ClassDecl",
    "Comma",
    "Continue",
    "DeclStmt",
    "Delete",
    "DoWhile",
    "Empty",
    "EnumDecl",
    "Expr",
    "ExprStmt",
    "For",
    "Goto",
    "If",
    "Index",
    "InitList",
    "Label",
    "Literal",
    "Loop",
    "Member",
    "NARROW",
    "Name",
    "P",
    "RangeFor",
    "Refusal",
    "Return",
    "STOPS",
    "Stmt",
    "StmtEmitter",
    "Switch",
    "Throw",
    "Try",
    "Typedef",
    "Unary",
    "VarDecl",
    "Where",
    "While",
    "active",
    "assigned_names",
    "bound_of",
    "cases",
    "dataclass",
    "ends_in_jump",
    "field",
    "is_literal_step",
    "jumps",
    "stable",
    "without_break",
]

import sys as _sys

_sys.modules[__name__] = _engine
