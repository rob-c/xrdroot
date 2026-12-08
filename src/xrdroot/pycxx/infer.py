"""What C++ type an expression has, as far as the macro says: the type-inference pass.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.infer import (
    BOOL as BOOL,
)
from pycxx.infer import (
    CHAR_NAMES as CHAR_NAMES,
)
from pycxx.infer import (
    DOUBLE as DOUBLE,
)
from pycxx.infer import (
    FLOATING as FLOATING,
)
from pycxx.infer import (
    INT as INT,
)
from pycxx.infer import (
    INTEGRAL as INTEGRAL,
)
from pycxx.infer import (
    LOGICAL as LOGICAL,
)
from pycxx.infer import (
    RANKS as RANKS,
)
from pycxx.infer import (
    RETURNS as RETURNS,
)
from pycxx.infer import (
    SMART_MAKERS as SMART_MAKERS,
)
from pycxx.infer import (
    Assign as Assign,
)
from pycxx.infer import (
    Binary as Binary,
)
from pycxx.infer import (
    Call as Call,
)
from pycxx.infer import (
    Cast as Cast,
)
from pycxx.infer import (
    Comma as Comma,
)
from pycxx.infer import (
    CType as CType,
)
from pycxx.infer import (
    EmitterBase as EmitterBase,
)
from pycxx.infer import (
    Expr as Expr,
)
from pycxx.infer import (
    FreeOperator as FreeOperator,
)
from pycxx.infer import (
    Index as Index,
)
from pycxx.infer import (
    Inference as Inference,
)
from pycxx.infer import (
    InitList as InitList,
)
from pycxx.infer import (
    Literal as Literal,
)
from pycxx.infer import (
    Member as Member,
)
from pycxx.infer import (
    Name as Name,
)
from pycxx.infer import (
    New as New,
)
from pycxx.infer import (
    SizeOf as SizeOf,
)
from pycxx.infer import (
    Symbol as Symbol,
)
from pycxx.infer import (
    Ternary as Ternary,
)
from pycxx.infer import (
    This as This,
)
from pycxx.infer import (
    TypeId as TypeId,
)
from pycxx.infer import (
    Unary as Unary,
)
from pycxx.infer import (
    _made_field as _made_field,
)
from pycxx.infer import (
    _named_type as _named_type,
)
from pycxx.infer import (
    _operated as _operated,
)
from pycxx.infer import (
    _vector_result as _vector_result,
)
from pycxx.infer import (
    active as active,
)
from pycxx.infer import (
    arithmetic_result as arithmetic_result,
)
from pycxx.infer import (
    canonical as canonical,
)
from pycxx.infer import (
    choose as choose,
)
from pycxx.infer import (
    is_elementwise as is_elementwise,
)
from pycxx.infer import (
    is_limit as is_limit,
)
from pycxx.infer import (
    is_trait as is_trait,
)
from pycxx.infer import (
    limit_type as limit_type,
)
from pycxx.infer import (
    replace as replace,
)

from pycxx import infer as _engine

__all__ = [
    "Assign",
    "BOOL",
    "Binary",
    "CHAR_NAMES",
    "CType",
    "Call",
    "Cast",
    "Comma",
    "DOUBLE",
    "EmitterBase",
    "Expr",
    "FLOATING",
    "FreeOperator",
    "INT",
    "INTEGRAL",
    "Index",
    "Inference",
    "InitList",
    "LOGICAL",
    "Literal",
    "Member",
    "Name",
    "New",
    "RANKS",
    "RETURNS",
    "SMART_MAKERS",
    "SizeOf",
    "Symbol",
    "Ternary",
    "This",
    "TypeId",
    "Unary",
    "active",
    "arithmetic_result",
    "canonical",
    "choose",
    "is_elementwise",
    "is_limit",
    "is_trait",
    "limit_type",
    "replace",
]

import sys as _sys

_sys.modules[__name__] = _engine
