"""Floating-point contraction: ``a * b + c`` rounded once where ROOT's compiler fuses it.

ROOT's libraries are compiled by clang, whose default ``-ffp-contract=on`` turns a multiply
and an add written in one expression into one fused multiply-add - one rounding where the
two operations make two. On arm64 the instruction is always there and clang always uses it;
on x86-64 the baseline ROOT is built for has none. So ``Uniform``'s ``x1 + (x2 - x1) * r``
and ``Gaus``'s ``mean + sigma * result`` are rounded once on an arm64 machine and twice on
an x86-64 one, and a draw is ROOT's to the last bit only when it is rounded as the machine
it runs on rounds it. :data:`CONTRACTS` is that one decision, made from the machine: it is
the same rule, by the same names, as the C++ layer above this package applies to the code
it translates, so the two never disagree on one machine.

:func:`fma` is the fused operation itself, correctly rounded: Python's own from 3.13, the C
library's before that, and for arrays an exact algorithm on NumPy's arithmetic.
:func:`fmuladd` is LLVM's intrinsic of that name: fused where :data:`CONTRACTS` says the
compiler fuses, the plain product and sum where it does not.
"""

from __future__ import annotations

import math
import platform
from collections.abc import Callable
from fractions import Fraction
from typing import Any, overload

import numpy as np

__all__ = ["CONTRACTS", "contracts", "fma", "fmuladd"]

#: The processors whose compilers fuse a multiply and an add written together: the arm64
#: Macs and Linux machines ROOT runs on, under each one's name for the architecture.
FUSING = ("arm64", "aarch64")


def contracts(machine: str) -> bool:
    """Whether clang contracts ``a * b + c`` on ``machine``, as ``platform.machine()`` names it."""
    return machine.lower() in FUSING


#: Whether this machine's build of ROOT fuses its multiply-adds. Every fused site in this
#: package reads this one flag.
CONTRACTS = contracts(platform.machine())


def _exact_fma(a: float, b: float, c: float) -> float:
    """``a * b + c`` worked out exactly in rationals and rounded once - slow, and always right,
    for a C library without ``fma`` and for the arguments the array algorithm cannot take."""
    if not (math.isfinite(a) and math.isfinite(b) and math.isfinite(c)):
        return a * b + c
    exact = Fraction(a) * Fraction(b) + Fraction(c)
    if exact == 0:
        # A zero sum is signed as the rounded operations would sign it: -0 only from two -0s.
        return a * b + c
    try:
        return float(exact)
    except OverflowError:
        return math.inf if exact > 0 else -math.inf


def _c_fma() -> Callable[[float, float, float], float]:
    """The C library's ``fma``, where Python's ``math`` has none: correctly rounded, and the
    exact function the oracle's compiler emits; the rational one where there is no C library."""
    import ctypes
    import ctypes.util

    try:
        found = ctypes.CDLL(ctypes.util.find_library("m") or None).fma
    except (OSError, AttributeError):
        return _exact_fma
    found.restype = ctypes.c_double
    found.argtypes = [ctypes.c_double, ctypes.c_double, ctypes.c_double]
    return found


#: The scalar fused multiply-add, from wherever this Python finds one.
_scalar: Callable[[float, float, float], float] = getattr(math, "fma", None) or _c_fma()

#: Dekker's splitter, ``2**27 + 1``: a double times it splits into two halves of 26 bits.
_SPLIT = 134217729.0
#: The largest magnitude a factor may have for the split not to overflow, and for the product
#: and the sum not to: far above any number a multiply-add is used on here.
_HUGE = 2.0**995
#: The smallest magnitude a product or a result may have for every step to stay exact: below
#: it the product's rounding error, or the result, would be subnormal.
_TINY = 2.0**-960


def _two_product(a: Any, b: Any) -> tuple[Any, Any]:
    """The product rounded, and what the rounding lost - exactly, by Dekker's splitting."""
    p = a * b
    t = _SPLIT * a
    ah = t - (t - a)
    al = a - ah
    t = _SPLIT * b
    bh = t - (t - b)
    bl = b - bh
    return p, ((ah * bh - p) + ah * bl + al * bh) + al * bl


def _two_sum(a: Any, b: Any) -> tuple[Any, Any]:
    """The sum rounded, and what the rounding lost - exactly, by Knuth's six operations."""
    s = a + b
    bb = s - a
    return s, (a - (s - bb)) + (b - bb)


def _odd_sum(a: Any, b: Any) -> Any:
    """``a + b`` rounded to odd: an inexact sum that lands on an even last bit is moved to its
    odd neighbour on the side of the exact value, so no later rounding can tie."""
    s, lost = _two_sum(a, b)
    even = (s.view(np.int64) & 1) == 0
    toward = np.where(lost > 0, np.inf, -np.inf)
    return np.where((lost != 0) & even, np.nextafter(s, toward), s)


def _array_fma(a: Any, b: Any, c: Any) -> Any:
    """Boldo and Melquiond's emulated fused multiply-add on whole arrays: the exact product,
    its exact sum with ``c``, the two small parts added with rounding to odd, and one rounding
    to nearest at the end - which is the correctly rounded ``a * b + c`` wherever nothing
    overflows or goes subnormal. Elements outside that are worked out one at a time."""
    with np.errstate(all="ignore"):
        uh, ul = _two_product(a, b)
        th, tl = _two_sum(c, uh)
        z = th + _odd_sum(tl, ul)
        sizes = np.maximum(np.abs(a), np.abs(b))
        safe = (sizes < _HUGE) & (np.abs(c) < _HUGE) & np.isfinite(c)
        safe &= ((np.abs(uh) >= _TINY) | (uh == 0) & ((a == 0) | (b == 0))) & (np.abs(z) >= _TINY)
    if safe.all():
        return z
    for at in zip(*np.nonzero(~safe), strict=True):
        z[at] = _scalar(float(a[at]), float(b[at]), float(c[at]))
    return z


@overload
def fma(a: float, b: float, c: float) -> float: ...
@overload
def fma(a: Any, b: Any, c: Any) -> Any: ...
def fma(a: Any, b: Any, c: Any) -> Any:
    """``std::fma``: ``a * b + c`` rounded once - of numbers, or of arrays element by element."""
    if np.ndim(a) or np.ndim(b) or np.ndim(c):
        arrays = np.broadcast_arrays(*(np.asarray(x, dtype=np.float64) for x in (a, b, c)))
        return _array_fma(*(np.array(x) for x in arrays))
    return _scalar(float(a), float(b), float(c))


@overload
def fmuladd(a: float, b: float, c: float) -> float: ...
@overload
def fmuladd(a: Any, b: Any, c: Any) -> Any: ...
def fmuladd(a: Any, b: Any, c: Any) -> Any:
    """``a * b + c`` as compiled C++ computes it on this machine: fused where it
    :data:`CONTRACTS`, the product and the sum each rounded where it does not."""
    return fma(a, b, c) if CONTRACTS else a * b + c
