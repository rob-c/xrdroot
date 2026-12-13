"""One step of a charged particle through a field that changes: the Runge-Kutta rule of Nystroem
that GEANT follows particles with.

The step asked for is made of as many shorter ones as it takes for the two middle estimates of
how the direction bends to agree with the two outer ones. Where that cannot be had, the whole
step is made along the helix of the last field met.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from .algebra import Vector, added, crossed, dot, length, times

__all__ = ["CURVATURE", "Flight"]

#: The curvature of one unit of charge and momentum in one of field, as GEANT rounds it.
CURVATURE = 2.9979251e-3
#: How well the estimates of the bend agree before a part of the step is taken, and how well
#: before the next part is twice as long.
AGREED, TOO_WELL = 1e-3, 1e-3 / 32
#: The shortest part a step is cut to for that, how often one is halved, and how many there are.
SHORTEST, HALVINGS, PARTS = 1e-4, 12, 500
#: The square of the angle no part may turn by: half a turn, as GEANT rounds it.
HALF_TURN_SQUARED = 9.86960440109
#: The part of a step that is as good as none.
DONE = 1e-5


def _size(v: Vector) -> float:
    return abs(v[0]) + abs(v[1]) + abs(v[2])


@dataclass
class Flight:
    """A particle on the way: where it is, the way it goes, the field it last met, how strongly
    a field bends it, and by how much it has turned."""

    magnet: Callable[[Vector], Vector]
    place: Vector
    way: Vector
    field: Vector
    bend: float
    turned: float = 0.0

    def _bent(self, way: Vector, h: float) -> Vector:
        return times(crossed(self.field, way), self.bend * h / 2)

    def _met(self, moved: Vector) -> None:
        """Ask for the field where the particle would be, moved so far."""
        self.field = self.magnet(added(self.place, moved))

    def _part(self, h: float) -> float | None:
        """Make a part of a step, of length ``h``: how well it was known, or nothing when it is
        too long to be trusted. The field then stays the last one asked for."""
        first = self._bent(self.way, h)
        if dot(first, first) > HALF_TURN_SQUARED:
            raise ArithmeticError("a part of the step turns by more than half a turn")
        moved = added(times(self.way, h / 2), times(first, h / 4))
        if _size(moved) > h:
            return None
        self._met(moved)
        second = self._bent(added(self.way, first), h)
        third = self._bent(added(self.way, second), h)
        moved = times(added(self.way, third), h)
        if _size(moved) > 2 * h:
            return None
        self._met(moved)
        fourth = self._bent(added(self.way, times(third, 2.0)), h)
        return self._taken(h, (first, second, third, fourth))

    def _taken(self, h: float, bends: tuple[Vector, Vector, Vector, Vector]) -> float | None:
        first, second, third, fourth = bends
        outer, middle = added(first, fourth), added(second, third)
        apart = _size(added(outer, times(middle, -1.0)))
        if apart > AGREED and h > SHORTEST:
            return None
        drift = added(self.way, times(added(first, middle), 1 / 3))
        way = added(self.way, times(added(outer, times(middle, 2.0)), 1 / 3))
        self.place = added(self.place, times(drift, h))
        self.way = times(way, 1 / length(way))
        return apart

    def _parts(self, step: float) -> None:
        """Make a step of as many parts as it takes."""
        h, gone, halved, parts = step, 0.0, 0, 0
        while step - gone >= DONE * step:
            h = min(h, step - gone)
            apart = self._part(h)
            if apart is None:
                halved, h = halved + 1, h / 2
            else:
                halved, parts, gone = 0, parts + 1, gone + h
                h = 2 * h if apart < TOO_WELL else h
            if halved > HALVINGS or parts > PARTS:
                raise ArithmeticError("the step takes too many parts")

    def step(self, step: float) -> None:
        """Go ``step`` further on."""
        start = replace(self)
        try:
            self._parts(step)
        except ArithmeticError:
            self.place, self.way = start.place, start.way
            self._along_helix(step)
        else:
            self.turned += math.acos(min(1.0, dot(self.way, start.way)))

    def _along_helix(self, step: float) -> None:
        """Make the whole step along the helix of one field."""
        strength, way = length(self.field), self.way
        along, angle = times(self.field, 1 / strength), strength * self.bend * step
        around, lengthwise = crossed(along, way), dot(along, way)
        sine, fall = math.sin(angle), 2 * math.sin(angle / 2) ** 2
        moved = added(times(way, sine), times(around, fall))
        moved = added(moved, times(along, (angle - sine) * lengthwise))
        turned = added(times(way, -fall), times(around, sine))
        self.place = added(self.place, times(moved, step / angle))
        self.way = added(added(way, turned), times(along, fall * lengthwise))
        self.turned += angle
