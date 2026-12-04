"""Compatibility imports retain the generic C++ implementation and type identities.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import arith as _engine
from pycxx.runtime.arith import (
    _integer as _integer,
)
from pycxx.runtime.arith import (
    c_exit as c_exit,
)
from pycxx.runtime.arith import (
    cassert as cassert,
)
from pycxx.runtime.arith import (
    comma as comma,
)
from pycxx.runtime.arith import (
    div as div,
)
from pycxx.runtime.arith import (
    f32 as f32,
)
from pycxx.runtime.arith import (
    fdiv as fdiv,
)
from pycxx.runtime.arith import (
    i8 as i8,
)
from pycxx.runtime.arith import (
    i16 as i16,
)
from pycxx.runtime.arith import (
    i32 as i32,
)
from pycxx.runtime.arith import (
    i64 as i64,
)
from pycxx.runtime.arith import (
    idiv as idiv,
)
from pycxx.runtime.arith import (
    imod as imod,
)
from pycxx.runtime.arith import (
    mod as mod,
)
from pycxx.runtime.arith import (
    to_int as to_int,
)
from pycxx.runtime.arith import (
    u8 as u8,
)
from pycxx.runtime.arith import (
    u16 as u16,
)
from pycxx.runtime.arith import (
    u32 as u32,
)
from pycxx.runtime.arith import (
    u64 as u64,
)
from pycxx.runtime.arith import (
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

import sys as _sys

_sys.modules[__name__] = _engine
