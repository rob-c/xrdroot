"""Projections on a plane: along the beam, across it, or along an axis, and the fish-eye of them.

A projection first brings a point to the plane, then pulls it about there: scale factors for
ranges of a coordinate, so that a tracker is not a dot in a muon system, and a distortion that
shrinks what is far from the centre. A point comes out as the plane's two coordinates, with the
depth of the element it is of as the third, by which one element is drawn over another.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from .algebra import Vector, added, length, minus, times

__all__ = ["EPS", "KINDS", "Projection", "Scale"]

#: How near two projected points are to be one point.
EPS = 0.005


@dataclass
class Scale:
    """A range of a coordinate drawn by another factor: where it starts and ends, where it
    starts when drawn, and the factor."""

    low: float
    high: float
    offset: float
    factor: float


def _signed(size: float, sign: float) -> float:
    """``size`` with the sign of ``sign``, where a negative zero counts as zero."""
    return -size if sign < 0 else size


#: How each kind brings a point to the plane.
KINDS: dict[str, Callable[[Vector], tuple[float, float]]] = {
    "RhoZ": lambda v: (v[2], _signed(math.hypot(v[0], v[1]), v[1])),
    "RPhi": lambda v: (v[0], v[1]),
    "XZ": lambda v: (v[0], v[2]),
    "YZ": lambda v: (v[1], v[2]),
    "ZX": lambda v: (v[2], v[0]),
    "ZY": lambda v: (v[2], v[1]),
}
#: The kinds that bring a point to the plane first and draw it larger or smaller after.
STEPPED = ("RhoZ", "RPhi")


@dataclass
class Projection:
    """A projection of one of the ``KINDS``, or ``"3D"``, which leaves a point where it is."""

    kind: str
    center: Vector = (0.0, 0.0, 0.0)
    displaced: bool = False
    prescaled: bool = False
    distortion: float = 0.0
    fix_r: float = 300.0
    fix_z: float = 400.0
    past_r: float = 0.0
    past_z: float = 0.0
    scales: tuple[list[Scale], list[Scale], list[Scale]] = field(
        default_factory=lambda: ([], [], []))  # fmt: skip

    @property
    def split(self) -> bool:
        """Does the plane have two halves with nothing between them, above and below the beam?"""
        return self.kind == "RhoZ"

    def project(self, point: Vector, depth: float = 0.0) -> Vector:
        """Where ``point`` is drawn."""
        if self.kind == "3D":
            x, y, z = minus(point, self.center)
            return (self.scaled(0, x), self.scaled(1, y), self.scaled(2, z))
        x, y, _ = self.distort(self.flat(point))
        return x, y, depth

    def scaled(self, axis: int, value: float) -> float:
        """A coordinate after the factors of its ranges, where those are used."""
        return self.prescale(axis, value) if self.prescaled else value

    def flat(self, point: Vector) -> Vector:
        """``point`` brought to the plane, nothing drawn larger or smaller yet but on one that
        is seen along an axis, where ROOT does all of it in one step."""
        if self.kind == "3D":
            return point
        if self.displaced:
            point = minus(point, self.center)
        a, b = KINDS[self.kind](point)
        return (a, b, 0.0) if self.kind in STEPPED else (*self._round(a, b), 0.0)

    def distort(self, flat: Vector, depth: float = 0.0) -> Vector:
        """A point of the plane where the scales and the distortion draw it; where they have,
        it is left as it is, at no depth."""
        if self.kind not in STEPPED:
            return flat
        a, b = (self._sides if self.split else self._round)(flat[0], flat[1])
        return a, b, depth

    def _middle(self) -> tuple[float, float]:
        """The centre the distortion is about, on the plane."""
        return (0.0, 0.0) if self.displaced else KINDS[self.kind](self.center)

    def _sides(self, a: float, b: float) -> tuple[float, float]:
        """Along the beam and away from it, each pulled on its own."""
        a, b = self.scaled(1, a), self.scaled(0, b)
        x, y = self._middle()
        return x + self._pull(a - x, True), y + self._pull(b - y, False)

    def _round(self, x: float, y: float) -> tuple[float, float]:
        """About the centre, the same in every direction."""
        if self.prescaled:
            r, phi = math.hypot(x, y), math.atan2(y, x)
            r, phi = self.prescale(0, r), self.prescale(1, phi)
            x, y = r * math.cos(phi), r * math.sin(phi)
        cx, cy = self._middle()
        r = math.hypot(x - cx, y - cy)
        if r == 0:
            return x, y
        factor = self._pull(r, False) / r
        return cx + (x - cx) * factor, cy + (y - cy) * factor

    def _pull(self, value: float, along_z: bool) -> float:
        """The distortion along one axis: none at the radius that is fixed, and past it a
        plain factor."""
        fixed, past = (self.fix_z, self.past_z) if along_z else (self.fix_r, self.past_r)
        scale = 1.0 + fixed * self.distortion
        if abs(value) > fixed:
            beyond = abs(value) - fixed
            return math.copysign(fixed + beyond * 10.0**past / scale, value)
        return value * scale / (1.0 + abs(value) * self.distortion)

    def prescale(self, axis: int, value: float) -> float:
        """``value`` of the axis after the factor of the range it is in."""
        size = abs(value)
        for part in self.scales[axis]:
            if size <= part.high:
                return math.copysign(part.offset + (size - part.low) * part.factor, value)
        return value

    def add_scale(self, axis: int, start: float, factor: float) -> None:
        """Draw the coordinate from ``start`` on ``factor`` times as large."""
        if not 0 <= axis <= 2:
            raise ValueError("coordinate out of range.")
        parts = self.scales[axis]
        if not parts and start:
            parts.append(Scale(0.0, start, 0.0, 1.0))
        offset = 0.0
        if parts:
            last = parts[-1]
            if start <= last.low:
                raise ValueError("minimum value not larger than previous one.")
            last.high = start
            offset = last.offset + (last.high - last.low) * last.factor
        parts.append(Scale(start, math.inf, offset, factor))

    def change_scale(self, axis: int, entry: int, factor: float) -> None:
        """Give one range another factor, and move the ranges after it along."""
        if not 0 <= axis <= 2:
            raise ValueError("coordinate out of range.")
        parts = self.scales[axis]
        if not 0 <= entry < len(parts):
            raise ValueError("entry out of range.")
        parts[entry].factor = factor
        for before, part in zip(parts[entry:], parts[entry + 1:], strict=False):
            part.offset = before.offset + (before.high - before.low) * before.factor

    def accepts(self, a: Vector, b: Vector, near: float = 0.0) -> bool:
        """May the two projected points be joined, or are they on two sides of the beam, and
        neither as ``near`` to it as to be taken for a point on it?"""
        middle = self._middle()[1]
        above, below = a[1] - middle, b[1] - middle
        return not self.split or above * below >= 0 or min(abs(above), abs(below)) < near

    def bisect(self, left: Vector, right: Vector) -> tuple[Vector, Vector]:
        """Between two points that are not to be joined, the two nearest places, one on each
        side, where a line from one to the other is to be cut."""
        middle = length(times(added(left, right), 0.5))
        apart = length(minus(left, right))
        ratio = 1e12 * apart * apart / (middle * middle) if middle else 1e36
        for _ in range(math.ceil(math.log2(ratio) / 2) if ratio > 1 else 0):
            half = times(added(left, right), 0.5)
            there = self.project(half)
            if there[1] == self._middle()[1]:
                return half, half
            if self.accepts(self.project(left), there):
                left = half
            else:
                right = half
        return left, right
