"""C++ operators as Python, with C's semantics written out where Python's differ.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_expr import (
    _VECTOR_NUMBERS as _VECTOR_NUMBERS,
)
from pycxx.emit_expr import (
    COMPARISONS as COMPARISONS,
)
from pycxx.emit_expr import (
    CONTAINERS as CONTAINERS,
)
from pycxx.emit_expr import (
    DIVISIONS as DIVISIONS,
)
from pycxx.emit_expr import (
    DUNDERS as DUNDERS,
)
from pycxx.emit_expr import (
    PLAIN as PLAIN,
)
from pycxx.emit_expr import (
    POINTER_WIDE as POINTER_WIDE,
)
from pycxx.emit_expr import (
    SINGLE as SINGLE,
)
from pycxx.emit_expr import (
    STRINGS as STRINGS,
)
from pycxx.emit_expr import (
    Assign as Assign,
)
from pycxx.emit_expr import (
    Binary as Binary,
)
from pycxx.emit_expr import (
    Call as Call,
)
from pycxx.emit_expr import (
    Cast as Cast,
)
from pycxx.emit_expr import (
    Comma as Comma,
)
from pycxx.emit_expr import (
    CType as CType,
)
from pycxx.emit_expr import (
    Delete as Delete,
)
from pycxx.emit_expr import (
    Expr as Expr,
)
from pycxx.emit_expr import (
    ExprEmitter as ExprEmitter,
)
from pycxx.emit_expr import (
    Index as Index,
)
from pycxx.emit_expr import (
    InitList as InitList,
)
from pycxx.emit_expr import (
    Lambda as Lambda,
)
from pycxx.emit_expr import (
    Literal as Literal,
)
from pycxx.emit_expr import (
    Member as Member,
)
from pycxx.emit_expr import (
    Name as Name,
)
from pycxx.emit_expr import (
    NameEmitter as NameEmitter,
)
from pycxx.emit_expr import (
    New as New,
)
from pycxx.emit_expr import (
    Out as Out,
)
from pycxx.emit_expr import (
    P as P,
)
from pycxx.emit_expr import (
    Refusal as Refusal,
)
from pycxx.emit_expr import (
    Signed as Signed,
)
from pycxx.emit_expr import (
    SizeOf as SizeOf,
)
from pycxx.emit_expr import (
    Ternary as Ternary,
)
from pycxx.emit_expr import (
    This as This,
)
from pycxx.emit_expr import (
    Throw as Throw,
)
from pycxx.emit_expr import (
    TypeId as TypeId,
)
from pycxx.emit_expr import (
    Unary as Unary,
)
from pycxx.emit_expr import (
    _a_cells_address as _a_cells_address,
)
from pycxx.emit_expr import (
    _addressing as _addressing,
)
from pycxx.emit_expr import (
    _an_address as _an_address,
)
from pycxx.emit_expr import (
    _assigned_into as _assigned_into,
)
from pycxx.emit_expr import (
    _c_string as _c_string,
)
from pycxx.emit_expr import (
    _cast_type as _cast_type,
)
from pycxx.emit_expr import (
    _characters as _characters,
)
from pycxx.emit_expr import (
    _constant as _constant,
)
from pycxx.emit_expr import (
    _copy_store as _copy_store,
)
from pycxx.emit_expr import (
    _dynamic as _dynamic,
)
from pycxx.emit_expr import (
    _filled_with_number as _filled_with_number,
)
from pycxx.emit_expr import (
    _holds_value as _holds_value,
)
from pycxx.emit_expr import (
    _is_null as _is_null,
)
from pycxx.emit_expr import (
    _is_unaddressable_update as _is_unaddressable_update,
)
from pycxx.emit_expr import (
    _lvalue as _lvalue,
)
from pycxx.emit_expr import (
    _numeric_vector_element as _numeric_vector_element,
)
from pycxx.emit_expr import (
    _numeric_vector_name as _numeric_vector_name,
)
from pycxx.emit_expr import (
    _numeric_vector_pair as _numeric_vector_pair,
)
from pycxx.emit_expr import (
    _numeric_vector_type as _numeric_vector_type,
)
from pycxx.emit_expr import (
    _object_value as _object_value,
)
from pycxx.emit_expr import (
    _spelled as _spelled,
)
from pycxx.emit_expr import (
    _vector_copy_arguments as _vector_copy_arguments,
)
from pycxx.emit_expr import (
    _vector_lvalue as _vector_lvalue,
)
from pycxx.emit_expr import (
    _written_as as _written_as,
)
from pycxx.emit_expr import (
    active as active,
)
from pycxx.emit_expr import (
    by_reference as by_reference,
)
from pycxx.emit_expr import (
    is_container as is_container,
)
from pycxx.emit_expr import (
    is_elementwise as is_elementwise,
)
from pycxx.emit_expr import (
    layout as layout,
)
from pycxx.emit_expr import (
    polymorphic as polymorphic,
)
from pycxx.emit_expr import (
    python_operator as python_operator,
)
from pycxx.emit_expr import (
    qualified_names as qualified_names,
)
from pycxx.emit_expr import (
    spelled as spelled,
)
from pycxx.emit_expr import (
    zero as zero,
)

from pycxx import emit_expr as _engine

__all__ = [
    "Assign",
    "Binary",
    "COMPARISONS",
    "CONTAINERS",
    "CType",
    "Call",
    "Cast",
    "Comma",
    "DIVISIONS",
    "DUNDERS",
    "Delete",
    "Expr",
    "ExprEmitter",
    "Index",
    "InitList",
    "Lambda",
    "Literal",
    "Member",
    "Name",
    "NameEmitter",
    "New",
    "Out",
    "P",
    "PLAIN",
    "POINTER_WIDE",
    "Refusal",
    "SINGLE",
    "STRINGS",
    "SizeOf",
    "Ternary",
    "This",
    "Throw",
    "TypeId",
    "Unary",
    "active",
    "by_reference",
    "is_container",
    "is_elementwise",
    "layout",
    "polymorphic",
    "python_operator",
    "qualified_names",
    "spelled",
    "zero",
    "Signed",
]

import sys as _sys

_sys.modules[__name__] = _engine
