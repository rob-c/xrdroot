"""Declared variables as Python assignments, with the value C++ would have started them at.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_vars import (
    GUARDS as GUARDS,
)
from pycxx.emit_vars import (
    SMART as SMART,
)
from pycxx.emit_vars import (
    Call as Call,
)
from pycxx.emit_vars import (
    Candidate as Candidate,
)
from pycxx.emit_vars import (
    Context as Context,
)
from pycxx.emit_vars import (
    CType as CType,
)
from pycxx.emit_vars import (
    Expr as Expr,
)
from pycxx.emit_vars import (
    Index as Index,
)
from pycxx.emit_vars import (
    InitList as InitList,
)
from pycxx.emit_vars import (
    Lambda as Lambda,
)
from pycxx.emit_vars import (
    Literal as Literal,
)
from pycxx.emit_vars import (
    Member as Member,
)
from pycxx.emit_vars import (
    Name as Name,
)
from pycxx.emit_vars import (
    New as New,
)
from pycxx.emit_vars import (
    Return as Return,
)
from pycxx.emit_vars import (
    StmtEmitter as StmtEmitter,
)
from pycxx.emit_vars import (
    Symbol as Symbol,
)
from pycxx.emit_vars import (
    This as This,
)
from pycxx.emit_vars import (
    Unary as Unary,
)
from pycxx.emit_vars import (
    VarDecl as VarDecl,
)
from pycxx.emit_vars import (
    VariableEmitter as VariableEmitter,
)
from pycxx.emit_vars import (
    _by_value as _by_value,
)
from pycxx.emit_vars import (
    _characters as _characters,
)
from pycxx.emit_vars import (
    _codes as _codes,
)
from pycxx.emit_vars import (
    _constant_static as _constant_static,
)
from pycxx.emit_vars import (
    _holds_an_address as _holds_an_address,
)
from pycxx.emit_vars import (
    _initialiser as _initialiser,
)
from pycxx.emit_vars import (
    _is_iterator as _is_iterator,
)
from pycxx.emit_vars import (
    _is_null as _is_null,
)
from pycxx.emit_vars import (
    _mentions as _mentions,
)
from pycxx.emit_vars import (
    _printable as _printable,
)
from pycxx.emit_vars import (
    _spells_text as _spells_text,
)
from pycxx.emit_vars import (
    _streambuf as _streambuf,
)
from pycxx.emit_vars import (
    _value_like as _value_like,
)
from pycxx.emit_vars import (
    active as active,
)
from pycxx.emit_vars import (
    addressable as addressable,
)
from pycxx.emit_vars import (
    cell_type as cell_type,
)
from pycxx.emit_vars import (
    dataclass as dataclass,
)
from pycxx.emit_vars import (
    field as field,
)
from pycxx.emit_vars import (
    is_container as is_container,
)
from pycxx.emit_vars import (
    sized as sized,
)
from pycxx.emit_vars import (
    walk as walk,
)
from pycxx.emit_vars import (
    zero as zero,
)

from pycxx import emit_vars as _engine

__all__ = [
    "CType",
    "Call",
    "Candidate",
    "Context",
    "Expr",
    "GUARDS",
    "Index",
    "InitList",
    "Lambda",
    "Literal",
    "Member",
    "Name",
    "New",
    "Return",
    "SMART",
    "StmtEmitter",
    "Symbol",
    "This",
    "Unary",
    "VarDecl",
    "VariableEmitter",
    "active",
    "addressable",
    "cell_type",
    "dataclass",
    "field",
    "is_container",
    "sized",
    "walk",
    "zero",
]

import sys as _sys

_sys.modules[__name__] = _engine
