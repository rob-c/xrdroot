"""What translating or running C++ can go wrong with, always with the C++ line.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.errors import (
    CxxError as CxxError,
)
from pycxx.errors import (
    MacroError as MacroError,
)
from pycxx.errors import (
    NothingToRun as NothingToRun,
)
from pycxx.errors import (
    Refusal as Refusal,
)
from pycxx.errors import (
    Unsupported as Unsupported,
)
from pycxx.errors import (
    Where as Where,
)

from pycxx import errors as _engine

__all__ = [
    "CxxError",
    "MacroError",
    "NothingToRun",
    "Refusal",
    "Unsupported",
    "Where",
]

import sys as _sys

_sys.modules[__name__] = _engine
