"""The words of a C++ macro, each knowing the file and line it came from.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.tokens import (
    ESCAPE as ESCAPE,
)
from pycxx.tokens import (
    ESCAPES as ESCAPES,
)
from pycxx.tokens import (
    PATTERN as PATTERN,
)
from pycxx.tokens import (
    PUNCTUATORS as PUNCTUATORS,
)
from pycxx.tokens import (
    Refusal as Refusal,
)
from pycxx.tokens import (
    Token as Token,
)
from pycxx.tokens import (
    Where as Where,
)
from pycxx.tokens import (
    _escape as _escape,
)
from pycxx.tokens import (
    _joined as _joined,
)
from pycxx.tokens import (
    _kind as _kind,
)
from pycxx.tokens import (
    _words as _words,
)
from pycxx.tokens import (
    stray as stray,
)
from pycxx.tokens import (
    tokenize as tokenize,
)
from pycxx.tokens import (
    unescape as unescape,
)

from pycxx import tokens as _engine

__all__ = [
    "ESCAPE",
    "ESCAPES",
    "PATTERN",
    "PUNCTUATORS",
    "Refusal",
    "Token",
    "Where",
    "stray",
    "tokenize",
    "unescape",
]

import sys as _sys

_sys.modules[__name__] = _engine
