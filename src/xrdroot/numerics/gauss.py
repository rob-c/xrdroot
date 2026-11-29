"""``ROOT::Math::GaussLegendreIntegrator``: Gauss-Legendre quadrature of a function of one number.

ROOT's ``GaussIntegrator`` and ``GaussLegendreIntegrator`` both integrate with a Gauss-Legendre
rule: the first fixes the order at twice ``fNumberPoints`` plus one - ten points, twenty-one
abscissae - and the second takes the order a caller sets. The nodes and weights are the roots of
the Legendre polynomial and their quadrature weights, which ROOT computes once with Newton's
method; they are computed here the same way, so a smooth integrand gets ROOT's answer to the last
few bits.

    >>> from xrdroot.numerics import gauss_legendre
    >>> round(gauss_legendre(lambda x: x * x, 0.0, 1.0, 10), 12)
    0.333333333333
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

__all__ = ["GaussLegendre", "gauss_legendre"]

#: A rule's abscissae and weights depend only on the order, and ROOT computes them once per
#: order too; a cache keeps a fit that integrates thousands of times from redoing Newton.
_RULES: dict[int, tuple[tuple[float, ...], tuple[float, ...]]] = {}


def nodes(order: int) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The ``order``-point Gauss-Legendre abscissae in ``[-1, 1]`` and their weights.

    ROOT's ``GaussLegendreIntegrator::CalcGaussLegendreSamplingPoints`` finds them by Newton's
    method from ``cos(pi (i - 1/4) / (n + 1/2))``; ``numpy.polynomial.legendre.leggauss`` solves
    the same equations to the same roots, so the rule is ROOT's.
    """
    if order < 1:
        raise ValueError(f"a Gauss-Legendre rule of {order} points does not exist")
    if order not in _RULES:
        points, weights = np.polynomial.legendre.leggauss(int(order))
        _RULES[order] = (
            tuple(float(value) for value in points),
            tuple(float(value) for value in weights),
        )
    return _RULES[order]


def gauss_legendre(f: Callable[[float], Any], a: float, b: float, order: int = 21) -> float:
    """``f`` integrated over ``[a, b]`` with the ``order``-point Gauss-Legendre rule."""
    points, weights = nodes(order)
    half, middle = 0.5 * (float(b) - float(a)), 0.5 * (float(b) + float(a))
    return float(half * sum(weight * f(middle + half * point)
                            for point, weight in zip(points, weights, strict=True)))  # fmt: skip


class GaussLegendre:
    """``ROOT::Math::GaussLegendreIntegrator``: the rule, its order, and the last integral's error.

    ``SetNumberPoints(n)`` sets the order - ROOT's ``fNumberPoints``, whose default is ten - and
    ``Integral(a, b)`` integrates the function ``SetFunction`` was given. A rule has no error
    estimate of its own, so ``NEval`` is the order and ``Error`` is what a caller's own
    comparison of two orders would give: zero, as ROOT's ``GaussIntegrator`` reports.
    """

    #: ROOT's default order: ``GaussLegendreIntegrator``'s ``fNumberPoints``.
    DEFAULT_POINTS = 10

    def __init__(self, points: int = DEFAULT_POINTS) -> None:
        self._points = int(points)
        self._f: Callable[[float], Any] | None = None
        self._abs_tol = 1e-15
        self._rel_tol = 1e-15
        self._error = 0.0
        self._calls = 0

    def SetNumberPoints(self, points: int) -> None:
        self._points = int(points)

    def GetNumberPoints(self) -> int:
        return self._points

    def GetWeightVectors(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """``GetWeightVectors``: the abscissae and the weights of the order set."""
        return nodes(self._points)

    def SetFunction(self, f: Callable[[float], Any]) -> None:
        self._f = f
        self._calls = 0

    def SetRelTolerance(self, tolerance: float) -> None:
        self._rel_tol = float(tolerance)

    def SetAbsTolerance(self, tolerance: float) -> None:
        self._abs_tol = float(tolerance)

    def Integral(self, a: float, b: float) -> float:
        """``Integral(a, b)``: the rule's estimate of the integral over the range."""
        if self._f is None:
            raise ValueError("GaussLegendreIntegrator.Integral before SetFunction")
        self._calls = self._points
        found = gauss_legendre(self._f, a, b, self._points)
        self._error = abs(found) * self._rel_tol + self._abs_tol
        return found

    def NEval(self) -> int:
        return self._calls

    def Error(self) -> float:
        return self._error

    def Options(self) -> dict[str, Any]:
        return {"Integrator": "GaussLegendre", "Points": self._points,
                "AbsTolerance": self._abs_tol, "RelTolerance": self._rel_tol}  # fmt: skip

    def SetOptions(self, options: Any = None) -> None:
        """``SetOptions``: ROOT's options object; a mapping of the names returns here."""
        for name, value in (getattr(options, "items", lambda: [])() or []):
            if name in ("Points", "NumberPoints"):
                self._points = int(value)
            elif name == "AbsTolerance":
                self._abs_tol = float(value)
            elif name == "RelTolerance":
                self._rel_tol = float(value)
