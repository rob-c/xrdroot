"""``sscanf``: C's reading of a text by a format - the mirror of the ``printf`` family.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import cformat as _engine
from pycppstd.cformat import (
    _NO_TARGET as _NO_TARGET,
)
from pycppstd.cformat import (
    _STEPS as _STEPS,
)
from pycppstd.cformat import (
    BASES as BASES,
)
from pycppstd.cformat import (
    EOF as EOF,
)
from pycppstd.cformat import (
    EXHAUSTED as EXHAUSTED,
)
from pycppstd.cformat import (
    INTEGERS as INTEGERS,
)
from pycppstd.cformat import (
    MATCHED as MATCHED,
)
from pycppstd.cformat import (
    MISMATCH as MISMATCH,
)
from pycppstd.cformat import (
    REAL as REAL,
)
from pycppstd.cformat import (
    REALS as REALS,
)
from pycppstd.cformat import (
    SPACES as SPACES,
)
from pycppstd.cformat import (
    SPEC as SPEC,
)
from pycppstd.cformat import (
    _base_of as _base_of,
)
from pycppstd.cformat import (
    _conversion as _conversion,
)
from pycppstd.cformat import (
    _field as _field,
)
from pycppstd.cformat import (
    _literal as _literal,
)
from pycppstd.cformat import (
    _Scan as _Scan,
)
from pycppstd.cformat import (
    _store as _store,
)
from pycppstd.cformat import (
    _store_chars as _store_chars,
)
from pycppstd.cformat import (
    _store_text as _store_text,
)
from pycppstd.cformat import (
    _text as _text,
)
from pycppstd.cformat import (
    _tokens as _tokens,
)
from pycppstd.cformat import (
    _value as _value,
)
from pycppstd.cformat import (
    _whitespace as _whitespace,
)
from pycppstd.cformat import (
    sscanf as sscanf,
)
from pycppstd.cformat import (
    text_into as text_into,
)

__all__ = [
    "BASES",
    "EOF",
    "EXHAUSTED",
    "INTEGERS",
    "MATCHED",
    "MISMATCH",
    "REAL",
    "REALS",
    "SPACES",
    "SPEC",
    "sscanf",
    "text_into",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
