"""GenVector's boosts and its rotations of space and time, the classes of sixteen numbers.

A ``Boost`` keeps the ten that a symmetric matrix has, ``BoostX``, ``BoostY`` and ``BoostZ`` a
speed and its gamma, and ``LorentzRotation`` all sixteen; the arithmetic is
:mod:`pymaths.rotations`.
"""

from __future__ import annotations

import math
from typing import Any

from pymaths import rotations as by

from ..genvector import LorentzVector, PxPyPzEVector, XYZVector, _Vector
from .components import Held, is_number, referred, rows_written, three_of, written
from .oddments import throw
from .turns import Turn

__all__ = ["Boost", "BoostX", "BoostY", "BoostZ", "LorentzRotation"]


class SpaceTime(Held):
    """What moves a four-vector: ``b * v`` and ``b(v)``, in the coordinates ``v`` is kept in."""

    def __init__(self, *args: Any) -> None:
        self._identity()
        if len(args) == 1 and isinstance(args[0], Held):
            self._become(args[0])
        elif args:
            self.SetComponents(*args)

    def _identity(self) -> None:
        raise NotImplementedError

    def _sixteen(self) -> by.Lorentz:
        raise NotImplementedError

    def GetLorentzRotation(self, *dest: Any) -> Any:
        """``GetLorentzRotation(r)``: the sixteen numbers, into an array."""
        return written(dest, self._sixteen())

    def _moved(self, v: by.Four) -> by.Four:
        return by.turn_lorentz(self._sixteen(), v)

    def __call__(self, v: Any) -> Any:
        if isinstance(v, LorentzVector):
            return v._made(self._moved(v._cartesian()))
        if isinstance(v, _Vector) or not hasattr(v, "T"):
            raise TypeError(f"{self.WHAT} moves a four-vector, which a {type(v).__name__} is not")
        return type(v)(*self._moved((*three_of(v), float(v.T()))))

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Held):
            return NotImplemented
        return self(other)


class Boost(SpaceTime):
    """``Boost``: by a velocity in any direction."""

    COUNT = 3
    WHAT = "a boost"

    def _identity(self) -> None:
        self._b = by.AT_REST

    def _numbers(self) -> tuple[float, ...]:
        return by.boost_velocity(self._b)

    def _take(self, values: Any) -> None:
        made = by.boost_numbers(values)
        if made is None:
            throw("Beta Vector supplied to set Boost represents speed >= c")
        else:
            self._b = made

    def _become(self, other: Any) -> None:
        if isinstance(other, AxialBoost):
            self._take(three_of(other.BetaVector()))
        else:
            super()._become(other)

    def SetComponents(self, *values: Any) -> None:
        """``SetComponents(x, y, z)``, or the velocity as a vector, or where its three are."""
        if len(values) == 1 and hasattr(values[0], "X"):
            values = three_of(values[0])
        super().SetComponents(*values)

    def BetaVector(self) -> Any:
        """``BetaVector()``: the velocity."""
        return XYZVector(*self._numbers())

    def Rectify(self) -> None:
        """``Rectify()``: the boost by the velocity the numbers have drifted to."""
        if self._b[9] <= 0:
            throw("Attempt to rectify a boost with non-positive gamma")
        else:
            self._take(by.rectified_velocity(self._b))

    def Invert(self) -> None:
        self._b = by.invert_boost(self._b)

    def _sixteen(self) -> by.Lorentz:
        return by.boost_matrix(self._b)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Boost) and self._b == other._b

    def __hash__(self) -> int:
        return hash(self._b)

    def cxx_write(self, stream: Any) -> None:
        """The triangle on and over the diagonal, with tabs where the rest of it would be."""
        m = self._sixteen()
        shown = [m[at] if at % 4 >= at // 4 else "\t" for at in range(16)]
        rows_written(stream, tuple(shown), 4)


class AxialBoost(SpaceTime):
    """A boost along one axis: its speed and its gamma."""

    AXIS = 0
    COUNT = 1
    WHAT = "a boost along one axis"

    def _identity(self) -> None:
        self._beta, self._gamma = 0.0, 1.0

    def _numbers(self) -> tuple[float, ...]:
        return (self._beta,)

    def _take(self, values: tuple[float, ...]) -> None:
        gamma = by.gamma_of(values[0])
        if gamma is None:
            throw(f"Beta Vector supplied to set {type(self).__name__} represents speed >= c")
        else:
            self._beta, self._gamma = values[0], gamma

    def Beta(self) -> float:
        return self._beta

    def Gamma(self) -> float:
        return self._gamma

    def SetBeta(self, beta: float) -> None:
        self._take((float(beta),))

    def BetaVector(self) -> Any:
        return XYZVector(*(self._beta if at == self.AXIS else 0.0 for at in range(3)))

    def Rectify(self) -> None:
        """``Rectify()``: nothing, for a speed under light's, which is all it can be given."""

    def Invert(self) -> None:
        self._beta = -self._beta

    def _sixteen(self) -> by.Lorentz:
        m = [1.0 if at % 5 == 0 else 0.0 for at in range(16)]
        m[5 * self.AXIS] = m[15] = self._gamma
        m[4 * self.AXIS + 3] = m[12 + self.AXIS] = self._gamma * self._beta
        return tuple(m)

    def _moved(self, v: by.Four) -> by.Four:
        return by.boost_along(self.AXIS, self._beta, self._gamma, v)

    def cxx_write(self, stream: Any) -> None:
        stream << f" {type(self).__name__}( beta: " << self._beta << ", gamma: " << self._gamma
        stream << " ) "


class BoostX(AxialBoost):
    """``BoostX``: a boost along x."""

    AXIS = 0


class BoostY(AxialBoost):
    """``BoostY``: a boost along y."""

    AXIS = 1


class BoostZ(AxialBoost):
    """``BoostZ``: a boost along z."""

    AXIS = 2


class LorentzRotation(SpaceTime):
    """``LorentzRotation``: sixteen numbers, a row after another, time last."""

    COUNT = 16
    WHAT = "a Lorentz rotation"

    def _identity(self) -> None:
        self._m = by.boost_matrix(by.AT_REST)

    def _numbers(self) -> tuple[float, ...]:
        return self._m

    def _take(self, values: tuple[float, ...]) -> None:
        self._m = values

    def _become(self, other: Any) -> None:
        if isinstance(other, Turn):
            self._m = by.lorentz_from_matrix(other._matrix())
        elif isinstance(other, SpaceTime):
            self._m = other._sixteen()
        else:
            super()._become(other)

    def _sixteen(self) -> by.Lorentz:
        return self._m

    def SetComponents(self, *values: Any) -> None:
        """The sixteen numbers; or four four-vectors, the axes moved, which are the columns; or
        a matrix, as the constructor takes one."""
        if len(values) == 4 and not is_number(values[0]):
            columns = [(*three_of(value), float(value.T())) for value in values]
            self._m = tuple(column[row] for row in range(4) for column in columns)
            self.Rectify()
        elif len(values) == 1 and callable(values[0]):
            self.SetRotationMatrix(values[0])
        else:
            super().SetComponents(*values)

    def GetComponents(self, *dest: Any) -> Any:
        if len(dest) != 4:
            return super().GetComponents(*dest)
        for at, axis in enumerate(dest):
            referred(axis)._assign(PxPyPzEVector(*self._m[at::4]))
        return None

    def SetRotationMatrix(self, m: Any) -> None:
        """``SetRotationMatrix(m)``: from a matrix that ``m(i, j)`` reads."""
        self._m = tuple(float(m(row, column)) for row in range(4) for column in range(4))

    def GetRotationMatrix(self, m: Any) -> None:
        """``GetRotationMatrix(m)``: into a matrix."""
        for at, value in enumerate(self._m):
            m[at // 4, at % 4] = value

    def Rectify(self) -> None:
        """``Rectify()``: nothing. ROOT works out the rows that are apart from one another and
        then does not keep them, so all there is to see of it is what it throws, if it is let:
        that the numbers are no Lorentz rotation's."""
        fault = _rectifying_fault(self._m)
        if fault:
            throw(f"LorentzRotation:Rectify(): {fault} - cannot rectify")

    def Invert(self) -> None:
        self._m = by.invert_lorentz(self._m)

    def __mul__(self, other: Any) -> Any:
        if not isinstance(other, (SpaceTime, Turn)):
            return super().__mul__(other)
        made = LorentzRotation()
        made._m = by.multiply_lorentz(self._m, LorentzRotation(other)._m)
        return made

    def cxx_write(self, stream: Any) -> None:
        rows_written(stream, self._m, 4)


def _rectifying_fault(m: by.Lorentz) -> str:
    """Which of the rows, taken apart from the ones after it, is not of the length it has to be."""
    if m[15] <= 0:
        return "Non-positive TT component"
    rows = [m[12:]]
    if _length(rows[0]) <= 0:
        return "Non-timelike time row"
    for name, at in (("Z", 8), ("Y", 4), ("X", 0)):
        row = m[at : at + 4]
        for other in rows:
            share = _minkowski(row, other) / _length(other)
            row = tuple(a - share * b for a, b in zip(row, other, strict=True))
        if _length(row) >= 0:
            return f"Non-spacelike {name} row projection"
        rows.append(row)
    return ""


def _minkowski(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return a[3] * b[3] - math.fsum(a[at] * b[at] for at in range(3))


def _length(a: tuple[float, ...]) -> float:
    return _minkowski(a, a)
