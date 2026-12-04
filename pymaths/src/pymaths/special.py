"""``xrdroot.mathsmore``: the layer ROOT puts in ``libMathMore`` - what GSL adds to MathCore.

``MathMore`` is where ROOT keeps the functions it takes from GSL: the elliptic integrals, the
exponential integral, the zeta function, Lambert's W. Each of these is computed here from its
own definition rather than from a library, and each is checked against the number ROOT prints
for it (``~/.local/root-oracle``), so the values agree to the last few digits.
"""

from __future__ import annotations

import math
from typing import Any as Any

__all__ = [
    "comp_ellint_1",
    "comp_ellint_2",
    "ellint_1",
    "ellint_2",
    "expint",
    "lambert_W0",
    "riemann_zeta",
]

#: Euler's constant, which the exponential integral and Lambert's W both need.
EULER = 0.57721566490153286


def _agm(first: float, second: float) -> list[tuple[float, float]]:
    """Every step of the arithmetic-geometric mean, the last one being the mean itself."""
    steps: list[tuple[float, float]] = []
    while abs(first - second) > 1e-17 * abs(first):
        steps.append((first, second))
        first, second = 0.5 * (first + second), math.sqrt(first * second)
    steps.append((first, second))
    return steps


def comp_ellint_1(k: float) -> float:
    """``comp_ellint_1(k)``: the complete elliptic integral of the first kind, ``K(k)``.

    ``K = pi / (2 * agm(1, sqrt(1 - k^2)))``, which converges quadratically.
    """
    if abs(k) > 1:
        raise ValueError(f"the complete first-kind integral needs |k| <= 1, not {k}")
    mean: float = _agm(1.0, math.sqrt(1.0 - k * k))[-1][0]
    return math.pi / (2.0 * mean)


def comp_ellint_2(k: float) -> float:
    """``comp_ellint_2(k)``: the complete elliptic integral of the second kind, ``E(k)``.

    The incomplete integral taken round a quarter turn, which is what it is: ``E(k, pi/2)``.
    """
    if abs(k) > 1:
        raise ValueError(f"the complete second-kind integral needs |k| <= 1, not {k}")
    return ellint_2(k, 0.5 * math.pi)


#: The Gauss-Legendre nodes and weights on [-1, 1], for the elliptic integrals.
_NODES = (-0.9602898564975363, -0.7966664774136267, -0.5255324099163290,
          -0.1834346424956498, 0.1834346424956498, 0.5255324099163290,
          0.7966664774136267, 0.9602898564975363)  # fmt: skip
_WEIGHTS = (0.1012285362903763, 0.2223810344533745, 0.3137066458778873,
            0.3626837833783620, 0.3626837833783620, 0.3137066458778873,
            0.2223810344533745, 0.1012285362903763)  # fmt: skip

#: How many panels the rule splits the angle into: the integrand is smooth, so few are needed.
PANELS = 16


def _quadrature(function: Any, low: float, high: float, panels: int = PANELS) -> float:
    """Gauss-Legendre over ``panels`` equal panels, which integrates a smooth integrand exactly."""
    total = 0.0
    for panel in range(panels):
        start = low + panel * (high - low) / panels
        stop = low + (panel + 1) * (high - low) / panels
        half, middle = 0.5 * (stop - start), 0.5 * (stop + start)
        total += half * sum(weight * function(middle + half * node)
                            for node, weight in zip(_NODES, _WEIGHTS, strict=True))  # fmt: skip
    return float(total)


def ellint_1(k: float, phi: float) -> float:
    """``ellint_1(k, phi)``: the incomplete elliptic integral of the first kind, ``F(k, phi)``.

    ``F = int_0^phi d(theta) / sqrt(1 - k^2 sin^2(theta))``, which the Gauss-Legendre rule above
    integrates directly - the integrand is smooth everywhere for ``|k| < 1``.
    """
    if abs(k) > 1:
        raise ValueError(f"the incomplete elliptic integral needs |k| <= 1, not {k}")
    return _quadrature(lambda angle: 1.0 / math.sqrt(1.0 - k * k * math.sin(angle) ** 2),
                       0.0, phi)  # fmt: skip


def ellint_2(k: float, phi: float) -> float:
    """``ellint_2(k, phi)``: the incomplete elliptic integral of the second kind, ``E(k, phi)``.

    ``E = int_0^phi sqrt(1 - k^2 sin^2(theta)) d(theta)``, the same rule again.
    """
    if abs(k) > 1:
        raise ValueError(f"the incomplete elliptic integral needs |k| <= 1, not {k}")
    return _quadrature(lambda angle: math.sqrt(1.0 - k * k * math.sin(angle) ** 2),
                       0.0, phi)  # fmt: skip


def riemann_zeta(s: float, terms: int = 40) -> float:
    """``riemann_zeta(s)``: Euler-Maclaurin's sum, which is how GSL's ``zeta`` gets its digits."""
    if s <= 1.0:
        raise ValueError(f"the zeta function is summed for s > 1 here, not {s}")
    return _zeta_sum(s, terms) + _zeta_corrections(s, terms)


def _zeta_sum(s: float, terms: int) -> float:
    """The partial sum, up to ``terms``, of ``n^-s`` plus the integral that follows it."""
    total = float(sum(index ** -s for index in range(1, terms + 1)))
    made: float = total + terms ** (1 - s) / (s - 1.0) - 0.5 * terms ** -s
    return made


def _zeta_corrections(s: float, terms: int) -> float:
    """Euler-Maclaurin's first three correction terms, which take the sum to double precision."""
    first = s * terms ** (-s - 1) / 12.0
    second = s * (s + 1) * (s + 2) * terms ** (-s - 3) / 720.0
    third = s * (s + 1) * (s + 2) * (s + 3) * (s + 4) * terms ** (-s - 5) / 30240.0
    made: float = first - second + third
    return made


def expint(x: float) -> float:
    """``expint(x)``: ROOT's name for the exponential integral ``Ei(x)``, not ``E1``.

    ``Ei(x) = gamma + ln(x) + sum x^n / (n n!)`` below 40, and its asymptotic series above,
    which is where GSL's ``expint_Ei`` switches.
    """
    if x == 0.0:
        return -math.inf
    if x < 0:
        return _ei_series(x)
    if x <= 40.0:
        return _ei_series(x)
    return _ei_asymptotic(x)


def _ei_series(x: float) -> float:
    """The Maclaurin series of ``Ei``, which converges quickly below 40."""
    term, total, index = 1.0, 0.0, 0
    while True:
        index += 1
        term *= x / index
        add = term / index
        total += add
        if abs(add) < 1e-18 * max(1.0, abs(total)):
            break
    return EULER + math.log(abs(x)) + total


def _ei_asymptotic(x: float) -> float:
    """The asymptotic series of ``Ei``, which is what GSL uses above 40."""
    # The series is asymptotic: its terms shrink until ``n`` reaches ``x`` and then diverge,
    # so it is truncated where they turn, which is the most accurate it can be.
    term, total, index = 1.0, 1.0, 0
    while True:
        index += 1
        term *= index / x
        total += term
        if index >= x:
            break
    value: float = math.exp(x) / x * total
    return value


def lambert_W0(x: float) -> float:
    """``lambert_W0(x)``: the principal branch of Lambert's W, by Halley's iteration.

    Halley's steps reach the last bit of the answer in three or four rounds and
    then bounce between the two floats it lives between, each round re-rounding
    to its neighbour; a step that stops shrinking is that bounce, and the
    answer is whichever neighbour has ``w e^w`` nearer ``x``.
    """
    if x == 0.0:
        return 0.0
    if x < -1.0 / math.e:
        raise ValueError(f"Lambert's W is not real below -1/e, and {x} is")
    guess = math.log(1.0 + x) if x > 0 else -1.0 + math.sqrt(2.0 * (math.e * x + 1.0))
    shrinking = math.inf
    while True:
        exponential = math.exp(guess)
        difference = guess * exponential - x
        denominator = exponential * (guess + 1.0) - (guess + 2.0) * difference / (2.0 * guess + 2.0)
        step = difference / denominator
        guess -= step
        if abs(step) >= shrinking and abs(step) <= 4.0 * math.ulp(guess):
            return _the_nearer(guess, guess + step, x)
        shrinking = abs(step)
        if shrinking < 1e-17 * max(1.0, abs(guess)):
            return guess


def _the_nearer(first: float, second: float, x: float) -> float:
    """Whichever of the two floats the answer bounces between leaves ``w e^w - x`` smaller."""
    if abs(first * math.exp(first) - x) <= abs(second * math.exp(second) - x):
        return first
    return second
