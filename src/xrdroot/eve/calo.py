"""A calorimeter's towers: where a cell is, and the box it is drawn as, its height its energy.

The barrel is a cylinder and the end caps are its two ends. A tower stands on the one its middle
points at, and the next slice of the same cell stands on top of it. On a plane across the beam
the cells of one angle about it are a wedge, and on one along it the cells of one angle to it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .algebra import Vector

__all__ = ["Cell", "Surface", "theta_of"]


def theta_of(eta: float) -> float:
    """The angle to the beam of a pseudorapidity."""
    forward = 2.0 * math.atan(math.exp(-abs(eta)))
    return math.pi - forward if eta < 0 else forward


def _eta_of(theta: float) -> float:
    """The pseudorapidity of an angle; that of an angle below zero is the other way's."""
    return math.copysign(1.0, theta) * -math.log(math.tan(abs(theta) / 2))


@dataclass(frozen=True)
class Cell:
    """One cell of one slice: what is in it, and the ranges of the two angles it covers."""

    tower: int
    slice: int
    value: float
    eta: tuple[float, float]
    phi: tuple[float, float]
    fraction: float = 1.0

    @property
    def middle(self) -> tuple[float, float]:
        """The two angles of its middle: along the beam as a pseudorapidity, and about it."""
        return (self.eta[0] + self.eta[1]) * 0.5, (self.phi[0] + self.phi[1]) * 0.5

    @property
    def theta(self) -> tuple[float, float]:
        """The range of the angle to the beam."""
        return theta_of(self.eta[1]), theta_of(self.eta[0])

    @property
    def upper(self) -> bool:
        """Is it on the upper half of a plane along the beam?"""
        phi = self.middle[1]
        return 0 < phi <= math.pi or phi < -math.pi

    def measured(self, transverse: bool) -> float:
        """Its energy across the beam, which is what it holds, or all its energy."""
        low, high = self.theta
        return self.value if transverse else abs(self.value / math.sin((low + high) * 0.5))


@dataclass
class Surface:
    """What towers stand on: the barrel's radius, and where its two ends are."""

    radius: float = -1.0
    forward: float = -1.0
    backward: float = -1.0

    def thetas(self) -> tuple[float, float]:
        """The angles to the beam where the barrel ends, the backward one below zero."""
        return math.atan(self.radius / self.forward), math.atan(self.radius / self.backward)

    def etas(self) -> tuple[float, float]:
        """The same as pseudorapidities: no number, where the backward end is ahead."""
        forward, backward = self.thetas()
        return _eta_of(forward), _eta_of(backward) if backward < 0 else math.nan

    def in_barrel(self, cell: Cell) -> bool:
        forward, backward = self.etas()
        eta = cell.middle[0]
        return 0 < eta < forward or backward < eta < 0

    def tower(self, cell: Cell, height: float, offset: float) -> tuple[list[Vector], float]:
        """The eight corners of a cell's tower on one ``offset`` high already, and how high
        the two are together."""
        return (self._barrel if self.in_barrel(cell) else self._end)(cell, height, offset)

    def _barrel(self, cell: Cell, height: float, offset: float) -> tuple[list[Vector], float]:
        low, high = cell.theta
        rise = height * math.sin(low)
        near = self.radius + offset
        first, last = cell.phi
        made = [(r * math.cos(phi), r * math.sin(phi), r / math.tan(theta))
                for r in (near, near + rise)
                for theta, phi in ((high, last), (high, first), (low, first),
                                   (low, last))]  # fmt: skip
        return made, offset + rise

    def _end(self, cell: Cell, height: float, offset: float) -> tuple[list[Vector], float]:
        low, high = cell.theta
        back = cell.eta[0] < 0
        near = self.backward - offset if back else self.forward + offset
        far = near + (-height if back else height)
        first, last = cell.phi
        made = [(z * math.tan(theta) * math.cos(phi), z * math.tan(theta) * math.sin(phi), z)
                for theta in (low, high)
                for z, phi in ((near, last), (near, first), (far, first), (far, last))]
        return made, offset + height

    def wedge(self, phi: tuple[float, float], height: float, offset: float) -> list[Vector]:
        """The four corners of the cells of one range of the angle about the beam."""
        near = self.radius + offset
        first, last = phi
        return [(r * math.cos(p), r * math.sin(p), 0.0)
                for r, p in ((near, first), (near + height, first), (near + height, last),
                             (near, last))]  # fmt: skip

    def slab(self, cell: Cell, upper: bool, height: float, offset: float) -> list[Vector]:
        """The four corners of the cells of one range of the angle to the beam, on one side."""
        low, high = cell.theta
        middle = 0.5 * (low + high)
        forward, backward = self.etas()
        if backward < cell.eta[0] and cell.eta[1] < forward:  # all of it, not only its middle
            near = self.radius / abs(math.sin(middle)) + offset
        else:
            end = self.forward if math.cos(low) > 0 else self.backward
            near = abs(end / math.cos(middle)) + offset
        side = 1.0 if upper else -1.0
        ends = (low, high) if upper else (high, low)
        return [(0.0, side * abs(r * math.sin(t)), r * math.cos(t))
                for r, t in ((near, ends[0]), (near + height, ends[0]), (near + height, ends[1]),
                             (near, ends[1]))]  # fmt: skip
