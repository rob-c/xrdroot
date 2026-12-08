"""``sizeof``: the bytes a type takes on LP64 macOS on ARM64, as clang and libc++ lay it out.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.sizes import (
    _LAID_OUT as _LAID_OUT,
)
from pycxx.sizes import (
    AGGREGATES as AGGREGATES,
)
from pycxx.sizes import (
    CONSTANTS as CONSTANTS,
)
from pycxx.sizes import (
    OPERATIONS as OPERATIONS,
)
from pycxx.sizes import (
    POINTER as POINTER,
)
from pycxx.sizes import (
    REPEATS as REPEATS,
)
from pycxx.sizes import (
    SIZES as SIZES,
)
from pycxx.sizes import (
    STANDARD as STANDARD,
)
from pycxx.sizes import (
    TAGGED as TAGGED,
)
from pycxx.sizes import (
    Binary as Binary,
)
from pycxx.sizes import (
    CType as CType,
)
from pycxx.sizes import (
    EnumDecl as EnumDecl,
)
from pycxx.sizes import (
    Layout as Layout,
)
from pycxx.sizes import (
    Literal as Literal,
)
from pycxx.sizes import (
    Name as Name,
)
from pycxx.sizes import (
    Placement as Placement,
)
from pycxx.sizes import (
    Unary as Unary,
)
from pycxx.sizes import (
    VarDecl as VarDecl,
)
from pycxx.sizes import (
    _aligned as _aligned,
)
from pycxx.sizes import (
    _alignment as _alignment,
)
from pycxx.sizes import (
    _base as _base,
)
from pycxx.sizes import (
    _base_members as _base_members,
)
from pycxx.sizes import (
    _class as _class,
)
from pycxx.sizes import (
    _composed as _composed,
)
from pycxx.sizes import (
    _declared as _declared,
)
from pycxx.sizes import (
    _element as _element,
)
from pycxx.sizes import (
    _enum as _enum,
)
from pycxx.sizes import (
    _extent as _extent,
)
from pycxx.sizes import (
    _laid as _laid,
)
from pycxx.sizes import (
    _library as _library,
)
from pycxx.sizes import (
    _literal_constant as _literal_constant,
)
from pycxx.sizes import (
    _measured as _measured,
)
from pycxx.sizes import (
    _member_type as _member_type,
)
from pycxx.sizes import (
    _named_constant as _named_constant,
)
from pycxx.sizes import (
    _negated as _negated,
)
from pycxx.sizes import (
    _operated as _operated,
)
from pycxx.sizes import (
    _placement as _placement,
)
from pycxx.sizes import (
    _plain as _plain,
)
from pycxx.sizes import (
    _plain_bases as _plain_bases,
)
from pycxx.sizes import (
    _plain_member as _plain_member,
)
from pycxx.sizes import (
    _polymorphic as _polymorphic,
)
from pycxx.sizes import (
    _polymorphic_base as _polymorphic_base,
)
from pycxx.sizes import (
    _sized_template as _sized_template,
)
from pycxx.sizes import (
    _standard as _standard,
)
from pycxx.sizes import (
    _start as _start,
)
from pycxx.sizes import (
    _struct as _struct,
)
from pycxx.sizes import (
    _tagged as _tagged,
)
from pycxx.sizes import (
    _union as _union,
)
from pycxx.sizes import (
    active as active,
)
from pycxx.sizes import (
    constant as constant,
)
from pycxx.sizes import (
    layout as layout,
)
from pycxx.sizes import (
    member_offsets as member_offsets,
)
from pycxx.sizes import (
    size_of as size_of,
)

from pycxx import sizes as _engine

__all__ = [
    "AGGREGATES",
    "Binary",
    "CONSTANTS",
    "CType",
    "EnumDecl",
    "Layout",
    "Literal",
    "Name",
    "OPERATIONS",
    "POINTER",
    "Placement",
    "REPEATS",
    "SIZES",
    "STANDARD",
    "TAGGED",
    "Unary",
    "VarDecl",
    "active",
    "constant",
    "layout",
    "member_offsets",
    "size_of",
]

import sys as _sys

_sys.modules[__name__] = _engine
