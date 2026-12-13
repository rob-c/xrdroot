"""``<cmath>`` as a translation calls it: the standard's numerics, from :mod:`cppstd`.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import cmath as _engine
from pycxx.runtime.cmath import (
    HUGE_VAL as HUGE_VAL,
)
from pycxx.runtime.cmath import (
    INF as INF,
)
from pycxx.runtime.cmath import (
    INFINITY as INFINITY,
)
from pycxx.runtime.cmath import (
    M_1_PI as M_1_PI,
)
from pycxx.runtime.cmath import (
    M_2_PI as M_2_PI,
)
from pycxx.runtime.cmath import (
    M_2_SQRTPI as M_2_SQRTPI,
)
from pycxx.runtime.cmath import (
    M_E as M_E,
)
from pycxx.runtime.cmath import (
    M_LN2 as M_LN2,
)
from pycxx.runtime.cmath import (
    M_LN10 as M_LN10,
)
from pycxx.runtime.cmath import (
    M_LOG2E as M_LOG2E,
)
from pycxx.runtime.cmath import (
    M_LOG10E as M_LOG10E,
)
from pycxx.runtime.cmath import (
    M_PI as M_PI,
)
from pycxx.runtime.cmath import (
    M_PI_2 as M_PI_2,
)
from pycxx.runtime.cmath import (
    M_PI_4 as M_PI_4,
)
from pycxx.runtime.cmath import (
    M_SQRT1_2 as M_SQRT1_2,
)
from pycxx.runtime.cmath import (
    M_SQRT2 as M_SQRT2,
)
from pycxx.runtime.cmath import (
    NAN as NAN,
)
from pycxx.runtime.cmath import (
    NUMBERS as NUMBERS,
)
from pycxx.runtime.cmath import (
    _c as _c,
)
from pycxx.runtime.cmath import (
    _elementwise as _elementwise,
)
from pycxx.runtime.cmath import (
    _logarithm as _logarithm,
)
from pycxx.runtime.cmath import (
    _numbers as _numbers,
)
from pycxx.runtime.cmath import (
    _promoted as _promoted,
)
from pycxx.runtime.cmath import (
    acos as acos,
)
from pycxx.runtime.cmath import (
    acosh as acosh,
)
from pycxx.runtime.cmath import (
    asin as asin,
)
from pycxx.runtime.cmath import (
    asinh as asinh,
)
from pycxx.runtime.cmath import (
    atan as atan,
)
from pycxx.runtime.cmath import (
    atan2 as atan2,
)
from pycxx.runtime.cmath import (
    atanh as atanh,
)
from pycxx.runtime.cmath import (
    cabs as cabs,
)
from pycxx.runtime.cmath import (
    cbrt as cbrt,
)
from pycxx.runtime.cmath import (
    ceil as ceil,
)
from pycxx.runtime.cmath import (
    copysign as copysign,
)
from pycxx.runtime.cmath import (
    cos as cos,
)
from pycxx.runtime.cmath import (
    cosh as cosh,
)
from pycxx.runtime.cmath import (
    cround as cround,
)
from pycxx.runtime.cmath import (
    erf as erf,
)
from pycxx.runtime.cmath import (
    erfc as erfc,
)
from pycxx.runtime.cmath import (
    exp as exp,
)
from pycxx.runtime.cmath import (
    exp2 as exp2,
)
from pycxx.runtime.cmath import (
    expm1 as expm1,
)
from pycxx.runtime.cmath import (
    fabs as fabs,
)
from pycxx.runtime.cmath import (
    fast_acos as fast_acos,
)
from pycxx.runtime.cmath import (
    fast_asin as fast_asin,
)
from pycxx.runtime.cmath import (
    fast_atan as fast_atan,
)
from pycxx.runtime.cmath import (
    fast_cos as fast_cos,
)
from pycxx.runtime.cmath import (
    fast_exp as fast_exp,
)
from pycxx.runtime.cmath import (
    fast_log as fast_log,
)
from pycxx.runtime.cmath import (
    fast_sin as fast_sin,
)
from pycxx.runtime.cmath import (
    fast_tan as fast_tan,
)
from pycxx.runtime.cmath import (
    floor as floor,
)
from pycxx.runtime.cmath import (
    fmax as fmax,
)
from pycxx.runtime.cmath import (
    fmin as fmin,
)
from pycxx.runtime.cmath import (
    fmod as fmod,
)
from pycxx.runtime.cmath import (
    hypot as hypot,
)
from pycxx.runtime.cmath import (
    isfinite as isfinite,
)
from pycxx.runtime.cmath import (
    isinf as isinf,
)
from pycxx.runtime.cmath import (
    isnan as isnan,
)
from pycxx.runtime.cmath import (
    lgamma as lgamma,
)
from pycxx.runtime.cmath import (
    log as log,
)
from pycxx.runtime.cmath import (
    log1p as log1p,
)
from pycxx.runtime.cmath import (
    log2 as log2,
)
from pycxx.runtime.cmath import (
    log10 as log10,
)
from pycxx.runtime.cmath import (
    pow as pow,
)
from pycxx.runtime.cmath import (
    sin as sin,
)
from pycxx.runtime.cmath import (
    sinh as sinh,
)
from pycxx.runtime.cmath import (
    sqrt as sqrt,
)
from pycxx.runtime.cmath import (
    tan as tan,
)
from pycxx.runtime.cmath import (
    tanh as tanh,
)
from pycxx.runtime.cmath import (
    tgamma as tgamma,
)
from pycxx.runtime.cmath import (
    trunc as trunc,
)

__all__ = [
    "INF",
    "M_1_PI",
    "M_2_PI",
    "M_2_SQRTPI",
    "M_E",
    "M_LN10",
    "M_LN2",
    "M_LOG10E",
    "HUGE_VAL",
    "INFINITY",
    "M_LOG2E",
    "M_PI",
    "M_PI_2",
    "M_PI_4",
    "M_SQRT1_2",
    "M_SQRT2",
    "NAN",
    "NUMBERS",
    "acos",
    "acosh",
    "asin",
    "asinh",
    "atan",
    "atan2",
    "atanh",
    "cabs",
    "cbrt",
    "ceil",
    "copysign",
    "cos",
    "cosh",
    "cround",
    "erf",
    "erfc",
    "exp",
    "exp2",
    "expm1",
    "fabs",
    "fast_acos",
    "fast_asin",
    "fast_atan",
    "fast_cos",
    "fast_exp",
    "fast_log",
    "fast_sin",
    "fast_tan",
    "floor",
    "fmax",
    "fmin",
    "fmod",
    "hypot",
    "isfinite",
    "isinf",
    "isnan",
    "lgamma",
    "log",
    "log10",
    "log1p",
    "log2",
    "pow",
    "sin",
    "sinh",
    "sqrt",
    "tan",
    "tanh",
    "tgamma",
    "trunc",
]

import sys as _sys

_sys.modules[__name__] = _engine
