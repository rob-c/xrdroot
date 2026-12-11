"""``std::mt19937`` and the distributions a macro draws from it, number for number as libc++'s.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import random as _engine
from pycxx.std.random import (
    DEFAULT_SEED as DEFAULT_SEED,
)
from pycxx.std.random import (
    FACTORIALS as FACTORIALS,
)
from pycxx.std.random import (
    LOWER as LOWER,
)
from pycxx.std.random import (
    MATRIX_A as MATRIX_A,
)
from pycxx.std.random import (
    POISSON_SERIES as POISSON_SERIES,
)
from pycxx.std.random import (
    UPPER as UPPER,
)
from pycxx.std.random import (
    M as M,
)
from pycxx.std.random import (
    N as N,
)
from pycxx.std.random import (
    _clamped as _clamped,
)
from pycxx.std.random import (
    _FloatUniform as _FloatUniform,
)
from pycxx.std.random import (
    _tempered as _tempered,
)
from pycxx.std.random import (
    canonical as canonical,
)
from pycxx.std.random import (
    canonical_float as canonical_float,
)
from pycxx.std.random import (
    default_random_engine as default_random_engine,
)
from pycxx.std.random import (
    exponential_distribution as exponential_distribution,
)
from pycxx.std.random import (
    mt19937 as mt19937,
)
from pycxx.std.random import (
    normal_distribution as normal_distribution,
)
from pycxx.std.random import (
    poisson_distribution as poisson_distribution,
)
from pycxx.std.random import (
    uniform_int_distribution as uniform_int_distribution,
)
from pycxx.std.random import (
    uniform_real_distribution as uniform_real_distribution,
)

__all__ = [
    "DEFAULT_SEED",
    "LOWER",
    "M",
    "MATRIX_A",
    "N",
    "UPPER",
    "canonical",
    "default_random_engine",
    "mt19937",
    "normal_distribution",
    "uniform_int_distribution",
    "uniform_real_distribution",
    "FACTORIALS",
    "POISSON_SERIES",
    "canonical_float",
    "exponential_distribution",
    "poisson_distribution",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
