"""Walking a macro's tokens: looking ahead, backing up, and refusing at the right line.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.cursor import (
    BUILTIN_WORDS as BUILTIN_WORDS,
)
from pycxx.cursor import (
    C_TYPES as C_TYPES,
)
from pycxx.cursor import (
    KEYWORDS as KEYWORDS,
)
from pycxx.cursor import (
    KNOWN_TEMPLATES as KNOWN_TEMPLATES,
)
from pycxx.cursor import (
    STD_NAMES as STD_NAMES,
)
from pycxx.cursor import (
    STD_TYPES as STD_TYPES,
)
from pycxx.cursor import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pycxx.cursor import (
    Cursor as Cursor,
)
from pycxx.cursor import (
    NoParse as NoParse,
)
from pycxx.cursor import (
    Refusal as Refusal,
)
from pycxx.cursor import (
    T as T,
)
from pycxx.cursor import (
    Token as Token,
)
from pycxx.cursor import (
    Where as Where,
)
from pycxx.cursor import (
    _qualified_type as _qualified_type,
)
from pycxx.cursor import (
    active as active,
)
from pycxx.cursor import (
    is_template as is_template,
)
from pycxx.cursor import (
    looks_like_type as looks_like_type,
)

from pycxx import cursor as _engine

__all__ = [
    "BUILTIN_WORDS",
    "C_TYPES",
    "Cursor",
    "KEYWORDS",
    "KNOWN_TEMPLATES",
    "NoParse",
    "Refusal",
    "STD_NAMES",
    "STD_TYPES",
    "T",
    "TYPE_CHECKING",
    "Token",
    "Where",
    "active",
    "is_template",
    "looks_like_type",
]

import sys as _sys

_sys.modules[__name__] = _engine
