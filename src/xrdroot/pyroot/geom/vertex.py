"""``ROOT::Geom::Vertex_t``: a corner of a facet, three numbers with the arithmetic of a vector.

A ``TGeoTessellated`` is made of facets between them; it is indexed as three numbers are, so
whatever takes a point takes one.
"""

from __future__ import annotations

import math
import operator
from collections.abc import Callable
from typing import Any

__all__ = ["Geom", "Vertex_t"]


class Vertex_t:
    """``Vertex_t(x, y, z)``, or of one number for all three; nothing is the origin."""

    def __init__(self, x: Any = 0.0, y: Any = None, z: Any = None) -> None:
        if isinstance(x, Vertex_t):
            x, y, z = x.fVec
        #: The three numbers, by the name the class itself keeps them under.
        self.fVec: list[float] = [float(x if one is None else one) for one in (x, y, z)]

    def __getitem__(self, index: int) -> float:
        return self.fVec[int(index)]

    def __setitem__(self, index: int, value: float) -> None:
        self.fVec[int(index)] = float(value)

    def Set(self, x: Any, y: Any = None, z: Any = None) -> None:
        """``Set(x, y, z)``, or of one number for all three."""
        self.fVec = Vertex_t(x, y, z).fVec

    def x(self) -> float:
        return self.fVec[0]

    def y(self) -> float:
        return self.fVec[1]

    def z(self) -> float:
        return self.fVec[2]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Vertex_t) and self.fVec == other.fVec

    def __hash__(self) -> int:
        return hash(tuple(self.fVec))

    def _each(self, does: Callable[[float, float], float], other: Any) -> Vertex_t:
        """Number by number with another vertex, or every number with the one."""
        return Vertex_t(*map(does, self.fVec, Vertex_t(other).fVec))

    def __add__(self, other: Any) -> Vertex_t:
        return self._each(operator.add, other)

    def __sub__(self, other: Any) -> Vertex_t:
        return self._each(operator.sub, other)

    def __mul__(self, other: Any) -> Vertex_t:
        return self._each(operator.mul, other)

    def __truediv__(self, other: Any) -> Vertex_t:
        return self._each(operator.truediv, other)

    __rmul__ = __mul__

    def __neg__(self) -> Vertex_t:
        return self * -1.0

    @staticmethod
    def Dot(left: Vertex_t, right: Vertex_t) -> float:
        return sum(a * b for a, b in zip(left.fVec, right.fVec, strict=True))

    @staticmethod
    def Cross(left: Vertex_t, right: Vertex_t) -> Vertex_t:
        (a, b, c), (p, q, r) = left.fVec, right.fVec
        return Vertex_t(b * r - c * q, c * p - a * r, a * q - b * p)

    def Mag2(self) -> float:
        return Vertex_t.Dot(self, self)

    def Mag(self) -> float:
        return math.sqrt(self.Mag2())

    def Normalize(self) -> None:
        """``Normalize``: made one long, which it has to have a length for."""
        self.fVec = (self / self.Mag()).fVec


class Geom:
    """The namespace ``ROOT::Geom``."""

    Vertex_t = Vertex_t
