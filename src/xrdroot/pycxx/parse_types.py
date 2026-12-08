"""Reading the types of declarations: specifiers, declarators and template arguments.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.parse_types import (
    BUILTIN_WORDS as BUILTIN_WORDS,
)
from pycxx.parse_types import (
    KEPT as KEPT,
)
from pycxx.parse_types import (
    KEYWORDS as KEYWORDS,
)
from pycxx.parse_types import (
    QUALIFIERS as QUALIFIERS,
)
from pycxx.parse_types import (
    STD_NAMES as STD_NAMES,
)
from pycxx.parse_types import (
    CType as CType,
)
from pycxx.parse_types import (
    Cursor as Cursor,
)
from pycxx.parse_types import (
    Literal as Literal,
)
from pycxx.parse_types import (
    NoParse as NoParse,
)
from pycxx.parse_types import (
    Specifiers as Specifiers,
)
from pycxx.parse_types import (
    TypeParser as TypeParser,
)
from pycxx.parse_types import (
    _qualified_id as _qualified_id,
)
from pycxx.parse_types import (
    _typedef as _typedef,
)
from pycxx.parse_types import (
    active as active,
)
from pycxx.parse_types import (
    aliased as aliased,
)
from pycxx.parse_types import (
    builtin_name as builtin_name,
)
from pycxx.parse_types import (
    canonical as canonical,
)
from pycxx.parse_types import (
    dataclass as dataclass,
)
from pycxx.parse_types import (
    replace as replace,
)

from pycxx import parse_types as _engine

__all__ = [
    "BUILTIN_WORDS",
    "CType",
    "Cursor",
    "KEPT",
    "KEYWORDS",
    "Literal",
    "NoParse",
    "QUALIFIERS",
    "STD_NAMES",
    "Specifiers",
    "TypeParser",
    "active",
    "aliased",
    "builtin_name",
    "canonical",
    "dataclass",
    "replace",
]

import sys as _sys

_sys.modules[__name__] = _engine
