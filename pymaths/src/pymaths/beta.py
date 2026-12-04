"""The regularized incomplete Beta function and its inverse, by Lentz and Newton.

``I_x(a, b)`` by the continued fraction Numerical Recipes calls ``betai`` - Lentz's
method, which converges quickly below ``(a+1)/(a+b+2)`` and is used on the other
tail through the symmetry ``I_x(a, b) = 1 - I_{1-x}(b, a)`` - and its inverse by
Newton steps kept inside a bracket, so a quantile of a lopsided Beta is found
however many decades from the middle it lies.

These are the numbers every binomial confidence interval is quoted from:
Clopper-Pearson's limits, Jeffreys' prior, the Beta posterior of a Bayesian
efficiency. They are checked against the values ROOT's ``TEfficiency`` prints.
"""

from __future__ import annotations

import math

__all__ = ["beta_quantile", "regularized_beta"]

#: How close the continued fraction has to come before it is taken as done,
#: and how many terms it may take getting there.
_EPSILON = 1e-16
_TERMS = 500
#: The smallest number the continued fraction divides by, for a zero term.
_TINY = 1e-300


def _log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _fraction_step(a: float, b: float, x: float, m: int) -> tuple[float, float]:
    """The two coefficients of the ``m``-th pair of terms of the fraction."""
    even = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
    odd = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
    return even, odd


def _guarded(value: float) -> float:
    return value if abs(value) > _TINY else _TINY


def _continued_fraction(a: float, b: float, x: float) -> float:
    """The continued fraction for the incomplete Beta function, by Lentz's method.

    It converges quickly for ``x`` below ``(a + 1) / (a + b + 2)``, which is
    where :func:`regularized_beta` uses it; above that it is used for the
    other tail, which is the same sum the other way round.
    """
    c, d = 1.0, 1.0 / _guarded(1.0 - (a + b) * x / (a + 1.0))
    result = d
    for m in range(1, _TERMS):
        for coefficient in _fraction_step(a, b, x, m):
            d = 1.0 / _guarded(1.0 + coefficient * d)
            c = _guarded(1.0 + coefficient / c)
            result *= d * c
        if abs(d * c - 1.0) < _EPSILON:
            return result
    raise ArithmeticError(f"the incomplete Beta function of ({a}, {b}) at {x} did not converge")


def regularized_beta(x: float, a: float, b: float) -> float:
    """``I_x(a, b)``: the probability a Beta(a, b) variable falls below ``x``."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(a * math.log(x) + b * math.log1p(-x) - _log_beta(a, b))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _continued_fraction(a, b, x) / a
    return 1.0 - front * _continued_fraction(b, a, 1.0 - x) / b


def _density(x: float, a: float, b: float) -> float:
    """The Beta(a, b) density at ``x``, which is the slope Newton steps along.

    Near an end a shape below one sends it to infinity; capping the exponent
    keeps the step finite, and a step that is too short is one the bracket
    round it catches up with anyway.
    """
    power = (a - 1.0) * math.log(x) + (b - 1.0) * math.log1p(-x) - _log_beta(a, b)
    return math.exp(min(power, 700.0))


def _between(low: float, high: float) -> float:
    """Halfway across the bracket - by ratio, not difference, when it spans decades.

    A quantile of a lopsided Beta can be 10^-200 and more; halving the
    difference would take a thousand steps to get there, and halving the
    ratio takes a few dozen.
    """
    if high > 4.0 * low:
        return math.sqrt(max(low, 1e-300) * high)
    return (low + high) / 2.0


def _newton(x: float, miss: float, a: float, b: float, low: float, high: float) -> float:
    """One Newton step towards the quantile, or a bisection when it overshoots."""
    slope = _density(x, a, b)
    guess = x - miss / slope if slope > 0.0 else low
    return guess if low < guess < high else _between(low, high)


def _lower_quantile(p: float, a: float, b: float) -> float:
    """:func:`beta_quantile` for an answer of at most a half, which is nearer zero."""
    low, high, x = 0.0, 1.0, a / (a + b)
    for _ in range(400):
        miss = regularized_beta(x, a, b) - p
        if miss == 0.0:
            return x
        low, high = (low, x) if miss > 0.0 else (x, high)
        step = _newton(x, miss, a, b, low, high)
        if abs(step - x) <= 1e-15 * x or step == 0.0:
            return step  # converged, or so close to zero that a double cannot say
        x = step
    return x  # pragma: no cover - the bracket shrinks every step, far past any double


def beta_quantile(p: float, a: float, b: float) -> float:
    """The ``x`` below which a Beta(a, b) variable falls with probability ``p``.

        >>> round(beta_quantile(0.5, 2.0, 2.0), 12)
        0.5

    This is ``ROOT::Math::beta_quantile`` and SciPy's ``betaincinv``: Newton
    on :func:`regularized_beta`, kept inside a bracket that is halved whenever
    a step would leave it, so it converges however lopsided the distribution.
    An answer above a half is worked out as one minus the other tail's, so
    one close to one keeps the digits that say how close.
    """
    if not (a > 0.0 and b > 0.0):
        raise ValueError(f"a Beta distribution needs both shapes above zero, not ({a}, {b})")
    if p <= 0.0 or p >= 1.0:
        return 0.0 if p <= 0.0 else 1.0
    if p > regularized_beta(0.5, a, b):
        return 1.0 - _lower_quantile(1.0 - p, b, a)
    return _lower_quantile(p, a, b)
