"""Functions, methods and lambdas as ``def``s; overload sets as one name that dispatches.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx import emit_funcs as _engine
from pycxx.emit_funcs import (
    KINDS as KINDS,
)
from pycxx.emit_funcs import (
    Capture as Capture,
)
from pycxx.emit_funcs import (
    Context as Context,
)
from pycxx.emit_funcs import (
    CType as CType,
)
from pycxx.emit_funcs import (
    Expr as Expr,
)
from pycxx.emit_funcs import (
    Function as Function,
)
from pycxx.emit_funcs import (
    FunctionEmitter as FunctionEmitter,
)
from pycxx.emit_funcs import (
    InitList as InitList,
)
from pycxx.emit_funcs import (
    Lambda as Lambda,
)
from pycxx.emit_funcs import (
    Literal as Literal,
)
from pycxx.emit_funcs import (
    Name as Name,
)
from pycxx.emit_funcs import (
    Out as Out,
)
from pycxx.emit_funcs import (
    P as P,
)
from pycxx.emit_funcs import (
    Param as Param,
)
from pycxx.emit_funcs import (
    Unary as Unary,
)
from pycxx.emit_funcs import (
    VarDecl as VarDecl,
)
from pycxx.emit_funcs import (
    VariableEmitter as VariableEmitter,
)
from pycxx.emit_funcs import (
    _argument as _argument,
)
from pycxx.emit_funcs import (
    _arity as _arity,
)
from pycxx.emit_funcs import (
    _declared as _declared,
)
from pycxx.emit_funcs import (
    _listed as _listed,
)
from pycxx.emit_funcs import (
    _matched as _matched,
)
from pycxx.emit_funcs import (
    _mentions as _mentions,
)
from pycxx.emit_funcs import (
    _object as _object,
)
from pycxx.emit_funcs import (
    _receives_a_list as _receives_a_list,
)
from pycxx.emit_funcs import (
    _sized_by as _sized_by,
)
from pycxx.emit_funcs import (
    _specificity as _specificity,
)
from pycxx.emit_funcs import (
    _spelling as _spelling,
)
from pycxx.emit_funcs import (
    active as active,
)
from pycxx.emit_funcs import (
    addressable as addressable,
)
from pycxx.emit_funcs import (
    by_reference as by_reference,
)
from pycxx.emit_funcs import (
    candidate as candidate,
)
from pycxx.emit_funcs import (
    is_container as is_container,
)
from pycxx.emit_funcs import (
    kind_of as kind_of,
)
from pycxx.emit_funcs import (
    lower as lower,
)

__all__ = [
    "CType",
    "Capture",
    "Context",
    "Expr",
    "Function",
    "FunctionEmitter",
    "InitList",
    "KINDS",
    "Lambda",
    "Literal",
    "Name",
    "Out",
    "P",
    "Param",
    "Unary",
    "VarDecl",
    "VariableEmitter",
    "active",
    "addressable",
    "by_reference",
    "candidate",
    "is_container",
    "kind_of",
    "lower",
]

import sys as _sys

_sys.modules[__name__] = _engine
