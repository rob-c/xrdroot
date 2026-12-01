"""The functions an expression can call: C's ``<cmath>``, and whatever a host adds.

Every one of them works on whole arrays at once. A formula here is evaluated in
``double``, so the arguments arrive as ``float64`` - one value per entry, or per
element of the collections the expression loops over - and each function is the
NumPy ufunc that does the same arithmetic, or a few of them put together. C's
``exp``, ``log``, ``sin`` and the rest are the C library's, and so are NumPy's -
except where AVX-512 gives NumPy vectorised ones of its own, which differ in the
last place now and then - so those go through :mod:`pyrandom.libm`, which uses
NumPy's only where it is the C library's. The rare ones NumPy has no ufunc for,
such as ``erf`` and ``tgamma``, go through :mod:`math` an element at a time:
correct, and slow only for the few expressions that ask for them.

The dialect a language puts on top - a library's ``TMath::Abs`` beside C's
``abs``, its own densities, its constants - is added with :func:`register`, and
the names it resolves at call time that are not here at all are asked of
:data:`LOOKUP`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

from pyrandom import libm

__all__ = [
    "CASTS",
    "FUNCTIONS",
    "LOOKUP",
    "STRING_FUNCTIONS",
    "Function",
    "register",
]

Array = Any

#: How a host resolves a call name this language does not know: a session's own
#: compiled formulae, a library's extensions. ``None`` when it has none.
LOOKUP: Callable[[str], "Function | None"] | None = None


class Function:
    """A function's implementation and how many arguments it takes."""

    __slots__ = ("least", "most", "apply")

    def __init__(self, least: int, most: int, apply: Callable[..., Array]) -> None:
        self.least = least
        self.most = most
        self.apply = apply


def _ufunc(ufunc: Callable[..., Array], arity: int = 1) -> Function:
    return Function(arity, arity, ufunc)


def _elementwise(one: Callable[[float], float]) -> Function:
    """A function of one number from :mod:`math`, run over every element."""
    vectorised = np.frompyfunc(one, 1, 1)

    def apply(values: Array) -> Array:
        return np.asarray(vectorised(values), dtype=np.float64)

    return Function(1, 1, apply)


def _c(fast: Callable[[Array], Array], exact: Callable[[float], float], low: float,
       high: float) -> Function:  # fmt: skip
    """NumPy's ``fast`` where it is the C library's ``exact`` - tried from ``low`` to ``high`` -
    else ``exact`` element by element: a formula calls the C library."""
    return _ufunc(libm.choose(fast, exact, low, high))


def _constant(value: float) -> Function:
    return Function(0, 0, lambda: np.float64(value))


def _extreme(ufunc: Callable[..., Array]) -> Function:
    """``min``/``max`` of two or more values, as C's ``fmin`` and ``fmax``."""

    def apply(*values: Array) -> Array:
        return ufunc.reduce(np.broadcast_arrays(*values))  # type: ignore[attr-defined]

    return Function(2, 64, apply)


def _sign(a: Array, b: Array) -> Array:
    """The size of ``a`` with the sign of ``b``, zero counting as plus."""
    return np.where(b >= 0, np.abs(a), -np.abs(a))


def _round(values: Array) -> Array:
    """C's ``round``: halves away from zero, where NumPy's ``rint`` rounds them to even."""
    return np.sign(values) * np.floor(np.abs(values) + 0.5)


_LOG10 = _c(np.log10, math.log10, 1e-12, 1e6)
_LOG2 = _c(np.log2, math.log2, 1e-12, 1e6)
_ASIN = _c(np.arcsin, math.asin, -1.0, 1.0)
_ACOS = _c(np.arccos, math.acos, -1.0, 1.0)
_TANH = _c(np.tanh, math.tanh, -20.0, 20.0)
_ASINH = _c(np.arcsinh, math.asinh, -50.0, 50.0)
_ACOSH = _c(np.arccosh, math.acosh, 1.0, 50.0)
_ATANH = _c(np.arctanh, math.atanh, -1.0, 1.0)

#: C's ``<cmath>``, by the name a formula writes.
CMATH: dict[str, Function] = {
    "abs": _ufunc(np.abs),
    "fabs": _ufunc(np.abs),
    "sqrt": _ufunc(np.sqrt),
    "cbrt": _ufunc(np.cbrt),
    "pow": _ufunc(libm.power, 2),
    "exp": _ufunc(libm.exp),
    "exp2": _ufunc(np.exp2),
    "log": _ufunc(libm.log),
    "log10": _LOG10,
    "log2": _LOG2,
    "sin": _ufunc(libm.sin),
    "cos": _ufunc(libm.cos),
    "tan": _ufunc(libm.tan),
    "asin": _ASIN,
    "acos": _ACOS,
    "atan": _ufunc(libm.atan),
    "atan2": _ufunc(np.arctan2, 2),
    "sinh": _ufunc(libm.sinh),
    "cosh": _ufunc(libm.cosh),
    "tanh": _TANH,
    "asinh": _ASINH,
    "acosh": _ACOSH,
    "atanh": _ATANH,
    "floor": _ufunc(np.floor),
    "ceil": _ufunc(np.ceil),
    "trunc": _ufunc(np.trunc),
    "round": Function(1, 1, _round),
    "rint": _ufunc(np.rint),
    "fmod": _ufunc(np.fmod, 2),
    "hypot": _ufunc(np.hypot, 2),
    "min": _extreme(np.minimum),
    "max": _extreme(np.maximum),
    "fmin": _extreme(np.minimum),
    "fmax": _extreme(np.maximum),
    "erf": _elementwise(math.erf),
    "erfc": _elementwise(math.erfc),
    "tgamma": _elementwise(math.gamma),
    "lgamma": _elementwise(math.lgamma),
    "isnan": _ufunc(np.isnan),
    "isinf": _ufunc(np.isinf),
    "isfinite": _ufunc(np.isfinite),
}

#: Every spelling a function can be called by, against its implementation.
FUNCTIONS: dict[str, Function] = {
    **CMATH,
    **{f"std::{name}": function for name, function in CMATH.items()},
}


def register(names: Mapping[str, Function]) -> None:
    """Add a host's own spellings - ``TMath::Abs``, a density, a constant - to the table."""
    FUNCTIONS.update(names)


def _strstr(haystack: Array, needle: Array) -> Array:
    """C's ``strstr`` as a condition: does the first string hold the second?"""
    return np.char.find(haystack, needle) >= 0


#: The functions whose arguments are strings rather than numbers.
STRING_FUNCTIONS: dict[str, Function] = {"strstr": Function(2, 2, _strstr)}


#: The C++ types a value can be cast to, ``(int)x`` or ``int(x)``, and what NumPy calls each.
CASTS: dict[str, Any] = {
    "bool": np.bool_,
    "char": np.int8,
    "unsigned char": np.uint8,
    "short": np.int16,
    "unsigned short": np.uint16,
    "int": np.int32,
    "unsigned": np.uint32,
    "unsigned int": np.uint32,
    "long": np.int64,
    "long long": np.int64,
    "unsigned long": np.uint64,
    "unsigned long long": np.uint64,
    "float": np.float32,
    "double": np.float64,
}
