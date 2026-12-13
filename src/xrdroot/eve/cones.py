"""A jet as a cone: from where it starts to the cylinder of the calorimeter it ends on."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .algebra import Vector, length, times

__all__ = ["Cone", "polar"]


def polar(v: Vector) -> float:
    """The angle of ``v`` from the z axis; zero for a vector of no length."""
    return math.atan2(math.hypot(v[0], v[1]), v[2]) if length(v) else 0.0


@dataclass
class Cone:
    """An elliptic cone about a direction in pseudorapidity and azimuth, reaching to a cylinder
    of ``radius`` and half-length ``depth`` - or, with no ``depth``, to a sphere."""

    eta: float = 0.0
    phi: float = 0.0
    half_eta: float = 0.0
    half_phi: float = 0.0
    radius: float = 0.0
    depth: float = 0.0
    round: bool = False

    @property
    def corner(self) -> float:
        """The angle from z of the edge where the cylinder's side meets its end."""
        return math.atan2(self.radius, self.depth)

    @property
    def unlimited(self) -> bool:
        """Was the cone given nothing to reach to?"""
        return self.radius == 0 and self.depth == 0

    def at(self, eta: float, phi: float) -> Vector:
        """Where the direction given meets what the cone reaches to."""
        flat = 1.0 / math.cosh(eta)
        v = (math.cos(phi) * flat, math.sin(phi) * flat, math.tanh(eta))
        return times(v, self._reach(v))

    def _reach(self, v: Vector) -> float:
        if self.round:
            return self.radius
        theta = polar(v)
        if self.corner <= theta <= math.pi - self.corner:
            return self.radius / math.hypot(v[0], v[1])
        return self.depth / abs(v[2])

    def rim(self, parts: int) -> list[Vector]:
        """The end of the cone, as ``parts`` points round it."""
        turns = (2 * math.pi * i / parts for i in range(parts))
        return [self.at(self.eta + self.half_eta * math.cos(a),
                        self.phi + self.half_phi * math.sin(a)) for a in turns]  # fmt: skip

    def across(self) -> list[Vector]:
        """The two sides of the cone seen along the beam."""
        return [self.at(self.eta, self.phi + side * self.half_phi) for side in (-1, 1)]

    def along(self) -> list[Vector]:
        """The two sides of the cone seen across the beam, with the cylinder's edge between
        them where the cone has it inside; the other way round for a cone below the beam."""
        first = self.at(self.eta + self.half_eta, self.phi)
        last = self.at(self.eta - self.half_eta, self.phi)
        low, high = polar(first), polar(last)
        edges: list[Vector] = []
        for theta, z in ((self.corner, self.depth), (math.pi - self.corner, -self.depth)):
            if not self.round and low < theta < high:
                edges.insert(0, (0.0, math.copysign(self.radius, first[1]), z))
        return [first, *edges, last][:: -1 if first[1] < 0 else 1]
