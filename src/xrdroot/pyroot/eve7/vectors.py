"""``REveVector`` and its kin: two, three or four numbers, of single or double precision."""

from __future__ import annotations

import math
from typing import Any

from ...eve.algebra import crossed, single
from ..core import messages
from .base import Rooted

__all__ = ["REveVector", "REveVector2", "REveVector2D", "REveVector2F", "REveVector4",
           "REveVector4D", "REveVector4F", "REveVectorD", "REveVectorF", "triple"]  # fmt: skip


def triple(*given: Any) -> tuple[float, float, float]:
    """Three numbers however a macro gives them: one by one, an array, or a vector."""
    if len(given) == 1:
        one = given[0]
        given = (one.X(), one.Y(), one.Z()) if hasattr(one, "X") else (one[0], one[1], one[2])
    x, y, z = given
    return float(x), float(y), float(z)


class _Numbers(Rooted):
    """The arithmetic of a few numbers, each rounded to the precision they are kept in."""

    _MEMBERS: tuple[str, ...] = ()

    @staticmethod
    def _kept(value: Any) -> float:
        return single(float(value))

    def _numbers(self) -> list[float]:
        return [self.__dict__[name] for name in self._MEMBERS]

    def _take(self, values: Any) -> None:
        for name, value in zip(self._MEMBERS, values, strict=False):
            self.__dict__[name] = self._kept(value)

    def __setattr__(self, name: str, value: Any) -> None:
        self.__dict__[name] = self._kept(value) if name in self._MEMBERS else value

    def __getitem__(self, index: int) -> float:
        return self._numbers()[index]

    def __setitem__(self, index: int, value: Any) -> None:
        setattr(self, self._MEMBERS[index], value)

    def __len__(self) -> int:
        return len(self._MEMBERS)

    def Arr(self) -> Any:
        return self

    def _assign(self, other: Any) -> None:
        self._take(other._numbers())

    def _made(self, values: Any) -> Any:
        made = type(self)()
        made._take(values)
        return made

    def __add__(self, other: Any) -> Any:
        return self._made(a + b for a, b in zip(self, other, strict=False))

    def __sub__(self, other: Any) -> Any:
        return self._made(a - b for a, b in zip(self, other, strict=False))

    def __mul__(self, factor: Any) -> Any:
        return self._made(a * float(factor) for a in self)

    __rmul__ = __mul__

    def __iadd__(self, other: Any) -> Any:
        self._take((self + other)._numbers())
        return self

    def __isub__(self, other: Any) -> Any:
        self._take((self - other)._numbers())
        return self

    def __imul__(self, factor: Any) -> Any:
        self._take((self * factor)._numbers())
        return self

    def Mag2(self) -> float:
        return self._kept(sum(x * x for x in self._numbers()[:3]))

    def Mag(self) -> float:
        return self._kept(math.hypot(*self._numbers()[:3]))

    def SquareDistance(self, other: Any) -> float:
        return float((self - other).Mag2())

    def Distance(self, other: Any) -> float:
        return float((self - other).Mag())

    def Normalize(self, length: Any = 1) -> float:
        """``Normalize``: make it ``length`` long; how long it was."""
        size = self.Mag()
        if size:
            self *= float(length) / size
        return size

    def Sub(self, a: Any, b: Any) -> Any:
        self._take(x - y for x, y in zip(a, b, strict=False))
        return self

    def Mult(self, a: Any, factor: Any) -> Any:
        self._take(x * float(factor) for x in a)
        return self

    def __iter__(self) -> Any:
        return iter(self._numbers())

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(f'{x:g}' for x in self)})"


class REveVector(_Numbers):
    """``REveVector``: three single-precision numbers."""

    _MEMBERS: tuple[str, ...] = ("fX", "fY", "fZ")

    def __init__(self, *given: Any) -> None:
        self._take(triple(*given) if given else (0, 0, 0))

    def Set(self, *given: Any) -> None:
        self._take(triple(*given))

    def Dump(self) -> None:
        print(f"({self[0]:f}, {self[1]:f}, {self[2]:f})")

    def NegateXYZ(self) -> None:
        self *= -1

    def Perp2(self) -> float:
        return self._kept(self[0] ** 2 + self[1] ** 2)

    def Perp(self) -> float:
        return self._kept(math.hypot(self[0], self[1]))

    R = Perp

    def Phi(self) -> float:
        return self._kept(math.atan2(self[1], self[0])) if self[0] or self[1] else 0.0

    def Theta(self) -> float:
        return 0.0 if self.IsZero() else self._kept(math.atan2(self.Perp(), self[2]))

    def CosTheta(self) -> float:
        return self._kept(self[2] / self.Mag()) if self.Mag() else 1.0

    def Eta(self) -> float:
        """``Eta``: the pseudorapidity - along the beam, where there is none, zero after a word."""
        cosine = self.CosTheta()
        if cosine * cosine < 1:
            return self._kept(-0.5 * math.log((1 - cosine) / (1 + cosine)))
        messages.Warning("Eta", "transverse momentum = 0, returning +/- 1e10")
        return math.copysign(1e10, self[2])

    def Dot(self, other: Any) -> float:
        return self._kept(sum(a * b for a, b in zip(triple(self), triple(other), strict=True)))

    def Cross(self, other: Any) -> Any:
        return self._made(crossed(triple(self), triple(other)))

    def Orthogonal(self) -> Any:
        """``Orthogonal``: one across it, in the plane of its two largest numbers or so."""
        x, y, z = triple(self)
        if abs(x) < abs(y):
            return self._made((0, z, -y) if abs(x) < abs(z) else (y, -x, 0))
        return self._made((-z, 0, x) if abs(y) < abs(z) else (y, -x, 0))

    def OrthoNormBase(self, first: Any, second: Any) -> None:
        """``OrthoNormBase``: two of length one across it and each other."""
        first.Set(self.Orthogonal())
        second.Set(self.Cross(first))
        first.Normalize()
        second.Normalize()

    def IsZero(self) -> bool:
        return not any(triple(self))


REveVectorF = REveVector


class REveVectorD(REveVector):
    """``REveVectorD``: three double-precision numbers."""

    @staticmethod
    def _kept(value: Any) -> float:
        return float(value)


class REveVector4(REveVector):
    """``REveVector4``: a place and how far along a path it is."""

    _MEMBERS = (*REveVector._MEMBERS, "fT")

    def __init__(self, *given: Any) -> None:
        place, time = given, 0.0
        if len(given) in (2, 4):
            place, time = given[:-1], given[-1]
        elif given and hasattr(given[0], "fT"):
            time = given[0].fT
        super().__init__(*place)
        self.fT = time


REveVector4F = REveVector4


class REveVector4D(REveVector4):
    """``REveVector4D``: the same, of double precision."""

    @staticmethod
    def _kept(value: Any) -> float:
        return float(value)


class REveVector2(_Numbers):
    """``REveVector2``: a point of a plane."""

    _MEMBERS = ("fX", "fY")

    def __init__(self, *given: Any) -> None:
        self._take((0, 0))
        if given:
            self.Set(*given)

    def Set(self, *given: Any) -> None:
        self._take(given if len(given) == 2 else (given[0][0], given[0][1]))

    def NegateXY(self) -> None:
        self *= -1

    def Phi(self) -> float:
        return self._kept(math.atan2(self[1], self[0]))

    def Cross(self, other: Any) -> float:
        return self._kept(self[0] * other[1] - self[1] * other[0])

    def Dot(self, other: Any) -> float:
        return self._kept(self[0] * other[0] + self[1] * other[1])


REveVector2F = REveVector2


class REveVector2D(REveVector2):
    """``REveVector2D``: the same, of double precision."""

    @staticmethod
    def _kept(value: Any) -> float:
        return float(value)
