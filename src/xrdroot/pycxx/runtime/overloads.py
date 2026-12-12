"""A session's functions: one overload set a name, whichever programs its functions are from.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import overloads as _engine
from pycxx.runtime.overloads import (
    Signature as Signature,
)
from pycxx.runtime.overloads import (
    declare_functions as declare_functions,
)
from pycxx.runtime.overloads import (
    forget_functions as forget_functions,
)
from pycxx.runtime.overloads import (
    functions_of as functions_of,
)
from pycxx.runtime.overloads import (
    overloaded_elsewhere as overloaded_elsewhere,
)
from pycxx.runtime.overloads import (
    refresh_functions as refresh_functions,
)

__all__ = [
    "Signature",
    "declare_functions",
    "forget_functions",
    "functions_of",
    "overloaded_elsewhere",
    "refresh_functions",
]

import sys as _sys

_sys.modules[__name__] = _engine
