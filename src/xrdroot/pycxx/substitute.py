"""Template arguments put in for template parameters, in a type or a whole declaration.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.substitute import (
    MEMBER_TYPES as MEMBER_TYPES,
)
from pycxx.substitute import (
    Bindings as Bindings,
)
from pycxx.substitute import (
    Call as Call,
)
from pycxx.substitute import (
    Cast as Cast,
)
from pycxx.substitute import (
    CType as CType,
)
from pycxx.substitute import (
    Literal as Literal,
)
from pycxx.substitute import (
    Name as Name,
)
from pycxx.substitute import (
    Node as Node,
)
from pycxx.substitute import (
    TemplateBinding as TemplateBinding,
)
from pycxx.substitute import (
    Where as Where,
)
from pycxx.substitute import (
    _conversion as _conversion,
)
from pycxx.substitute import (
    _converted as _converted,
)
from pycxx.substitute import (
    _dimension as _dimension,
)
from pycxx.substitute import (
    _library_member as _library_member,
)
from pycxx.substitute import (
    _member_type as _member_type,
)
from pycxx.substitute import (
    _name as _name,
)
from pycxx.substitute import (
    _named as _named,
)
from pycxx.substitute import (
    _node as _node,
)
from pycxx.substitute import (
    _typed_name as _typed_name,
)
from pycxx.substitute import (
    active as active,
)
from pycxx.substitute import (
    aliased as aliased,
)
from pycxx.substitute import (
    as_literal as as_literal,
)
from pycxx.substitute import (
    bound as bound,
)
from pycxx.substitute import (
    copied as copied,
)
from pycxx.substitute import (
    substituted as substituted,
)

from pycxx import substitute as _engine

__all__ = [
    "Bindings",
    "CType",
    "Call",
    "Cast",
    "Literal",
    "MEMBER_TYPES",
    "Name",
    "Node",
    "TemplateBinding",
    "Where",
    "active",
    "aliased",
    "as_literal",
    "bound",
    "copied",
    "substituted",
]

import sys as _sys

_sys.modules[__name__] = _engine
