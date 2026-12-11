"""Floating-point contraction: ``a * b + c`` rounded once where a C++ compiler fuses it.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import contraction as _engine
from pycxx.std.contraction import (
    _HUGE as _HUGE,
)
from pycxx.std.contraction import (
    _SPLIT as _SPLIT,
)
from pycxx.std.contraction import (
    _TINY as _TINY,
)
from pycxx.std.contraction import (
    _WINDOW as _WINDOW,
)
from pycxx.std.contraction import (
    CONTRACTS as CONTRACTS,
)
from pycxx.std.contraction import (
    FUSING as FUSING,
)
from pycxx.std.contraction import (
    _array_fma as _array_fma,
)
from pycxx.std.contraction import (
    _array_fmaf as _array_fmaf,
)
from pycxx.std.contraction import (
    _c_fma as _c_fma,
)
from pycxx.std.contraction import (
    _exact_fma as _exact_fma,
)
from pycxx.std.contraction import (
    _numeric as _numeric,
)
from pycxx.std.contraction import (
    _odd_sum as _odd_sum,
)
from pycxx.std.contraction import (
    _scalar as _scalar,
)
from pycxx.std.contraction import (
    _two_product as _two_product,
)
from pycxx.std.contraction import (
    _two_sum as _two_sum,
)
from pycxx.std.contraction import (
    accumulate as accumulate,
)
from pycxx.std.contraction import (
    accumulate_at as accumulate_at,
)
from pycxx.std.contraction import (
    contracts as contracts,
)
from pycxx.std.contraction import (
    fma as fma,
)
from pycxx.std.contraction import (
    fmaf as fmaf,
)
from pycxx.std.contraction import (
    fmuladd as fmuladd,
)
from pycxx.std.contraction import (
    fmuladdf as fmuladdf,
)

__all__ = [
    "CONTRACTS",
    "FUSING",
    "accumulate",
    "accumulate_at",
    "contracts",
    "fma",
    "fmaf",
    "fmuladd",
    "fmuladdf",
]

import sys as _sys

_sys.modules[__name__] = _engine
