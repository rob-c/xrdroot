"""C++ classes and enums as Python classes and constants.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_classes import (
    DUNDERS as DUNDERS,
)
from pycxx.emit_classes import (
    SHARING as SHARING,
)
from pycxx.emit_classes import (
    UNSIGNED_64 as UNSIGNED_64,
)
from pycxx.emit_classes import (
    ClassDecl as ClassDecl,
)
from pycxx.emit_classes import (
    ClassEmitter as ClassEmitter,
)
from pycxx.emit_classes import (
    ClassInfo as ClassInfo,
)
from pycxx.emit_classes import (
    CType as CType,
)
from pycxx.emit_classes import (
    EnumDecl as EnumDecl,
)
from pycxx.emit_classes import (
    Expr as Expr,
)
from pycxx.emit_classes import (
    Function as Function,
)
from pycxx.emit_classes import (
    FunctionEmitter as FunctionEmitter,
)
from pycxx.emit_classes import (
    Layout as Layout,
)
from pycxx.emit_classes import (
    Literal as Literal,
)
from pycxx.emit_classes import (
    Method as Method,
)
from pycxx.emit_classes import (
    Name as Name,
)
from pycxx.emit_classes import (
    Refusal as Refusal,
)
from pycxx.emit_classes import (
    Scope as Scope,
)
from pycxx.emit_classes import (
    Symbol as Symbol,
)
from pycxx.emit_classes import (
    Unary as Unary,
)
from pycxx.emit_classes import (
    VarDecl as VarDecl,
)
from pycxx.emit_classes import (
    _constant as _constant,
)
from pycxx.emit_classes import (
    _counted_up as _counted_up,
)
from pycxx.emit_classes import (
    _data_symbols as _data_symbols,
)
from pycxx.emit_classes import (
    _declared_type as _declared_type,
)
from pycxx.emit_classes import (
    _dimension as _dimension,
)
from pycxx.emit_classes import (
    _dimensions as _dimensions,
)
from pycxx.emit_classes import (
    _enumerators as _enumerators,
)
from pycxx.emit_classes import (
    _exposed as _exposed,
)
from pycxx.emit_classes import (
    _function_return as _function_return,
)
from pycxx.emit_classes import (
    _layout as _layout,
)
from pycxx.emit_classes import (
    _method_symbols as _method_symbols,
)
from pycxx.emit_classes import (
    _methods_layout as _methods_layout,
)
from pycxx.emit_classes import (
    _shared_members as _shared_members,
)
from pycxx.emit_classes import (
    _spelled as _spelled,
)
from pycxx.emit_classes import (
    _template_argument as _template_argument,
)
from pycxx.emit_classes import (
    conversion as conversion,
)
from pycxx.emit_classes import (
    member_name as member_name,
)
from pycxx.emit_classes import (
    member_offsets as member_offsets,
)
from pycxx.emit_classes import (
    python_name as python_name,
)

from pycxx import emit_classes as _engine

__all__ = [
    "CType",
    "ClassDecl",
    "ClassEmitter",
    "ClassInfo",
    "DUNDERS",
    "EnumDecl",
    "Expr",
    "Function",
    "FunctionEmitter",
    "Layout",
    "Literal",
    "Method",
    "Name",
    "Refusal",
    "Scope",
    "Symbol",
    "UNSIGNED_64",
    "Unary",
    "VarDecl",
    "conversion",
    "member_name",
    "member_offsets",
    "python_name",
    "SHARING",
]

import sys as _sys

_sys.modules[__name__] = _engine
