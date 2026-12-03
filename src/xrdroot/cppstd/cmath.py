"""``<cmath>`` with C's answers at the edges: ``nan`` and ``inf`` rather than exceptions.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import cmath as _engine
from pycppstd.cmath import (
    INF as INF,
)
from pycppstd.cmath import (
    M_1_PI as M_1_PI,
)
from pycppstd.cmath import (
    M_2_PI as M_2_PI,
)
from pycppstd.cmath import (
    M_2_SQRTPI as M_2_SQRTPI,
)
from pycppstd.cmath import (
    M_E as M_E,
)
from pycppstd.cmath import (
    M_LN2 as M_LN2,
)
from pycppstd.cmath import (
    M_LN10 as M_LN10,
)
from pycppstd.cmath import (
    M_LOG2E as M_LOG2E,
)
from pycppstd.cmath import (
    M_LOG10E as M_LOG10E,
)
from pycppstd.cmath import (
    M_PI as M_PI,
)
from pycppstd.cmath import (
    M_PI_2 as M_PI_2,
)
from pycppstd.cmath import (
    M_PI_4 as M_PI_4,
)
from pycppstd.cmath import (
    M_SQRT1_2 as M_SQRT1_2,
)
from pycppstd.cmath import (
    M_SQRT2 as M_SQRT2,
)
from pycppstd.cmath import (
    NAN as NAN,
)
from pycppstd.cmath import (
    NUMBERS as NUMBERS,
)
from pycppstd.cmath import (
    VECTOR_RESULT as VECTOR_RESULT,
)
from pycppstd.cmath import (
    _c as _c,
)
from pycppstd.cmath import (
    _complex_c as _complex_c,
)
from pycppstd.cmath import (
    _elementwise as _elementwise,
)
from pycppstd.cmath import (
    _logarithm as _logarithm,
)
from pycppstd.cmath import (
    _numbers as _numbers,
)
from pycppstd.cmath import (
    _plain_c as _plain_c,
)
from pycppstd.cmath import (
    _pow as _pow,
)
from pycppstd.cmath import (
    _promoted as _promoted,
)
from pycppstd.cmath import (
    acos as acos,
)
from pycppstd.cmath import (
    acosh as acosh,
)
from pycppstd.cmath import (
    asin as asin,
)
from pycppstd.cmath import (
    asinh as asinh,
)
from pycppstd.cmath import (
    atan as atan,
)
from pycppstd.cmath import (
    atan2 as atan2,
)
from pycppstd.cmath import (
    atanh as atanh,
)
from pycppstd.cmath import (
    cabs as cabs,
)
from pycppstd.cmath import (
    cbrt as cbrt,
)
from pycppstd.cmath import (
    ceil as ceil,
)
from pycppstd.cmath import (
    copysign as copysign,
)
from pycppstd.cmath import (
    cos as cos,
)
from pycppstd.cmath import (
    cosh as cosh,
)
from pycppstd.cmath import (
    cround as cround,
)
from pycppstd.cmath import (
    erf as erf,
)
from pycppstd.cmath import (
    erfc as erfc,
)
from pycppstd.cmath import (
    exp as exp,
)
from pycppstd.cmath import (
    exp2 as exp2,
)
from pycppstd.cmath import (
    expm1 as expm1,
)
from pycppstd.cmath import (
    fabs as fabs,
)
from pycppstd.cmath import (
    fast_acos as fast_acos,
)
from pycppstd.cmath import (
    fast_asin as fast_asin,
)
from pycppstd.cmath import (
    fast_atan as fast_atan,
)
from pycppstd.cmath import (
    fast_cos as fast_cos,
)
from pycppstd.cmath import (
    fast_exp as fast_exp,
)
from pycppstd.cmath import (
    fast_log as fast_log,
)
from pycppstd.cmath import (
    fast_sin as fast_sin,
)
from pycppstd.cmath import (
    fast_tan as fast_tan,
)
from pycppstd.cmath import (
    floor as floor,
)
from pycppstd.cmath import (
    fmax as fmax,
)
from pycppstd.cmath import (
    fmin as fmin,
)
from pycppstd.cmath import (
    fmod as fmod,
)
from pycppstd.cmath import (
    hypot as hypot,
)
from pycppstd.cmath import (
    isfinite as isfinite,
)
from pycppstd.cmath import (
    isinf as isinf,
)
from pycppstd.cmath import (
    isnan as isnan,
)
from pycppstd.cmath import (
    lgamma as lgamma,
)
from pycppstd.cmath import (
    log as log,
)
from pycppstd.cmath import (
    log1p as log1p,
)
from pycppstd.cmath import (
    log2 as log2,
)
from pycppstd.cmath import (
    log10 as log10,
)
from pycppstd.cmath import (
    pow as pow,
)
from pycppstd.cmath import (
    set_vector_result as set_vector_result,
)
from pycppstd.cmath import (
    sin as sin,
)
from pycppstd.cmath import (
    sinh as sinh,
)
from pycppstd.cmath import (
    sqrt as sqrt,
)
from pycppstd.cmath import (
    tan as tan,
)
from pycppstd.cmath import (
    tanh as tanh,
)
from pycppstd.cmath import (
    tgamma as tgamma,
)
from pycppstd.cmath import (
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
