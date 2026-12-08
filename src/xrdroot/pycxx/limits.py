"""``std::numeric_limits<T>``'s members, written as the constants they are.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.limits import (
    FLAGS as FLAGS,
)
from pycxx.limits import (
    FUNCTIONS as FUNCTIONS,
)
from pycxx.limits import (
    CType as CType,
)
from pycxx.limits import (
    is_limit as is_limit,
)
from pycxx.limits import (
    limit as limit,
)
from pycxx.limits import (
    limit_text as limit_text,
)
from pycxx.limits import (
    limit_type as limit_type,
)

from pycxx import limits as _engine

__all__ = [
    "CType",
    "FLAGS",
    "FUNCTIONS",
    "is_limit",
    "limit",
    "limit_text",
    "limit_type",
]

import sys as _sys

_sys.modules[__name__] = _engine
