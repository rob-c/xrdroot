"""Names and literals: what Python a C++ name or constant stands for.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.emit_names import (
    _CONSTANTS as _CONSTANTS,
)
from pycxx.emit_names import (
    _LITERALS as _LITERALS,
)
from pycxx.emit_names import (
    C_NAMES as C_NAMES,
)
from pycxx.emit_names import (
    CONSTANT_OPERATIONS as CONSTANT_OPERATIONS,
)
from pycxx.emit_names import (
    INHERITED as INHERITED,
)
from pycxx.emit_names import (
    SEQUENCE_BASES as SEQUENCE_BASES,
)
from pycxx.emit_names import (
    SEQUENCE_MEMBERS as SEQUENCE_MEMBERS,
)
from pycxx.emit_names import (
    STD as STD,
)
from pycxx.emit_names import (
    STD_NAMESPACES as STD_NAMESPACES,
)
from pycxx.emit_names import (
    Binary as Binary,
)
from pycxx.emit_names import (
    CType as CType,
)
from pycxx.emit_names import (
    Function as Function,
)
from pycxx.emit_names import (
    Inference as Inference,
)
from pycxx.emit_names import (
    Literal as Literal,
)
from pycxx.emit_names import (
    Name as Name,
)
from pycxx.emit_names import (
    NameEmitter as NameEmitter,
)
from pycxx.emit_names import (
    Node as Node,
)
from pycxx.emit_names import (
    Out as Out,
)
from pycxx.emit_names import (
    P as P,
)
from pycxx.emit_names import (
    SizeOf as SizeOf,
)
from pycxx.emit_names import (
    Symbol as Symbol,
)
from pycxx.emit_names import (
    Unary as Unary,
)
from pycxx.emit_names import (
    _character as _character,
)
from pycxx.emit_names import (
    _known_plain as _known_plain,
)
from pycxx.emit_names import (
    active as active,
)
from pycxx.emit_names import (
    is_limit as is_limit,
)
from pycxx.emit_names import (
    is_trait as is_trait,
)
from pycxx.emit_names import (
    limit_text as limit_text,
)
from pycxx.emit_names import (
    member_name as member_name,
)
from pycxx.emit_names import (
    python_operator as python_operator,
)
from pycxx.emit_names import (
    size_of as size_of,
)
from pycxx.emit_names import (
    taken as taken,
)
from pycxx.emit_names import (
    trait as trait,
)
from pycxx.emit_names import (
    type_text as type_text,
)

from pycxx import emit_names as _engine

__all__ = [
    "Binary",
    "CONSTANT_OPERATIONS",
    "CType",
    "C_NAMES",
    "Function",
    "INHERITED",
    "Inference",
    "Literal",
    "Name",
    "NameEmitter",
    "Node",
    "Out",
    "P",
    "SEQUENCE_BASES",
    "SEQUENCE_MEMBERS",
    "STD",
    "STD_NAMESPACES",
    "SizeOf",
    "Symbol",
    "Unary",
    "active",
    "is_limit",
    "is_trait",
    "limit_text",
    "member_name",
    "python_operator",
    "size_of",
    "taken",
    "trait",
    "type_text",
]

import sys as _sys

_sys.modules[__name__] = _engine
