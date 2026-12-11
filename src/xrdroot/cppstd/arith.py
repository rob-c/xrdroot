"""C's arithmetic where Python's differs: division, remainder, conversions and wrapping.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import arith as _engine
from pycxx.std.arith import (
    _integer as _integer,
)
from pycxx.std.arith import (
    c_exit as c_exit,
)
from pycxx.std.arith import (
    cassert as cassert,
)
from pycxx.std.arith import (
    comma as comma,
)
from pycxx.std.arith import (
    div as div,
)
from pycxx.std.arith import (
    f32 as f32,
)
from pycxx.std.arith import (
    fdiv as fdiv,
)
from pycxx.std.arith import (
    i8 as i8,
)
from pycxx.std.arith import (
    i16 as i16,
)
from pycxx.std.arith import (
    i32 as i32,
)
from pycxx.std.arith import (
    i64 as i64,
)
from pycxx.std.arith import (
    idiv as idiv,
)
from pycxx.std.arith import (
    imod as imod,
)
from pycxx.std.arith import (
    mod as mod,
)
from pycxx.std.arith import (
    to_int as to_int,
)
from pycxx.std.arith import (
    u8 as u8,
)
from pycxx.std.arith import (
    u16 as u16,
)
from pycxx.std.arith import (
    u32 as u32,
)
from pycxx.std.arith import (
    u64 as u64,
)
from pycxx.std.arith import (
    wrap as wrap,
)

__all__ = [
    "c_exit",
    "cassert",
    "comma",
    "div",
    "f32",
    "fdiv",
    "i16",
    "i32",
    "i64",
    "i8",
    "idiv",
    "imod",
    "mod",
    "to_int",
    "u16",
    "u32",
    "u64",
    "u8",
    "wrap",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
