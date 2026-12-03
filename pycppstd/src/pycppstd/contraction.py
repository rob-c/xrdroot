"""Floating-point contraction: ``a * b + c`` rounded once where a C++ compiler fuses it.

Clang's default, ``-ffp-contract=on``, lets it turn a multiply and an add written in one
expression into one fused multiply-add, which rounds once where the two operations round
twice. Whether it does depends on the processor: on arm64 the instruction is always there
and clang always uses it, so every ``x * y + z`` in ROOT's libraries, and in a macro cling
compiles, is fused; on x86-64 the baseline ROOT is built for has no fused multiply-add and
nothing is. A number made by a multiply-add is therefore ROOT's to the last bit only when
it is rounded as the machine it runs on would round it, and :data:`CONTRACTS` is that one
decision, made once from the machine.

The rule clang follows is narrow, and the callers follow it too: only a product that is
itself an operand of the ``+`` or ``-`` is fused - not one stored in a variable first, not
one converted to another type on the way, and not one of two constants, which the compiler
works out before any instruction is chosen. ``a * b - c`` is ``fma(a, b, -c)`` and
``c - a * b`` is ``fma(-a, b, c)``; ``x += a * b`` is ``fma(a, b, x)``.

:func:`fma` is the fused operation itself, correctly rounded: Python's own from 3.13, the C
library's before that, and for arrays an exact algorithm on NumPy's arithmetic.
:func:`fmuladd` is LLVM's intrinsic of that name - fused where :data:`CONTRACTS` says the
compiler fuses, the plain product and sum where it does not - and :func:`fmuladdf` is its
``float`` form.
"""

from __future__ import annotations

import math
import platform
from collections.abc import Callable
from fractions import Fraction
from typing import Any, overload

import numpy as np

from .arith import f32

__all__ = [
    "CONTRACTS", "accumulate", "accumulate_at", "contracts", "fma", "fmaf", "fmuladd", "fmuladdf",
]  # fmt: skip

#: The processors whose compilers fuse a multiply and an add written together: the arm64
#: Macs and Linux machines ROOT runs on, under each one's name for the architecture.
FUSING = ("arm64", "aarch64")


def contracts(machine: str) -> bool:
    """Whether clang contracts ``a * b + c`` on ``machine``, as ``platform.machine()`` names it."""
    return machine.lower() in FUSING


#: Whether this machine's compiled C++ - ROOT's libraries and cling's macros - fuses its
#: multiply-adds. Every fused site in xrdroot reads this one flag.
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
#: How many steps of a sum :func:`accumulate` first tries at once, and the fewest it tries.
_WINDOW = 64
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
def fmaf(a: float, b: float, c: float) -> float: ...
@overload
def fmaf(a: Any, b: Any, c: Any) -> Any: ...
def fmaf(a: Any, b: Any, c: Any) -> Any:
    """``std::fmaf``: ``a * b + c`` of three floats, rounded once to a float - of numbers, or of
    arrays element by element, as a fill loop written as arrays computes it.

    The product of two floats is exact in a double, so the double sum's one rounding is the
    only error before the float's; rounding twice is wrong only when the double lands on the
    midpoint of two floats, where what the double sum lost says which way the exact one lies.
    """
    if np.ndim(a) or np.ndim(b) or np.ndim(c):
        return _array_fmaf(*np.broadcast_arrays(*(np.asarray(x, np.float64) for x in (a, b, c))))
    product = a * b
    total = product + c
    nearest = np.float32(total)
    if float(nearest) == total:
        return total
    back = total - product
    lost = (product - (total - back)) + (c - back)
    other = np.nextafter(nearest, np.float32(math.copysign(np.inf, total - float(nearest))))
    if lost == 0 or (float(nearest) + float(other)) / 2 != total:
        return float(nearest)
    return float(max(nearest, other) if lost > 0 else min(nearest, other))


def _array_fmaf(a: Any, b: Any, c: Any) -> Any:
    """:func:`fmaf` of whole arrays: each double sum rounded to the float on the side of
    what it lost, wherever it lies exactly between two floats."""
    with np.errstate(all="ignore"):
        total, lost = _two_sum(a * b, c)
        nearest = total.astype(np.float32)
        toward = np.where(total > nearest, np.float32(np.inf), np.float32(-np.inf))
        other = np.nextafter(nearest, toward)
        tie = (nearest.astype(np.float64) + other.astype(np.float64)) / 2 == total
        beyond = np.where(lost > 0, np.maximum(nearest, other), np.minimum(nearest, other))
        return np.where(tie & (lost != 0), beyond, nearest).astype(np.float64)


def _numeric(value: Any) -> bool:
    """Is ``value`` a number, or an array of numbers - something a fused multiply-add takes?"""
    if isinstance(value, np.ndarray):
        return value.dtype.kind in "biuf"
    return isinstance(value, (int, float, np.number))


@overload
def fmuladd(a: float, b: float, c: float) -> float: ...
@overload
def fmuladd(a: Any, b: Any, c: Any) -> Any: ...
def fmuladd(a: Any, b: Any, c: Any) -> Any:
    """``a * b + c`` as compiled C++ computes it on this machine: fused where it
    :data:`CONTRACTS`, the product and the sum each rounded where it does not.

    Numbers and arrays of numbers are fused; anything else - an object with arithmetic of
    its own - is multiplied and added as it defines those, which is all C++ would do with it.
    """
    if not CONTRACTS:
        return a * b + c
    if type(a) is float and type(b) is float and type(c) is float:
        # A factor of one makes the product exact, and an exact product rounds once either
        # way: no call into the C library for a fill's weight of one or a unit width.
        return a * b + c if a == 1.0 or b == 1.0 else _scalar(a, b, c)
    if _numeric(a) and _numeric(b) and _numeric(c):
        return fma(a, b, c)
    return a * b + c


@overload
def fmuladdf(a: float, b: float, c: float) -> float: ...
@overload
def fmuladdf(a: Any, b: Any, c: Any) -> Any: ...
def fmuladdf(a: Any, b: Any, c: Any) -> Any:
    """:func:`fmuladd` of floats, rounded to a float as compiled ``float`` code rounds: once
    where the machine fuses, after the product and again after the sum where it does not."""
    if CONTRACTS and _numeric(a) and _numeric(b) and _numeric(c):
        return fmaf(a, b, c)
    return f32(f32(a * b) + c)


def accumulate(total: float, heads: Any, lasts: Any) -> float:
    """``total += heads[i] * lasts[i]`` for every ``i`` in turn, as compiled C++ runs that loop.

    Each step is one :func:`fmuladd`, so where the machine fuses, each sum is rounded once
    from the exact product - which no NumPy reduction does. It is still done an array at a
    time: the plain running sums are formed, each step is fused from the sum before it, and
    only where the two first part is the loop walked on from the fused value. A step can
    only part from its plain sum while the total is not much bigger than what is added to
    it, so the walk is short however long the loop.
    """
    heads = np.asarray(heads, dtype=np.float64).ravel()
    lasts = np.asarray(lasts, dtype=np.float64).ravel()
    if not CONTRACTS:
        return float(np.add.accumulate(np.concatenate(([total], heads * lasts)))[-1])
    at, window = 0, _WINDOW
    while at < len(heads):
        stop = min(len(heads), at + window)
        part = slice(at, stop)
        partial = np.add.accumulate(np.concatenate(([total], heads[part] * lasts[part])))
        fused = _array_fma(heads[part], lasts[part], partial[:-1])
        parted = np.flatnonzero((fused != partial[1:]) & ~(np.isnan(fused) & np.isnan(partial[1:])))
        if not len(parted):
            total, at, window = float(partial[-1]), stop, 2 * window
            continue
        first = int(parted[0])
        total, at, window = float(fused[first]), at + first + 1, max(_WINDOW, 2 * first)
    return float(total)


def accumulate_at(cells: Any, index: Any, heads: Any, lasts: Any) -> None:
    """``cells[index[i]] += heads[i] * lasts[i]`` for every ``i`` in turn: :func:`accumulate`
    for each cell, over the entries that land in it, as ``numpy.add.at`` adds the products."""
    index = np.asarray(index).ravel()
    heads = np.broadcast_to(np.asarray(heads, dtype=np.float64), index.shape)
    lasts = np.broadcast_to(np.asarray(lasts, dtype=np.float64), index.shape)
    if not CONTRACTS:
        np.add.at(cells, index, heads * lasts)
        return
    if not len(index):
        return
    order = np.argsort(index, kind="stable")
    found, starts = np.unique(index[order], return_index=True)
    for cell, entries in zip(found.tolist(), np.split(order, starts[1:]), strict=True):
        cells[cell] = accumulate(float(cells[cell]), heads[entries], lasts[entries])
