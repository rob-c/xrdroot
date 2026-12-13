"""Character buffers: the memory ``new char[n]`` hands out, which C writes into in place.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import buffers as _engine
from pycxx.std.buffers import (
    CharBuffer as CharBuffer,
)
from pycxx.std.buffers import (
    pointer_diff as pointer_diff,
)
from pycxx.std.buffers import (
    pointer_moved as pointer_moved,
)
from pycxx.std.buffers import (
    pointer_order as pointer_order,
)
from pycxx.std.buffers import (
    put_char as put_char,
)
from pycxx.std.buffers import (
    same_pointer as same_pointer,
)
from pycxx.std.buffers import (
    text_into as text_into,
)

__all__ = [
    "CharBuffer",
    "pointer_diff",
    "pointer_moved",
    "pointer_order",
    "same_pointer",
    "put_char",
    "text_into",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
