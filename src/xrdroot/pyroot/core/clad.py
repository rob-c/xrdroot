"""``ROOT.clad``: automatic differentiation of a function a macro declared.

Clad differentiates C++ at the interpreter, so a line such as
``clad::differentiate(pow2, 0).execute(1)`` is evaluated when the interpreter runs it.
xrdroot's functions are Python functions, so the derivative is computed forward with a
dual number carrying the value and its first two derivatives through the function's
arithmetic and the ``TMath`` functions it calls.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, ClassVar

from ...errors import UnsupportedFeatureError

__all__ = ["clad"]


class _Dual:
    """A value with its first and second derivatives, as forward differentiation carries them."""

    __slots__ = ("first", "second", "value")

    def __init__(self, value: Any, first: float = 0.0, second: float = 0.0) -> None:
        self.value = float(value)
        self.first = float(first)
        self.second = float(second)

    @classmethod
    def of(cls, value: Any) -> _Dual:
        """``value`` as a dual number: a plain number is a constant."""
        return value if isinstance(value, _Dual) else cls(value)

    def __add__(self, other: Any) -> _Dual:
        right = _Dual.of(other)
        return _Dual(self.value + right.value, self.first + right.first,
                     self.second + right.second)

    __radd__ = __add__

    def __sub__(self, other: Any) -> _Dual:
        right = _Dual.of(other)
        return _Dual(self.value - right.value, self.first - right.first,
                     self.second - right.second)

    def __rsub__(self, other: Any) -> _Dual:
        return _Dual.of(other) - self

    def __mul__(self, other: Any) -> _Dual:
        right = _Dual.of(other)
        return _Dual(self.value * right.value,
                     self.first * right.value + self.value * right.first,
                     self.second * right.value + 2.0 * self.first * right.first
                     + self.value * right.second)

    __rmul__ = __mul__

    def _inverse(self) -> _Dual:
        inverse = 1.0 / self.value
        return _Dual(inverse, -self.first * inverse * inverse,
                     2.0 * self.first * self.first * inverse * inverse * inverse
                     - self.second * inverse * inverse)

    def __truediv__(self, other: Any) -> _Dual:
        return self * _Dual.of(other)._inverse()

    def __rtruediv__(self, other: Any) -> _Dual:
        return _Dual.of(other) * self._inverse()

    def __pow__(self, other: Any) -> _Dual:
        exponent = _Dual.of(other)
        if exponent.first != 0.0 or exponent.second != 0.0:
            return (exponent * self._log())._exp()
        power = exponent.value
        value = self.value**power
        first = power * (self.value ** (power - 1.0)) * self.first
        second = power * (power - 1.0) * (self.value ** (power - 2.0)) * self.first**2
        second += power * (self.value ** (power - 1.0)) * self.second
        return _Dual(value, first, second)

    def __neg__(self) -> _Dual:
        return _Dual(-self.value, -self.first, -self.second)

    def __abs__(self) -> _Dual:
        sign = -1.0 if self.value < 0.0 else 1.0
        return _Dual(abs(self.value), sign * self.first, sign * self.second)

    def _exp(self) -> _Dual:
        raised = math.exp(self.value)
        return _Dual(raised, raised * self.first, raised * (self.second + self.first**2))

    def _log(self) -> _Dual:
        value = self.value
        return _Dual(math.log(value), self.first / value,
                     (self.second * value - self.first**2) / (value * value))

    def _log2(self) -> _Dual:
        value = self.value
        scale = math.log(2.0)
        return _Dual(math.log2(value), self.first / (value * scale),
                     (self.second * value - self.first**2) / (value * value * scale))

    def _log10(self) -> _Dual:
        value = self.value
        scale = math.log(10.0)
        return _Dual(math.log10(value), self.first / (value * scale),
                     (self.second * value - self.first**2) / (value * value * scale))

    def _sin(self) -> _Dual:
        sine, cosine = math.sin(self.value), math.cos(self.value)
        return _Dual(sine, cosine * self.first,
                     cosine * self.second - sine * self.first**2)

    def _cos(self) -> _Dual:
        sine, cosine = math.sin(self.value), math.cos(self.value)
        return _Dual(cosine, -sine * self.first,
                     -sine * self.second - cosine * self.first**2)

    def _tan(self) -> _Dual:
        tangent = math.tan(self.value)
        secant = 1.0 + tangent * tangent
        return _Dual(tangent, secant * self.first,
                     secant * (self.second + 2.0 * tangent * self.first**2))

    def _sinh(self) -> _Dual:
        sine, cosine = math.sinh(self.value), math.cosh(self.value)
        return _Dual(sine, cosine * self.first,
                     cosine * self.second + sine * self.first**2)

    def _cosh(self) -> _Dual:
        sine, cosine = math.sinh(self.value), math.cosh(self.value)
        return _Dual(cosine, sine * self.first,
                     sine * self.second + cosine * self.first**2)

    def _tanh(self) -> _Dual:
        tangent = math.tanh(self.value)
        sech2 = 1.0 - tangent * tangent
        return _Dual(tangent, sech2 * self.first,
                     sech2 * (self.second - 2.0 * tangent * self.first**2))

    def _erf(self) -> _Dual:
        scale = _erf_scale(self.value)
        return _Dual(math.erf(self.value), scale * self.first,
                     scale * (self.second - 2.0 * self.value * self.first**2))

    def _erfc(self) -> _Dual:
        scale = _erf_scale(self.value)
        return _Dual(math.erfc(self.value), -scale * self.first,
                     -scale * (self.second - 2.0 * self.value * self.first**2))


def _erf_scale(value: float) -> float:
    """The derivative of ``erf`` at ``value``, which ``erfc`` has with the other sign."""
    return 2.0 / math.sqrt(math.pi) * math.exp(-value * value)


#: ``TMath`` functions written as the dual method that differentiates them.
_DERIVED: dict[str, str] = {
    "Sin": "_sin",
    "Cos": "_cos",
    "Tan": "_tan",
    "SinH": "_sinh",
    "CosH": "_cosh",
    "TanH": "_tanh",
    "Exp": "_exp",
    "Log": "_log",
    "Log2": "_log2",
    "Log10": "_log10",
    "Erf": "_erf",
    "Erfc": "_erfc",
}


def _dual_power(base: Any, exponent: Any) -> _Dual:
    """``TMath::Power`` at dual arguments."""
    return _Dual.of(base) ** _Dual.of(exponent)


def _dual_min(first: Any, second: Any) -> _Dual:
    """``TMath::Min`` at dual arguments: the smaller keeps its derivative."""
    left, right = _Dual.of(first), _Dual.of(second)
    return left if left.value <= right.value else right


def _dual_max(first: Any, second: Any) -> _Dual:
    """``TMath::Max`` at dual arguments: the larger keeps its derivative."""
    left, right = _Dual.of(first), _Dual.of(second)
    return left if left.value >= right.value else right


#: ``TMath`` functions that take two arguments.
_SPECIAL: dict[str, Callable[..., _Dual]] = {
    "Power": _dual_power,
    "Min": _dual_min,
    "Max": _dual_max,
}


class _DualTMath:
    """``TMath`` seen by a differentiated function: its functions work on dual numbers."""

    __slots__ = ("_tmath",)

    def __init__(self, tmath: Any) -> None:
        self._tmath = tmath

    def __getattr__(self, name: str) -> Any:
        method = _DERIVED.get(name)
        if method is not None:
            return lambda value: getattr(_Dual.of(value), method)()
        special = _SPECIAL.get(name)
        if special is not None:
            return special
        return getattr(self._tmath, name)


class _DualRoot:
    """The host namespace seen by a differentiated function, with ``TMath`` dual-aware."""

    __slots__ = ("_root",)

    def __init__(self, root: Any) -> None:
        self._root = root

    def __getattr__(self, name: str) -> Any:
        if name == "TMath":
            return _DualTMath(getattr(self._root, name))
        return getattr(self._root, name)


def _dual_evaluate(function: Any, arguments: list[Any]) -> Any:
    """Run ``function`` with its ``ROOT`` name replaced by the dual-aware namespace."""
    namespace = getattr(function, "__globals__", None)
    if not isinstance(namespace, dict):
        return function(*arguments)
    root = namespace.get("ROOT")
    if root is None:
        return function(*arguments)
    namespace["ROOT"] = _DualRoot(root)
    try:
        return function(*arguments)
    finally:
        namespace["ROOT"] = root


class _Derivative:
    """One ``clad::differentiate`` call, waiting for the point to differentiate at."""

    __slots__ = ("_function", "_index", "_order")

    def __init__(self, function: Any, index: Any, order: int) -> None:
        if order not in (1, 2):
            raise UnsupportedFeatureError(
                f"clad::differentiate<{order}> asks for derivative order {order}, and "
                "xrdroot computes only first and second derivatives: use order 1 or 2."
            )
        self._function = function
        self._index = int(index)
        self._order = order

    def execute(self, *arguments: Any) -> float:
        """The derivative at ``arguments``: ``.execute(1, 2)`` for a two-argument function."""
        values = list(arguments)
        values[self._index] = _Dual(values[self._index], 1.0)
        result = _dual_evaluate(self._function, values)
        if not isinstance(result, _Dual):
            return 0.0
        return result.first if self._order == 1 else result.second


class _Differentiate:
    """``clad::differentiate``, called bare or subscripted by the derivative order."""

    __slots__ = ()

    def __call__(self, function: Any, index: Any = 0) -> _Derivative:
        return _Derivative(function, index, 1)

    def __getitem__(self, order: Any) -> Callable[..., _Derivative]:
        return lambda function, index=0: _Derivative(function, index, int(order))


class _Clad:
    """``ROOT.clad``: Clad's differentiation entry points over translated functions."""

    differentiate: ClassVar[_Differentiate] = _Differentiate()


clad = _Clad()
