"""``sscanf``: C's reading of a text by a format - the mirror of the ``printf`` family.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import cformat as _engine
from pycxx.std.cformat import (
    _NO_TARGET as _NO_TARGET,
)
from pycxx.std.cformat import (
    _STEPS as _STEPS,
)
from pycxx.std.cformat import (
    BASES as BASES,
)
from pycxx.std.cformat import (
    EOF as EOF,
)
from pycxx.std.cformat import (
    EXHAUSTED as EXHAUSTED,
)
from pycxx.std.cformat import (
    INTEGERS as INTEGERS,
)
from pycxx.std.cformat import (
    MATCHED as MATCHED,
)
from pycxx.std.cformat import (
    MISMATCH as MISMATCH,
)
from pycxx.std.cformat import (
    REAL as REAL,
)
from pycxx.std.cformat import (
    REALS as REALS,
)
from pycxx.std.cformat import (
    SPACES as SPACES,
)
from pycxx.std.cformat import (
    SPEC as SPEC,
)
from pycxx.std.cformat import (
    _base_of as _base_of,
)
from pycxx.std.cformat import (
    _conversion as _conversion,
)
from pycxx.std.cformat import (
    _field as _field,
)
from pycxx.std.cformat import (
    _literal as _literal,
)
from pycxx.std.cformat import (
    _Scan as _Scan,
)
from pycxx.std.cformat import (
    _store as _store,
)
from pycxx.std.cformat import (
    _store_chars as _store_chars,
)
from pycxx.std.cformat import (
    _store_text as _store_text,
)
from pycxx.std.cformat import (
    _text as _text,
)
from pycxx.std.cformat import (
    _tokens as _tokens,
)
from pycxx.std.cformat import (
    _value as _value,
)
from pycxx.std.cformat import (
    _whitespace as _whitespace,
)
from pycxx.std.cformat import (
    sscanf as sscanf,
)
from pycxx.std.cformat import (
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
