"""Calls, and the stores C converts: where a program meets its library and itself.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_calls import (
    EXTREMES as EXTREMES,
)
from pycxx.emit_calls import (
    FREE_ENDS as FREE_ENDS,
)
from pycxx.emit_calls import (
    FREE_ENDS_NAMES as FREE_ENDS_NAMES,
)
from pycxx.emit_calls import (
    ITERATOR_ENDS as ITERATOR_ENDS,
)
from pycxx.emit_calls import (
    SMART as SMART,
)
from pycxx.emit_calls import (
    STD_TYPEDEFS as STD_TYPEDEFS,
)
from pycxx.emit_calls import (
    STRING_METHODS as STRING_METHODS,
)
from pycxx.emit_calls import (
    TEXT_TARGETS as TEXT_TARGETS,
)
from pycxx.emit_calls import (
    WRAPS as WRAPS,
)
from pycxx.emit_calls import (
    Assign as Assign,
)
from pycxx.emit_calls import (
    Binary as Binary,
)
from pycxx.emit_calls import (
    Call as Call,
)
from pycxx.emit_calls import (
    CallEmitter as CallEmitter,
)
from pycxx.emit_calls import (
    CType as CType,
)
from pycxx.emit_calls import (
    Expr as Expr,
)
from pycxx.emit_calls import (
    ExprEmitter as ExprEmitter,
)
from pycxx.emit_calls import (
    Function as Function,
)
from pycxx.emit_calls import (
    Index as Index,
)
from pycxx.emit_calls import (
    InitList as InitList,
)
from pycxx.emit_calls import (
    Literal as Literal,
)
from pycxx.emit_calls import (
    Member as Member,
)
from pycxx.emit_calls import (
    Name as Name,
)
from pycxx.emit_calls import (
    Out as Out,
)
from pycxx.emit_calls import (
    P as P,
)
from pycxx.emit_calls import (
    Symbol as Symbol,
)
from pycxx.emit_calls import (
    Unary as Unary,
)
from pycxx.emit_calls import (
    _copy_store as _copy_store,
)
from pycxx.emit_calls import (
    _is_null as _is_null,
)
from pycxx.emit_calls import (
    _lvalue as _lvalue,
)
from pycxx.emit_calls import (
    _not_by_value as _not_by_value,
)
from pycxx.emit_calls import (
    _plain as _plain,
)
from pycxx.emit_calls import (
    _plain_integer as _plain_integer,
)
from pycxx.emit_calls import (
    _runtime_method as _runtime_method,
)
from pycxx.emit_calls import (
    _takes_a_value as _takes_a_value,
)
from pycxx.emit_calls import (
    _tuple as _tuple,
)
from pycxx.emit_calls import (
    _wrapped as _wrapped,
)
from pycxx.emit_calls import (
    active as active,
)
from pycxx.emit_calls import (
    by_reference as by_reference,
)
from pycxx.emit_calls import (
    conversion as conversion,
)
from pycxx.emit_calls import (
    is_container as is_container,
)
from pycxx.emit_calls import (
    is_limit as is_limit,
)
from pycxx.emit_calls import (
    looks_like_type as looks_like_type,
)
from pycxx.emit_calls import (
    suffixes as suffixes,
)
from pycxx.emit_calls import (
    zero as zero,
)

from pycxx import emit_calls as _engine

__all__ = [
    "Assign",
    "Binary",
    "CType",
    "Call",
    "CallEmitter",
    "EXTREMES",
    "Expr",
    "ExprEmitter",
    "FREE_ENDS",
    "FREE_ENDS_NAMES",
    "Function",
    "ITERATOR_ENDS",
    "Index",
    "InitList",
    "Literal",
    "Member",
    "Name",
    "Out",
    "P",
    "SMART",
    "STD_TYPEDEFS",
    "STRING_METHODS",
    "Symbol",
    "TEXT_TARGETS",
    "Unary",
    "WRAPS",
    "active",
    "by_reference",
    "conversion",
    "is_container",
    "is_limit",
    "looks_like_type",
    "suffixes",
    "zero",
]

import sys as _sys

_sys.modules[__name__] = _engine
