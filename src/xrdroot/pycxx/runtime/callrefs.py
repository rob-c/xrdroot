"""What a call returns a reference to, held so a compound assignment evaluates it once.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import callrefs as _engine
from pycxx.runtime.callrefs import (
    CallRef as CallRef,
)
from pycxx.runtime.callrefs import (
    HeldRef as HeldRef,
)
from pycxx.runtime.callrefs import (
    assign_call as assign_call,
)
from pycxx.runtime.callrefs import (
    assign_into as assign_into,
)
from pycxx.runtime.callrefs import (
    assign_method as assign_method,
)

__all__ = [
    "CallRef",
    "HeldRef",
    "assign_call",
    "assign_into",
    "assign_method",
]

import sys as _sys

_sys.modules[__name__] = _engine
