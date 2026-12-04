"""User-defined literals the standard library defines: ``std::chrono``'s.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import units as _engine
from pycxx.runtime.units import (
    DURATIONS as DURATIONS,
)
from pycxx.runtime.units import (
    Unsupported as Unsupported,
)
from pycxx.runtime.units import (
    duration_literal as duration_literal,
)
from pycxx.runtime.units import (
    user_literal as user_literal,
)

__all__ = [
    "DURATIONS",
    "Unsupported",
    "duration_literal",
    "user_literal",
]

import sys as _sys

_sys.modules[__name__] = _engine
