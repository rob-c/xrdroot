"""Templates instantiated: a class or function template made concrete for one set of arguments.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.instantiate import (
    TYPED as TYPED,
)
from pycxx.instantiate import (
    Bindings as Bindings,
)
from pycxx.instantiate import (
    Call as Call,
)
from pycxx.instantiate import (
    ClassDecl as ClassDecl,
)
from pycxx.instantiate import (
    ClassTemplate as ClassTemplate,
)
from pycxx.instantiate import (
    CType as CType,
)
from pycxx.instantiate import (
    Expr as Expr,
)
from pycxx.instantiate import (
    Function as Function,
)
from pycxx.instantiate import (
    Known as Known,
)
from pycxx.instantiate import (
    Literal as Literal,
)
from pycxx.instantiate import (
    Name as Name,
)
from pycxx.instantiate import (
    Node as Node,
)
from pycxx.instantiate import (
    Refusal as Refusal,
)
from pycxx.instantiate import (
    TemplateBinding as TemplateBinding,
)
from pycxx.instantiate import (
    Templates as Templates,
)
from pycxx.instantiate import (
    Typedef as Typedef,
)
from pycxx.instantiate import (
    VarDecl as VarDecl,
)
from pycxx.instantiate import (
    Where as Where,
)
from pycxx.instantiate import (
    _argument_type as _argument_type,
)
from pycxx.instantiate import (
    _concrete as _concrete,
)
from pycxx.instantiate import (
    _defaulted as _defaulted,
)
from pycxx.instantiate import (
    _fixture as _fixture,
)
from pycxx.instantiate import (
    _match_args as _match_args,
)
from pycxx.instantiate import (
    _match_dims as _match_dims,
)
from pycxx.instantiate import (
    _match_parameter as _match_parameter,
)
from pycxx.instantiate import (
    _match_type as _match_type,
)
from pycxx.instantiate import (
    _mentions as _mentions,
)
from pycxx.instantiate import (
    _named_there as _named_there,
)
from pycxx.instantiate import (
    _named_value as _named_value,
)
from pycxx.instantiate import (
    _names_it as _names_it,
)
from pycxx.instantiate import (
    _number as _number,
)
from pycxx.instantiate import (
    _numbered as _numbered,
)
from pycxx.instantiate import (
    _own_types as _own_types,
)
from pycxx.instantiate import (
    _parameter_pattern as _parameter_pattern,
)
from pycxx.instantiate import (
    _partial as _partial,
)
from pycxx.instantiate import (
    _pattern_text as _pattern_text,
)
from pycxx.instantiate import (
    _renamed as _renamed,
)
from pycxx.instantiate import (
    _renamed_function as _renamed_function,
)
from pycxx.instantiate import (
    _same_value as _same_value,
)
from pycxx.instantiate import (
    _settle as _settle,
)
from pycxx.instantiate import (
    _spare_name as _spare_name,
)
from pycxx.instantiate import (
    _specificity as _specificity,
)
from pycxx.instantiate import (
    _test_name as _test_name,
)
from pycxx.instantiate import (
    _vacuous_parameters as _vacuous_parameters,
)
from pycxx.instantiate import (
    _vacuous_tail as _vacuous_tail,
)
from pycxx.instantiate import (
    _walk as _walk,
)
from pycxx.instantiate import (
    argument_text as argument_text,
)
from pycxx.instantiate import (
    as_literal as as_literal,
)
from pycxx.instantiate import (
    bound as bound,
)
from pycxx.instantiate import (
    constant as constant,
)
from pycxx.instantiate import (
    copied as copied,
)
from pycxx.instantiate import (
    dataclass as dataclass,
)
from pycxx.instantiate import (
    deduce as deduce,
)
from pycxx.instantiate import (
    deduce_call as deduce_call,
)
from pycxx.instantiate import (
    field as field,
)
from pycxx.instantiate import (
    mangled as mangled,
)
from pycxx.instantiate import (
    match as match,
)
from pycxx.instantiate import (
    substituted as substituted,
)
from pycxx.instantiate import (
    type_spelling as type_spelling,
)
from pycxx.instantiate import (
    valued as valued,
)

from pycxx import instantiate as _engine

__all__ = [
    "Bindings",
    "CType",
    "Call",
    "ClassDecl",
    "ClassTemplate",
    "Expr",
    "Function",
    "Known",
    "Literal",
    "Name",
    "Node",
    "Refusal",
    "TYPED",
    "TemplateBinding",
    "Templates",
    "Typedef",
    "VarDecl",
    "Where",
    "argument_text",
    "as_literal",
    "bound",
    "constant",
    "copied",
    "dataclass",
    "deduce",
    "deduce_call",
    "field",
    "mangled",
    "match",
    "substituted",
    "type_spelling",
    "valued",
]

import sys as _sys

_sys.modules[__name__] = _engine
