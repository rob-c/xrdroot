"""Floating-point contraction: ``a * b + c`` rounded once where a C++ compiler fuses it.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import contraction as _engine
from pycppstd.contraction import (
    _HUGE as _HUGE,
)
from pycppstd.contraction import (
    _SPLIT as _SPLIT,
)
from pycppstd.contraction import (
    _TINY as _TINY,
)
from pycppstd.contraction import (
    _WINDOW as _WINDOW,
)
from pycppstd.contraction import (
    CONTRACTS as CONTRACTS,
)
from pycppstd.contraction import (
    FUSING as FUSING,
)
from pycppstd.contraction import (
    _array_fma as _array_fma,
)
from pycppstd.contraction import (
    _array_fmaf as _array_fmaf,
)
from pycppstd.contraction import (
    _c_fma as _c_fma,
)
from pycppstd.contraction import (
    _exact_fma as _exact_fma,
)
from pycppstd.contraction import (
    _numeric as _numeric,
)
from pycppstd.contraction import (
    _odd_sum as _odd_sum,
)
from pycppstd.contraction import (
    _scalar as _scalar,
)
from pycppstd.contraction import (
    _two_product as _two_product,
)
from pycppstd.contraction import (
    _two_sum as _two_sum,
)
from pycppstd.contraction import (
    accumulate as accumulate,
)
from pycppstd.contraction import (
    accumulate_at as accumulate_at,
)
from pycppstd.contraction import (
    contracts as contracts,
)
from pycppstd.contraction import (
    fma as fma,
)
from pycppstd.contraction import (
    fmaf as fmaf,
)
from pycppstd.contraction import (
    fmuladd as fmuladd,
)
from pycppstd.contraction import (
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
