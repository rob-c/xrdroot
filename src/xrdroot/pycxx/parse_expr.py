"""Reading C++ expressions, with C++'s precedence and its ambiguities guessed as a compiler would.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.parse_expr import (
    ALTERNATIVES as ALTERNATIVES,
)
from pycxx.parse_expr import (
    ASSIGNMENTS as ASSIGNMENTS,
)
from pycxx.parse_expr import (
    BUILTIN_WORDS as BUILTIN_WORDS,
)
from pycxx.parse_expr import (
    KEYWORDS as KEYWORDS,
)
from pycxx.parse_expr import (
    LEVELS as LEVELS,
)
from pycxx.parse_expr import (
    NAMED_CASTS as NAMED_CASTS,
)
from pycxx.parse_expr import (
    PREFIX as PREFIX,
)
from pycxx.parse_expr import (
    STD_NAMES as STD_NAMES,
)
from pycxx.parse_expr import (
    Assign as Assign,
)
from pycxx.parse_expr import (
    Binary as Binary,
)
from pycxx.parse_expr import (
    Block as Block,
)
from pycxx.parse_expr import (
    Call as Call,
)
from pycxx.parse_expr import (
    Capture as Capture,
)
from pycxx.parse_expr import (
    Cast as Cast,
)
from pycxx.parse_expr import (
    Comma as Comma,
)
from pycxx.parse_expr import (
    CType as CType,
)
from pycxx.parse_expr import (
    Delete as Delete,
)
from pycxx.parse_expr import (
    Expr as Expr,
)
from pycxx.parse_expr import (
    ExprParser as ExprParser,
)
from pycxx.parse_expr import (
    Index as Index,
)
from pycxx.parse_expr import (
    InitList as InitList,
)
from pycxx.parse_expr import (
    Lambda as Lambda,
)
from pycxx.parse_expr import (
    Literal as Literal,
)
from pycxx.parse_expr import (
    Member as Member,
)
from pycxx.parse_expr import (
    Name as Name,
)
from pycxx.parse_expr import (
    New as New,
)
from pycxx.parse_expr import (
    NoParse as NoParse,
)
from pycxx.parse_expr import (
    Param as Param,
)
from pycxx.parse_expr import (
    SizeOf as SizeOf,
)
from pycxx.parse_expr import (
    Ternary as Ternary,
)
from pycxx.parse_expr import (
    This as This,
)
from pycxx.parse_expr import (
    Throw as Throw,
)
from pycxx.parse_expr import (
    Token as Token,
)
from pycxx.parse_expr import (
    TypeId as TypeId,
)
from pycxx.parse_expr import (
    TypeParser as TypeParser,
)
from pycxx.parse_expr import (
    Unary as Unary,
)
from pycxx.parse_expr import (
    _casts as _casts,
)
from pycxx.parse_expr import (
    _operand_after_unknown as _operand_after_unknown,
)
from pycxx.parse_expr import (
    _pointerish as _pointerish,
)
from pycxx.parse_expr import (
    active as active,
)
from pycxx.parse_expr import (
    builtin_name as builtin_name,
)
from pycxx.parse_expr import (
    canonical as canonical,
)
from pycxx.parse_expr import (
    is_template as is_template,
)
from pycxx.parse_expr import (
    number as number,
)
from pycxx.parse_expr import (
    unescape as unescape,
)
from pycxx.parse_expr import (
    user_literal as user_literal,
)

from pycxx import parse_expr as _engine

__all__ = [
    "ALTERNATIVES",
    "ASSIGNMENTS",
    "Assign",
    "BUILTIN_WORDS",
    "Binary",
    "Block",
    "CType",
    "Call",
    "Capture",
    "Cast",
    "Comma",
    "Delete",
    "Expr",
    "ExprParser",
    "Index",
    "InitList",
    "KEYWORDS",
    "LEVELS",
    "Lambda",
    "Literal",
    "Member",
    "NAMED_CASTS",
    "Name",
    "New",
    "NoParse",
    "PREFIX",
    "Param",
    "STD_NAMES",
    "SizeOf",
    "Ternary",
    "This",
    "Throw",
    "Token",
    "TypeId",
    "TypeParser",
    "Unary",
    "active",
    "builtin_name",
    "canonical",
    "is_template",
    "number",
    "unescape",
    "user_literal",
]

import sys as _sys

_sys.modules[__name__] = _engine
