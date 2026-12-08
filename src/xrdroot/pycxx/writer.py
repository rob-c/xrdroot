"""Python source, written a line at a time, remembering the C++ line behind each.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.writer import (
    INDENT as INDENT,
)
from pycxx.writer import (
    Where as Where,
)
from pycxx.writer import (
    Writer as Writer,
)
from pycxx.writer import (
    contextmanager as contextmanager,
)

from pycxx import writer as _engine

__all__ = [
    "INDENT",
    "Where",
    "Writer",
    "contextmanager",
]

import sys as _sys

_sys.modules[__name__] = _engine
