"""C++'s overloadable operators as the methods Python calls for them.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.operators import (
    DUNDERS as DUNDERS,
)
from pycxx.operators import (
    FLOATING as FLOATING,
)
from pycxx.operators import (
    INTEGRAL as INTEGRAL,
)
from pycxx.operators import (
    builtin_name as builtin_name,
)
from pycxx.operators import (
    canonical as canonical,
)
from pycxx.operators import (
    conversion as conversion,
)
from pycxx.operators import (
    python_operator as python_operator,
)

from pycxx import operators as _engine

__all__ = [
    "DUNDERS",
    "FLOATING",
    "INTEGRAL",
    "builtin_name",
    "canonical",
    "conversion",
    "python_operator",
]

import sys as _sys

_sys.modules[__name__] = _engine
