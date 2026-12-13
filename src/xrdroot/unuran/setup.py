"""What the methods' set-ups share: their refusal, where to start, and looking a part up."""

from __future__ import annotations

import bisect
import itertools
import math
from collections.abc import Callable, Sequence

__all__ = [
    "LEAST",
    "Density",
    "SetupError",
    "Uniform",
    "derivative_of",
    "picked",
    "starts",
    "summed",
]

#: A density: any non-negative function, its integral left open.
Density = Callable[[float], float]
#: A source of uniform numbers between nought and one.
Uniform = Callable[[], float]

#: The least density a set-up draws a tangent at: below it the powers of it are no numbers.
LEAST = 1e-150

#: How many points a set-up begins with.
BEGINNING = 30


class SetupError(ValueError):
    """A distribution that the method asked for cannot make numbers of."""


def starts(domain: tuple[float, float], center: float) -> list[float]:
    """The points a set-up begins with: evenly spread angles seen from above the center, so
    that there are many near it and some however far out, the ends of the domain apart."""
    angles = (math.pi * (i / (BEGINNING + 1) - 0.5) for i in range(1, BEGINNING + 1))
    points = {center + math.tan(angle) for angle in angles}
    low, high = domain
    if math.isfinite(low) and math.isfinite(high):  # a domain much wider or narrower than one
        points |= {low + (high - low) * i / (BEGINNING + 1) for i in range(1, BEGINNING + 1)}
    return sorted(x for x in points if low < x < high)


def derivative_of(density: Density) -> Density:
    """A density's slope, by central differences of fourth order."""

    def slope(x: float) -> float:
        h = 1e-4 * max(1.0, abs(x))
        near = density(x + h) - density(x - h)
        far = density(x + 2 * h) - density(x - 2 * h)
        return (8.0 * near - far) / (12.0 * h)

    return slope


def summed(areas: Sequence[float]) -> list[float]:
    """The running sums of the parts' areas, which :func:`picked` looks a number up in."""
    return list(itertools.accumulate(areas))


def picked(sums: Sequence[float], at: float) -> tuple[int, float]:
    """The part a number between nought and the whole area falls in, and how far into it."""
    part = min(bisect.bisect_right(sums, at), len(sums) - 1)
    return part, at - (sums[part - 1] if part else 0.0)
