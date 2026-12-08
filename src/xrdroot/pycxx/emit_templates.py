"""Calls of function templates, each made a call of the instance for its template arguments.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_templates import (
    Call as Call,
)
from pycxx.emit_templates import (
    ClassEmitter as ClassEmitter,
)
from pycxx.emit_templates import (
    CType as CType,
)
from pycxx.emit_templates import (
    Function as Function,
)
from pycxx.emit_templates import (
    Member as Member,
)
from pycxx.emit_templates import (
    Name as Name,
)
from pycxx.emit_templates import (
    Scope as Scope,
)
from pycxx.emit_templates import (
    Symbol as Symbol,
)
from pycxx.emit_templates import (
    TemplateEmitter as TemplateEmitter,
)
from pycxx.emit_templates import (
    Writer as Writer,
)
from pycxx.emit_templates import (
    _binds as _binds,
)
from pycxx.emit_templates import (
    _fits as _fits,
)
from pycxx.emit_templates import (
    _fitting as _fitting,
)
from pycxx.emit_templates import (
    _is_template as _is_template,
)
from pycxx.emit_templates import (
    _more_specialised as _more_specialised,
)
from pycxx.emit_templates import (
    _passes as _passes,
)
from pycxx.emit_templates import (
    _sole_template as _sole_template,
)
from pycxx.emit_templates import (
    _specificity as _specificity,
)
from pycxx.emit_templates import (
    _takes as _takes,
)
from pycxx.emit_templates import (
    _taking_exactly as _taking_exactly,
)
from pycxx.emit_templates import (
    deduce_call as deduce_call,
)
from pycxx.emit_templates import (
    kind_of as kind_of,
)
from pycxx.emit_templates import (
    python_name as python_name,
)
from pycxx.emit_templates import (
    substituted as substituted,
)

from pycxx import emit_templates as _engine

__all__ = [
    "CType",
    "Call",
    "ClassEmitter",
    "Function",
    "Member",
    "Name",
    "Scope",
    "Symbol",
    "TemplateEmitter",
    "Writer",
    "deduce_call",
    "kind_of",
    "python_name",
    "substituted",
]

import sys as _sys

_sys.modules[__name__] = _engine
