"""The C++ types a macro declares, and what each means for the Python it becomes.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.ctype import (
    BUILTIN_WORDS as BUILTIN_WORDS,
)
from pycxx.ctype import (
    FLOATING as FLOATING,
)
from pycxx.ctype import (
    INTEGRAL as INTEGRAL,
)
from pycxx.ctype import (
    MODIFIERS as MODIFIERS,
)
from pycxx.ctype import (
    SIGNABLE as SIGNABLE,
)
from pycxx.ctype import (
    SIZES as SIZES,
)
from pycxx.ctype import (
    SMART as SMART,
)
from pycxx.ctype import (
    STD_TYPEDEFS as STD_TYPEDEFS,
)
from pycxx.ctype import (
    STRINGS as STRINGS,
)
from pycxx.ctype import (
    CType as CType,
)
from pycxx.ctype import (
    _integer as _integer,
)
from pycxx.ctype import (
    _signed as _signed,
)
from pycxx.ctype import (
    active as active,
)
from pycxx.ctype import (
    builtin_name as builtin_name,
)
from pycxx.ctype import (
    canonical as canonical,
)
from pycxx.ctype import (
    dataclass as dataclass,
)
from pycxx.ctype import (
    field as field,
)
from pycxx.ctype import (
    replace as replace,
)

from pycxx import ctype as _engine

__all__ = [
    "BUILTIN_WORDS",
    "CType",
    "FLOATING",
    "INTEGRAL",
    "MODIFIERS",
    "SIGNABLE",
    "SIZES",
    "SMART",
    "STD_TYPEDEFS",
    "STRINGS",
    "active",
    "builtin_name",
    "canonical",
    "dataclass",
    "field",
    "replace",
]

import sys as _sys

_sys.modules[__name__] = _engine
