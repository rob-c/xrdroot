"""The ratio of uniforms in a rectangle round its region, in any number of dimensions.

A point ``(v, u)`` spread evenly over ``0 < v <= f(center + u/v)**(1/(d+1))`` has a ratio
``u/v`` distributed as ``f``, ``d`` being the dimensions of ``u``. :class:`Rectangle` (``nrou``
and ``vnrou``) draws points in the region's bounding rectangle until one is of the region;
:class:`HitAndRun` (``hitro``) walks inside it, a coordinate at a time, which is quicker where
the rectangle is mostly empty but makes numbers that depend on those before.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from .setup import SetupError, Uniform

__all__ = ["Domain", "HitAndRun", "Rectangle", "highest"]

#: A density in several dimensions.
MultiDensity = Callable[[Sequence[float]], float]
#: The lowest and the highest of each coordinate.
Domain = Sequence[tuple[float, float]]

#: How much the rectangle found is made larger by, as a part of itself: the search for its
#: edges comes close to them from within.
MARGIN = 1e-4
#: How much further a side of a walk's rectangle goes, where the region turns out to reach it.
GROWTH = 1.1
#: The first step and the last of the search for the highest of a function, and the part of
#: each step the next is.
FIRST, LAST, PART = 0.5, 1e-7, 0.5
#: The most steps that search makes, for a function that has no highest.
STEPS = 5000


def highest(
    function: MultiDensity, start: Sequence[float], domain: Domain
) -> tuple[float, list[float]]:
    """The largest value of a function found from ``start``, and where, by Hooke and
    Jeeves' search: a step along each coordinate that improves it, then on in the same
    direction, and smaller steps where none does."""
    best, here = function(start), list(start)
    size = [FIRST * abs(x) if x else FIRST for x in start]
    for _ in range(STEPS):
        there, value = _explored(function, here, best, size, domain)
        if value > best:
            here, best = _onwards(function, here, there, value, size, domain)
        elif max(size) < LAST:
            return best, here
        else:
            size = [step * PART for step in size]
    raise SetupError("the region of the density's ratios has no bounding rectangle")


def _onwards(
    function: MultiDensity, here: list[float], there: list[float], best: float,
    size: list[float], domain: Domain,
) -> tuple[list[float], float]:  # fmt: skip
    """As far again beyond a step that was higher, if that and the steps from it are higher."""
    further = [_clipped(2 * b - a, *ends)
               for a, b, ends in zip(here, there, domain, strict=True)]  # fmt: skip
    beyond, value = _explored(function, further, function(further), size, domain)
    return (beyond, value) if value > best else (there, best)


def _clipped(x: float, low: float, high: float) -> float:
    return min(max(x, low), high)


def _explored(
    function: MultiDensity, here: list[float], best: float, size: list[float], domain: Domain
) -> tuple[list[float], float]:
    """A step of the given size along each coordinate in turn, kept where it is higher."""
    there = list(here)
    for i, step in enumerate(size):
        for way in (step, -step):
            trial = [*there]
            trial[i] = _clipped(there[i] + way, *domain[i])
            value = function(trial)
            if value > best:
                there, best = trial, value
                break
    return there, best


class _Region:
    """The region of the ratios of a density, and the rectangle that holds it."""

    def __init__(
        self, density: MultiDensity, uniform: Uniform, *, domain: Domain, center: Sequence[float]
    ) -> None:
        self._density, self._uniform = density, uniform
        self._domain, self._center = list(domain), list(center)
        self._power = 1.0 / (len(self._domain) + 1)

    def _height(self, x: Sequence[float]) -> float:
        """How high the region is where the ratios are ``x``."""
        return float(self._density(x) ** self._power)

    def _edge(self, i: int, way: float) -> float:
        """How far the region reaches along ``u[i]``, towards its positive or negative side."""

        def reach(x: Sequence[float]) -> float:
            return way * (x[i] - self._center[i]) * self._height(x)

        return max(0.0, highest(reach, self._start, self._domain)[0])

    def _bounded(self) -> None:
        """Find the rectangle: the highest ``v``, and the ends of every ``u`` - looked for from
        the center, where they are nought and a step the right way is higher, or from the
        highest point where the density is nothing at the center and so beside it too.
        UNU.RAN looks from the center even then, and makes points that do not vary."""
        top, mode = highest(self._height, self._center, self._domain)
        if not top > 0.0:
            raise SetupError("the density is zero wherever the set-up looked for it")
        self._start = self._center if self._height(self._center) > 0.0 else mode
        self.top = top * (1.0 + MARGIN)
        self.sides: list[tuple[float, float]] = []
        for i in range(len(self._domain)):
            low, high = -self._edge(i, -1.0), self._edge(i, 1.0)
            spare = 0.5 * MARGIN * (high - low)
            self.sides.append((low - spare, high + spare))

    def _point(self, v: float, u: Sequence[float]) -> list[float]:
        return [c + each / v for c, each in zip(self._center, u, strict=True)]

    def _holds(self, v: float, x: Sequence[float]) -> bool:
        """Whether the point of ratios ``x`` at height ``v`` is of the region."""
        for each, (low, high) in zip(x, self._domain, strict=True):
            if not low <= each <= high:
                return False
        return v <= self._height(x)


class Rectangle(_Region):
    """``nrou`` and ``vnrou``: points of the rectangle until one is of the region."""

    def __init__(
        self, density: MultiDensity, uniform: Uniform, *, domain: Domain, center: Sequence[float]
    ) -> None:
        super().__init__(density, uniform, domain=domain, center=center)
        self._bounded()

    def __call__(self) -> list[float]:
        """A point distributed as the density is."""
        while True:
            v = self._uniform() * self.top
            x = self._point(v, [low + self._uniform() * (high - low) for low, high in self.sides])
            if self._holds(v, x):
                return x

    @property
    def volume(self) -> float:
        """The rectangle's volume."""
        return self.top * math.prod(high - low for low, high in self.sides)


class HitAndRun(_Region):
    """``hitro``: a walk in the region, along ``v`` and every ``u`` by turns."""

    def __init__(
        self, density: MultiDensity, uniform: Uniform, *, domain: Domain, center: Sequence[float],
        thinning: int = 1, burnin: int = 0,
    ) -> None:  # fmt: skip
        super().__init__(density, uniform, domain=domain, center=center)
        self._bounded()
        self._thinning = thinning
        v = 0.5 * self._height(self._start)
        self._at = [v, *(v * (x - c) for x, c in zip(self._start, self._center, strict=True))]
        self._turn = 0
        for _ in range(burnin):
            self._step()

    def __call__(self) -> list[float]:
        """The walk's next point: near the last one, and in the long run as the density is."""
        for _ in range(self._thinning):
            self._step()
        return self._point(self._at[0], self._at[1:])

    def _line(self) -> tuple[float, float]:
        """The part of the walk's line the region is in: along a ``u``, from one end of the
        domain to the other at the walk's height, or to the rectangle's side where the domain
        has no end. A side, or the top, is moved out to where it is outside the region first:
        the search for it may have found no more than the highest of one near peak."""
        if not self._turn:
            while self._inside(self.top):
                self.top *= GROWTH
            return 0.0, self.top
        axis, v = self._turn - 1, self._at[0]
        low, high = self.sides[axis] = self._outside(*self.sides[axis])
        first, last = ((end - self._center[axis]) * v for end in self._domain[axis])
        return first if math.isfinite(first) else low, last if math.isfinite(last) else high

    def _outside(self, low: float, high: float) -> tuple[float, float]:
        """The two sides along a ``u``, each moved out until the region does not reach it."""
        while low < 0.0 and self._inside(low):
            low *= GROWTH
        while high > 0.0 and self._inside(high):
            high *= GROWTH
        return low, high

    def _inside(self, there: float) -> bool:
        """Whether the walk's point, moved ``there`` along its line, is of the region."""
        at = [*self._at]
        at[self._turn] = there
        return self._holds(at[0], self._point(at[0], at[1:]))

    def _step(self) -> None:
        """Move along one coordinate, to a point of the line through the region. A try that is
        outside is where the next is at most: the region's part of the line is sooner found."""
        self._turn = (self._turn + 1) % len(self._at)
        low, high = self._line()
        here = self._at[self._turn]
        while True:
            there = high + self._uniform() * (low - high)
            if (self._turn or there > 0.0) and self._inside(there):
                self._at[self._turn] = there
                return
            low, high = (there, high) if there < here else (low, there)
