"""C++ value construction preserves payloads while making independent object values.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import valuecopy as _engine
from pycxx.std.valuecopy import (
    copy_sharing as copy_sharing,
)
from pycxx.std.valuecopy import (
    value_copy as value_copy,
)

__all__ = [
    "value_copy",
    "copy_sharing",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
