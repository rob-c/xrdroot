"""``ROOT::Math::ChebyshevApprox``: a function's Chebyshev series, as GSL fits and evaluates it.

ROOT's class is a thin wrapper over GSL's ``gsl_cheb_series``: the coefficients come from the
cosine transform of the function sampled at the series' own abscissae, ``operator()`` is
Clenshaw's recurrence, and ``Deriv``/``Integral`` are GSL's two coefficient recurrences.
Those three are what this port writes, so a macro that prints ``c(x)`` or ``c.EvalErr(x)``
gets ROOT's numbers.
"""

from __future__ import annotations

import math
from typing import Any

__all__ = ["ChebyshevApprox"]


class ChebyshevApprox:
    """``ChebyshevApprox(f, a, b, n)``: the order-``n`` series for ``f`` on ``[a, b]``."""

    def __init__(
        self, function: Any, a: float | None = None, b: float | None = None, n: int = 0
    ) -> None:
        """``f`` on ``[a, b]`` at order ``n``; ``Deriv`` and ``Integral`` build theirs instead."""
        if a is None or b is None:
            raise ValueError("ChebyshevApprox needs the range it approximates over, a < b")
        if a >= b:
            raise ValueError(f"ChebyshevApprox needs a < b, not [{a}, {b}]")
        self._a, self._b = float(a), float(b)
        self._coefficients = _coefficients(function, self._a, self._b, int(n))

    @classmethod
    def _from_coefficients(cls, a: float, b: float, coefficients: list[float]) -> ChebyshevApprox:
        """A series whose coefficients are already known, which is what ``Deriv`` answers."""
        made = cls.__new__(cls)
        made._a, made._b, made._coefficients = float(a), float(b), coefficients
        return made

    def __call__(self, x: float, n: int | None = None) -> float:
        return _clenshaw(self._coefficients, self._scaled(x), n)

    def EvalErr(self, x: float, n: int | None = None) -> tuple[float, float]:
        """``EvalErr(x)``: the value, and GSL's estimate - the last coefficient of the sum."""
        value = _clenshaw(self._coefficients, self._scaled(x), n)
        order = (
            len(self._coefficients) - 1 if n is None else min(int(n), len(self._coefficients) - 1)
        )
        return value, abs(self._coefficients[order])

    def Deriv(self) -> ChebyshevApprox:
        """``Deriv``: a new series holding the derivative's coefficients."""
        return ChebyshevApprox._from_coefficients(
            self._a, self._b, _derivative_coefficients(self._coefficients, self._b - self._a)
        )

    def Integral(self) -> ChebyshevApprox:
        """``Integral``: a new series of the integral whose lower limit is ``a``."""
        return ChebyshevApprox._from_coefficients(
            self._a, self._b, _integral_coefficients(self._coefficients, self._a, self._b)
        )

    def _scaled(self, x: float) -> float:
        """``x`` on ``[-1, 1]``, which is where the series is defined."""
        return (2 * x - self._b - self._a) / (self._b - self._a)

    def __repr__(self) -> str:
        return f"ChebyshevApprox(order={len(self._coefficients) - 1}, [{self._a}, {self._b}])"


def _coefficients(function: Any, a: float, b: float, order: int) -> list[float]:
    """GSL's ``gsl_cheb_init``: the cosine transform of ``f`` at the series' own abscissae."""
    samples = [_sample(function, a, b, k, order) for k in range(order + 1)]
    count = order + 1
    coefficients = []
    for j in range(count):
        total = 0.0
        for k, sample in enumerate(samples):
            total += sample * math.cos(math.pi * j * (k + 0.5) / count)
        # GSL keeps ``c[0]`` unhalved and halves it again inside every evaluation, so a list
        # of these is the series ``c[0]/2 + c[1]*T_1 + ...``, which is what the recursions below
        # and ``_clenshaw`` both expect.
        coefficients.append(2 * total / count)
    return coefficients


def _sample(function: Any, a: float, b: float, k: int, order: int) -> float:
    """``f`` at the ``k``th abscissa, ``cos(pi*(k+1/2)/(order+1))`` mapped onto ``[a, b]``."""
    centre, radius = 0.5 * (a + b), 0.5 * (b - a)
    return float(_value(function, centre + radius * math.cos(math.pi * (k + 0.5) / (order + 1))))


def _value(function: Any, x: float) -> float:
    """``f(x)``, whether the caller passed a callable or an ``IGenFunction``-like object."""
    return float(function(x))


def _clenshaw(coefficients: list[float], y: float, order: int | None = None) -> float:
    """GSL's ``gsl_cheb_eval``: Clenshaw's recurrence at the scaled argument."""
    last = len(coefficients) - 1 if order is None else min(int(order), len(coefficients) - 1)
    first = second = 0.0
    for j in range(last, 0, -1):
        first, second = 2 * y * first - second + coefficients[j], first
    return y * first - second + 0.5 * coefficients[0]


def _derivative_coefficients(coefficients: list[float], span: float) -> list[float]:
    """GSL's ``gsl_cheb_calc_deriv``: ``d[j-1] = d[j+1] + 2 j c[j]``, then scaled by ``2/span``."""
    count = len(coefficients)
    derived = [0.0] * count
    if count < 2:
        return derived
    derived[count - 1] = 0.0
    derived[count - 2] = 2 * (count - 1) * coefficients[count - 1]
    for j in range(count - 2, 0, -1):
        following = derived[j + 1] if j + 1 < count else 0.0
        derived[j - 1] = following + 2 * j * coefficients[j]
    scale = 2 / span
    return [value * scale for value in derived]


def _integral_coefficients(coefficients: list[float], a: float, b: float) -> list[float]:
    """GSL's ``gsl_cheb_calc_integ``: the series of the integral that vanishes at ``a``."""
    count = len(coefficients)
    span = b - a
    integrated = [0.0] * count
    if count < 2:
        return integrated
    total = 0.0
    for j in range(1, count - 1):
        integrated[j] = span / (4 * j) * (coefficients[j - 1] - coefficients[j + 1])
        total += integrated[j] * (-1) ** (j + 1)
    integrated[0] = 2 * total
    return integrated
