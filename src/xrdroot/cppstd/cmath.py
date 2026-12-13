"""``<cmath>`` with C's answers at the edges: ``nan`` and ``inf`` rather than exceptions.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import cmath as _engine
from pycxx.std.cmath import (
    HUGE_VAL as HUGE_VAL,
)
from pycxx.std.cmath import (
    INF as INF,
)
from pycxx.std.cmath import (
    INFINITY as INFINITY,
)
from pycxx.std.cmath import (
    M_1_PI as M_1_PI,
)
from pycxx.std.cmath import (
    M_2_PI as M_2_PI,
)
from pycxx.std.cmath import (
    M_2_SQRTPI as M_2_SQRTPI,
)
from pycxx.std.cmath import (
    M_E as M_E,
)
from pycxx.std.cmath import (
    M_LN2 as M_LN2,
)
from pycxx.std.cmath import (
    M_LN10 as M_LN10,
)
from pycxx.std.cmath import (
    M_LOG2E as M_LOG2E,
)
from pycxx.std.cmath import (
    M_LOG10E as M_LOG10E,
)
from pycxx.std.cmath import (
    M_PI as M_PI,
)
from pycxx.std.cmath import (
    M_PI_2 as M_PI_2,
)
from pycxx.std.cmath import (
    M_PI_4 as M_PI_4,
)
from pycxx.std.cmath import (
    M_SQRT1_2 as M_SQRT1_2,
)
from pycxx.std.cmath import (
    M_SQRT2 as M_SQRT2,
)
from pycxx.std.cmath import (
    NAN as NAN,
)
from pycxx.std.cmath import (
    NUMBERS as NUMBERS,
)
from pycxx.std.cmath import (
    VECTOR_RESULT as VECTOR_RESULT,
)
from pycxx.std.cmath import (
    _c as _c,
)
from pycxx.std.cmath import (
    _complex_c as _complex_c,
)
from pycxx.std.cmath import (
    _elementwise as _elementwise,
)
from pycxx.std.cmath import (
    _logarithm as _logarithm,
)
from pycxx.std.cmath import (
    _numbers as _numbers,
)
from pycxx.std.cmath import (
    _plain_c as _plain_c,
)
from pycxx.std.cmath import (
    _pow as _pow,
)
from pycxx.std.cmath import (
    _promoted as _promoted,
)
from pycxx.std.cmath import (
    acos as acos,
)
from pycxx.std.cmath import (
    acosh as acosh,
)
from pycxx.std.cmath import (
    asin as asin,
)
from pycxx.std.cmath import (
    asinh as asinh,
)
from pycxx.std.cmath import (
    atan as atan,
)
from pycxx.std.cmath import (
    atan2 as atan2,
)
from pycxx.std.cmath import (
    atanh as atanh,
)
from pycxx.std.cmath import (
    cabs as cabs,
)
from pycxx.std.cmath import (
    cbrt as cbrt,
)
from pycxx.std.cmath import (
    ceil as ceil,
)
from pycxx.std.cmath import (
    copysign as copysign,
)
from pycxx.std.cmath import (
    cos as cos,
)
from pycxx.std.cmath import (
    cosh as cosh,
)
from pycxx.std.cmath import (
    cround as cround,
)
from pycxx.std.cmath import (
    erf as erf,
)
from pycxx.std.cmath import (
    erfc as erfc,
)
from pycxx.std.cmath import (
    exp as exp,
)
from pycxx.std.cmath import (
    exp2 as exp2,
)
from pycxx.std.cmath import (
    expm1 as expm1,
)
from pycxx.std.cmath import (
    fabs as fabs,
)
from pycxx.std.cmath import (
    fast_acos as fast_acos,
)
from pycxx.std.cmath import (
    fast_asin as fast_asin,
)
from pycxx.std.cmath import (
    fast_atan as fast_atan,
)
from pycxx.std.cmath import (
    fast_cos as fast_cos,
)
from pycxx.std.cmath import (
    fast_exp as fast_exp,
)
from pycxx.std.cmath import (
    fast_log as fast_log,
)
from pycxx.std.cmath import (
    fast_sin as fast_sin,
)
from pycxx.std.cmath import (
    fast_tan as fast_tan,
)
from pycxx.std.cmath import (
    floor as floor,
)
from pycxx.std.cmath import (
    fmax as fmax,
)
from pycxx.std.cmath import (
    fmin as fmin,
)
from pycxx.std.cmath import (
    fmod as fmod,
)
from pycxx.std.cmath import (
    hypot as hypot,
)
from pycxx.std.cmath import (
    isfinite as isfinite,
)
from pycxx.std.cmath import (
    isinf as isinf,
)
from pycxx.std.cmath import (
    isnan as isnan,
)
from pycxx.std.cmath import (
    lgamma as lgamma,
)
from pycxx.std.cmath import (
    log as log,
)
from pycxx.std.cmath import (
    log1p as log1p,
)
from pycxx.std.cmath import (
    log2 as log2,
)
from pycxx.std.cmath import (
    log10 as log10,
)
from pycxx.std.cmath import (
    pow as pow,
)
from pycxx.std.cmath import (
    remainder as remainder,
)
from pycxx.std.cmath import (
    set_vector_result as set_vector_result,
)
from pycxx.std.cmath import (
    sin as sin,
)
from pycxx.std.cmath import (
    sinh as sinh,
)
from pycxx.std.cmath import (
    sqrt as sqrt,
)
from pycxx.std.cmath import (
    tan as tan,
)
from pycxx.std.cmath import (
    tanh as tanh,
)
from pycxx.std.cmath import (
    tgamma as tgamma,
)
from pycxx.std.cmath import (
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
    "VECTOR_RESULT",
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
    "remainder",
    "set_vector_result",
    "sin",
    "sinh",
    "sqrt",
    "tan",
    "tanh",
    "tgamma",
    "trunc",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
