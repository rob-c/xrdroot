"""GenVector's rotations of space, each kept in numbers of its own.

``Rotation3D`` holds nine, ``Quaternion`` four, ``AxisAngle`` an axis and an angle,
``EulerAngles`` and ``RotationZYX`` three angles, and ``RotationX``, ``RotationY`` and
``RotationZ`` one. Which one a product is worked out in, and what is converted to what on the
way, is ROOT's own choice for each pair, since the last digits - and, at half a turn, the way
round - are that choice's. The arithmetic is :mod:`pymaths.rotations`.
"""

from __future__ import annotations

import math
from typing import Any

from pymaths import rotations as by
from pymaths.sincos import sincos

from ..genvector import XYZVector, _Vector
from .components import (
    Held,
    is_number,
    moved_vector,
    referred,
    rows_written,
    taken,
    three_of,
    written,
)
from .oddments import throw

__all__ = [
    "AxisAngle", "Distance", "EulerAngles", "Quaternion", "Rotation3D", "RotationX", "RotationY",
    "RotationZ", "RotationZYX",
]  # fmt: skip


class Turn(Held):
    """A rotation: built from another, multiplied by another, and turning a vector."""

    WHAT = "a rotation"

    def __init__(self, *args: Any) -> None:
        self._identity()
        if len(args) == 1 and isinstance(args[0], Turn):
            self._become(args[0])
        elif args:
            self.SetComponents(*args)

    def _identity(self) -> None:
        raise NotImplementedError

    def _become(self, other: Any) -> None:
        if not isinstance(other, Turn):
            super()._become(other)
        self._convert(other)

    def _convert(self, other: Turn) -> None:
        """Take the numbers of another rotation, in the form this one keeps them."""
        raise NotImplementedError

    def _matrix(self) -> by.Matrix:
        raise NotImplementedError

    def _quaternion(self) -> by.Four:
        return by.quaternion_from_matrix(self._matrix())

    def _axis_angle(self) -> tuple[by.Three, float]:
        return by.axis_angle_from_matrix(self._matrix())

    def _euler(self) -> by.Three:
        return by.euler_from_matrix(self._matrix())

    def _zyx(self) -> by.Three:
        return by.zyx_from_matrix(self._matrix())

    def _turn(self, v: by.Three) -> by.Three:
        return by.turn(self._matrix(), v)

    def _times(self, other: Any) -> Any:
        raise NotImplementedError

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Turn):
            return self._times(other)
        if isinstance(other, Held):
            return NotImplemented
        return self(other)

    def __call__(self, v: Any) -> Any:
        return moved_vector(v, self._turn)


class Rotation3D(Turn):
    """``Rotation3D``: the nine components, a row after another."""

    COUNT = 9

    def _identity(self) -> None:
        self._m = by.IDENTITY

    def _numbers(self) -> tuple[float, ...]:
        return self._m

    def _take(self, values: Any) -> None:
        self._m = values

    def _convert(self, other: Turn) -> None:
        self._m = other._matrix()

    def _matrix(self) -> by.Matrix:
        return self._m

    def SetComponents(self, *values: Any) -> None:
        """The nine numbers; or three vectors, the axes turned, which are the columns and are
        put right; or - as the constructor and ``operator=`` take one - a matrix."""
        if len(values) == 3:
            one, two, three = (three_of(value) for value in values)
            self._m = by.transposed((*one, *two, *three))
            self.Rectify()
        elif len(values) == 1 and callable(values[0]):
            self.SetRotationMatrix(values[0])
        else:
            super().SetComponents(*values)

    def GetComponents(self, *dest: Any) -> Any:
        if len(dest) != 3:
            return super().GetComponents(*dest)
        for at, axis in enumerate(dest):
            referred(axis).SetXYZ(*self._m[at::3])
        return None

    def SetRotationMatrix(self, m: Any) -> None:
        """``SetRotationMatrix(m)``: from a matrix that ``m(i, j)`` reads."""
        self._take(tuple(float(m(row, column)) for row in range(3) for column in range(3)))

    def GetRotationMatrix(self, m: Any) -> None:
        """``GetRotationMatrix(m)``: into a matrix."""
        for at, value in enumerate(self._m):
            m[at // 3, at % 3] = value

    def Rectify(self) -> None:
        """``Rectify()``: the rotation nearest to what the numbers have drifted to."""
        self._m = by.rectify_matrix(self._m)

    def Invert(self) -> None:
        self._m = by.transposed(self._m)

    def _times(self, other: Any) -> Any:
        if isinstance(other, AxialTurn):
            return Rotation3D(*by.multiply_axial(self._m, *other._about()))
        return Rotation3D(*by.multiply_matrices(self._m, other._matrix()))

    def __call__(self, *args: Any) -> Any:
        """``r(v)``, the vector turned; or ``r(i, j)``, which in ROOT counts columns first and so
        reads the element of row ``j`` and column ``i``."""
        if len(args) != 2:
            return super().__call__(*args)
        i, j = map(int, args)
        if 0 <= i < 3 and 0 <= j < 3:
            return self._m[i + 3 * j]
        throw("Rotation3D::operator(size_t i, size_t j):\n    indices i and j must range in "
              "{0,1,2}")  # fmt: skip
        return 0.0

    def cxx_write(self, stream: Any) -> None:
        rows_written(stream, self._m, 3)


class AxialTurn(Turn):
    """A rotation about one axis: the angle it was given, and its sine and cosine."""

    AXIS = 0
    COUNT = 1

    def _identity(self) -> None:
        self._kept: by.Three = (0.0, 0.0, 1.0)

    def _numbers(self) -> tuple[float, ...]:
        return (self._kept[0],)

    def _take(self, values: tuple[float, ...]) -> None:
        self._kept = by.about_one_axis(values[0])

    def _convert(self, other: Turn) -> None:
        """The same kind only: ROOT makes no turn about an axis of any other rotation."""
        Held._become(self, other)

    def SetAngle(self, angle: float) -> None:
        self._take((float(angle),))

    def Angle(self) -> float:
        """``Angle()``: worked back from the sine and the cosine."""
        return math.atan2(self._kept[1], self._kept[2])

    def GetAngle(self, *dest: Any) -> Any:
        """``GetAngle(angle)``: :meth:`Angle`, into a reference."""
        return written(dest, (self.Angle(),)) if dest else self.Angle()

    def GetComponents(self, *dest: Any) -> Any:
        return written(dest, (self.Angle(),))

    def SinAngle(self) -> float:
        return self._kept[1]

    def CosAngle(self) -> float:
        return self._kept[2]

    def Rectify(self) -> None:
        """``Rectify()``: nothing, for an angle brought into one turn when it was set."""

    def Invert(self) -> None:
        angle, sine, cosine = self._kept
        self._kept = -angle, -sine, cosine

    def _about(self) -> tuple[int, float, float]:
        """The axis, and the cosine and the sine."""
        return self.AXIS, self._kept[2], self._kept[1]

    def _half(self) -> tuple[int, float, float]:
        """The axis, and the cosine and the sine of half the angle."""
        u, *rest = self._quaternion()
        return self.AXIS, u, rest[self.AXIS]

    def _matrix(self) -> by.Matrix:
        return by.axial_matrix(*self._about())

    def _quaternion(self) -> by.Four:
        sine, cosine = sincos(self.Angle() / 2)
        i, j, k = (sine if at == self.AXIS else 0.0 for at in range(3))
        return cosine, i, j, k

    def _axis_angle(self) -> tuple[by.Three, float]:
        x, y, z = (float(at == self.AXIS) for at in range(3))
        return (x, y, z), self.Angle()

    def _zyx(self) -> by.Three:
        about = [0.0, 0.0, 0.0]
        about[2 - self.AXIS] = self.Angle()
        return by.rectify_zyx(*about)

    def _turn(self, v: by.Three) -> by.Three:
        return by.turn_axial(*self._about(), v)

    def _times(self, other: Any) -> Any:
        if not isinstance(other, AxialTurn):
            return type(other)(self)._times(other)
        if other.AXIS != self.AXIS:
            return Rotation3D(*by.axial_product(*self._about(), *other._about()))
        (one, s, c), (two, t, d) = self._kept, other._kept
        made = type(self)()
        made._kept = by.turned_about(one + two), by.dot(s, d, c, t), by.dot(c, d, -s, t)
        return made

    def cxx_write(self, stream: Any) -> None:
        stream << f" {type(self).__name__}(" << self.Angle() << ") "


class RotationX(AxialTurn):
    """``RotationX``: an angle about the x axis."""

    AXIS = 0


class RotationY(AxialTurn):
    """``RotationY``: an angle about the y axis."""

    AXIS = 1


class RotationZ(AxialTurn):
    """``RotationZ``: an angle about the z axis."""

    AXIS = 2


class _ThreeAngles(Turn):
    """A rotation kept as three angles ``phi, theta, psi``, about z first."""

    COUNT = 3
    #: The text before each angle, which ``operator<<`` writes.
    LABELS = ("", "", "")

    def _identity(self) -> None:
        self._angles: by.Three = (0.0, 0.0, 0.0)

    def _numbers(self) -> tuple[float, ...]:
        return self._angles

    def Phi(self) -> float:
        return self._angles[0]

    def Theta(self) -> float:
        return self._angles[1]

    def Psi(self) -> float:
        return self._angles[2]

    def SetPhi(self, phi: float) -> None:
        self._take((float(phi), *self._angles[1:]))

    def SetTheta(self, theta: float) -> None:
        self._take((self._angles[0], float(theta), self._angles[2]))

    def SetPsi(self, psi: float) -> None:
        self._take((*self._angles[:2], float(psi)))

    def Rectify(self) -> None:
        """``Rectify()``: the angles brought into the ranges that name the rotation once."""
        self._take(self._angles)

    def Distance(self, other: Turn) -> float:
        return Distance(self, other)

    def _times(self, other: Any) -> Any:
        """Two rotations' product, in quaternions - but for a turn about z, which is added to
        ``phi``, and for what ROOT multiplies as matrices."""
        if isinstance(other, RotationZ):
            phi = by.principal(self._angles[0] + other.Angle())
            return type(self)(phi, *self._angles[1:])
        if isinstance(other, AxialTurn):
            product = by.multiply_quaternion_axial(self._quaternion(), *other._half())
            return type(self)(Quaternion(*product))
        if isinstance(other, self._multiplied_as_matrices()):
            product9 = by.multiply_matrices(self._matrix(), other._matrix())
            return type(self)(Rotation3D(*product9))
        product = by.multiply_quaternions(self._quaternion(), other._quaternion())
        return type(self)(Quaternion(*product))

    def _multiplied_as_matrices(self) -> tuple[type[Turn], ...]:
        return (Rotation3D,)

    def cxx_write(self, stream: Any) -> None:
        stream << "\n{"
        for label, angle in zip(self.LABELS, self._angles, strict=True):
            stream << label << angle
        stream << "}\n"


class EulerAngles(_ThreeAngles):
    """``EulerAngles``: Goldstein's, about z by ``phi``, the new x by ``theta``, the new z by
    ``psi``."""

    LABELS = ("phi: ", "   theta: ", "   psi: ")

    def _take(self, values: Any) -> None:
        self._angles = by.rectify_euler(*values)

    def _convert(self, other: Turn) -> None:
        self._angles = other._euler()

    def _matrix(self) -> by.Matrix:
        return by.matrix_from_euler(*self._angles)

    def _quaternion(self) -> by.Four:
        return by.quaternion_from_euler(*self._angles)

    def _axis_angle(self) -> tuple[by.Three, float]:
        return by.axis_angle_from_quaternion(self._quaternion())

    def _euler(self) -> by.Three:
        return self._angles

    def Invert(self) -> None:
        """``Invert()``: the angles changed round and left where that puts them; ``Inverse()``
        brings them back into range."""
        phi, theta, psi = self._angles
        self._angles = -psi + math.pi, theta, -phi + math.pi

    def Inverse(self) -> Any:
        phi, theta, psi = self._angles
        return EulerAngles(-psi + math.pi, theta, -phi + math.pi)


class RotationZYX(_ThreeAngles):
    """``RotationZYX``: about z by ``phi``, then the new y by ``theta``, the new x by ``psi``."""

    LABELS = ("phi(Z angle): ", "   theta(Y angle): ", "   psi(X angle): ")

    def _take(self, values: Any) -> None:
        self._angles = by.rectify_zyx(*values)

    def _convert(self, other: Turn) -> None:
        self._angles = other._zyx()

    def _matrix(self) -> by.Matrix:
        return by.matrix_from_zyx(*self._angles)

    def _quaternion(self) -> by.Four:
        return by.quaternion_from_zyx(*self._angles)

    def _zyx(self) -> by.Three:
        return self._angles

    def Invert(self) -> None:
        self._angles = by.zyx_from_matrix(by.transposed(self._matrix()))

    def _multiplied_as_matrices(self) -> tuple[type[Turn], ...]:
        return Rotation3D, RotationZYX


class AxisAngle(Turn):
    """``AxisAngle``: a direction, at unit length, and the angle about it."""

    COUNT = 4

    def _identity(self) -> None:
        self._axis: by.Three = (0.0, 0.0, 1.0)
        self._angle = 0.0

    def _numbers(self) -> tuple[float, ...]:
        return *self._axis, self._angle

    def SetComponents(self, *values: Any) -> None:
        """``SetComponents(axis, angle)``, or from where its four numbers are."""
        if len(values) == 2 and is_number(values[1]):
            values = (*three_of(values[0]), values[1])
        x, y, z, self._angle = taken(values, 4, self.WHAT)
        self._axis = by.unit((x, y, z))

    def GetComponents(self, *dest: Any) -> Any:
        if not dest or not isinstance(dest[0], _Vector):
            return super().GetComponents(*dest)
        dest[0]._set_cartesian(self._axis)
        return written(dest[1:], (self._angle,))

    def _convert(self, other: Turn) -> None:
        self._axis, self._angle = other._axis_angle()

    def Axis(self) -> Any:
        return XYZVector(*self._axis)

    def Angle(self) -> float:
        return self._angle

    def Rectify(self) -> None:
        self._axis, self._angle = by.rectify_axis_angle(self._axis, self._angle)

    def Invert(self) -> None:
        self._angle = -self._angle

    def Distance(self, other: Turn) -> float:
        return Distance(self, other)

    def _matrix(self) -> by.Matrix:
        return by.matrix_from_axis_angle(self._axis, self._angle)

    def _quaternion(self) -> by.Four:
        return by.quaternion_from_axis_angle(self._axis, self._angle)

    def _axis_angle(self) -> tuple[by.Three, float]:
        return self._axis, self._angle

    def _turn(self, v: by.Three) -> by.Three:
        return by.turn_axis_angle(self._axis, self._angle, v)

    def _times(self, other: Any) -> Any:
        if not isinstance(other, AxialTurn):
            product = by.multiply_quaternions(self._quaternion(), other._quaternion())
            return AxisAngle(Quaternion(*product))
        made = AxisAngle()
        made._axis, made._angle = by.multiply_axis_angle_axial(self._axis, self._angle,
                                                               *other._about())  # fmt: skip
        return made

    def cxx_write(self, stream: Any) -> None:
        stream << "\n" << self.Axis() << "  " << self._angle << "\n"


class Quaternion(Turn):
    """``Quaternion``: ``(u, i, j, k)``, with ``u`` the cosine of half the angle."""

    COUNT = 4

    def _identity(self) -> None:
        self._q: by.Four = (1.0, 0.0, 0.0, 0.0)

    def _numbers(self) -> tuple[float, ...]:
        return self._q

    def _take(self, values: Any) -> None:
        self._q = values

    def _convert(self, other: Turn) -> None:
        self._q = other._quaternion()

    def U(self) -> float:
        return self._q[0]

    def I(self) -> float:  # noqa: E743 - ROOT's own name for the i component
        return self._q[1]

    def J(self) -> float:
        return self._q[2]

    def K(self) -> float:
        return self._q[3]

    def Rectify(self) -> None:
        self._q = by.rectify_quaternion(self._q)

    def Invert(self) -> None:
        u, i, j, k = self._q
        self._q = u, -i, -j, -k

    def Distance(self, other: Turn) -> float:
        return Distance(self, other)

    def _matrix(self) -> by.Matrix:
        return by.matrix_from_quaternion(self._q)

    def _quaternion(self) -> by.Four:
        return self._q

    def _axis_angle(self) -> tuple[by.Three, float]:
        return by.axis_angle_from_quaternion(self._q)

    def _turn(self, v: by.Three) -> by.Three:
        return by.turn_quaternion(self._q, v)

    def _times(self, other: Any) -> Any:
        if isinstance(other, AxialTurn):
            return Quaternion(*by.multiply_quaternion_axial(self._q, *other._half()))
        return Quaternion(*by.multiply_quaternions(self._q, other._quaternion()))

    def cxx_write(self, stream: Any) -> None:
        u, i, j, k = self._q
        stream << "\n{" << u << "   " << i << "   " << j << "   " << k << "}\n"


def Distance(one: Turn, other: Turn) -> float:
    """``ROOT::Math::Distance(r1, r2)``: half the angle of the turn between two rotations."""
    return by.quaternion_distance(one._quaternion(), other._quaternion())
