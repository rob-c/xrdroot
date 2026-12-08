"""What a C++ number literal is worth, and which C++ type it has.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.literals import (
    FLOATING as FLOATING,
)
from pycxx.literals import (
    INTEGER as INTEGER,
)
from pycxx.literals import (
    SUFFIXED as SUFFIXED,
)
from pycxx.literals import (
    SUFFIXES as SUFFIXES,
)
from pycxx.literals import (
    Refusal as Refusal,
)
from pycxx.literals import (
    Where as Where,
)
from pycxx.literals import (
    _floating as _floating,
)
from pycxx.literals import (
    _integer as _integer,
)
from pycxx.literals import (
    _integer_type as _integer_type,
)
from pycxx.literals import (
    active as active,
)
from pycxx.literals import (
    number as number,
)
from pycxx.literals import (
    suffixes as suffixes,
)
from pycxx.literals import (
    user_literal as user_literal,
)

from pycxx import literals as _engine

__all__ = [
    "FLOATING",
    "INTEGER",
    "Refusal",
    "SUFFIXED",
    "SUFFIXES",
    "Where",
    "active",
    "number",
    "suffixes",
    "user_literal",
]

import sys as _sys

_sys.modules[__name__] = _engine
