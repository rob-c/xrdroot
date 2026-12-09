"""GenVector's rotations, boosts and translations: the classes that move a vector.

``Rotation3D`` holds its nine numbers and everything else is built from them:
``RotationX`` keeps an angle and writes the matrix, ``RotationZYX`` keeps three
angles, ``AxisAngle`` an axis and an angle, ``Quaternion`` four numbers. They all
agree on ``GetComponents``/``SetComponents``, on ``Invert``/``Inverse``, and on
``operator*`` - a rotation composed with a rotation is a rotation, and with a
vector it is that vector turned. ``Boost`` is the same idea in Minkowski space,
so ``BoostZ(0.5) * v`` gives the same four numbers ROOT's does.

ROOT's ``Rotation3D`` is a pure-virtual interface in C++ and PyROOT instantiates
it only as a helper; here it is the concrete matrix every other rotation derives
from, which is what a script asking for one wants.
"""

from __future__ import annotations

import math
from typing import Any

from .genvector import DisplacementVector3D, LorentzVector, XYZPoint, XYZVector, _text

__all__ = [
    "Rotation3D",
    "RotationX",
    "RotationY",
    "RotationZ",
    "RotationZYX",
    "EulerAngles",
    "AxisAngle",
    "Quaternion",
    "Boost",
    "BoostX",
    "BoostY",
    "BoostZ",
    "LorentzRotation",
    "Translation3D",
    "Plane3D",
    "Transform3D",
    "DefaultCoordinateSystemTag",
    "GlobalCoordinateSystemTag",
    "LocalCoordinateSystemTag",
    "GenVector_exception",
    "BitReproducible",
    "BitReproducibleException",
    "gv_detail",
    "GenVector_detail",
    "Impl",
]

Matrix = tuple[float, ...]

IDENTITY: Matrix = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


def _aim() -> Any:
    """The vector classes, imported late: they import this module through ``maths``."""
    return XYZVector, XYZPoint, DisplacementVector3D


def _product(one: Matrix, other: Matrix) -> Matrix:
    """Row-major 3x3 multiplication, "one applied after other" as ROOT writes ``one * other``."""
    return tuple(sum(one[row * 3 + k] * other[k * 3 + column] for k in range(3))
                 for row in range(3) for column in range(3))  # fmt: skip


def _applied(matrix: Matrix, x: float, y: float, z: float) -> tuple[float, float, float]:
    return (matrix[0] * x + matrix[1] * y + matrix[2] * z,
            matrix[3] * x + matrix[4] * y + matrix[5] * z,
            matrix[6] * x + matrix[7] * y + matrix[8] * z)  # fmt: skip


def _transposed(matrix: Matrix) -> Matrix:
    """The transpose: what a rotation's inverse is, its rows becoming columns."""
    return tuple(matrix[column * 3 + row] for row in range(3) for column in range(3))


def _nine(values: tuple[Any, ...]) -> Matrix:
    if len(values) == 1 and not isinstance(values[0], (int, float)):
        values = tuple(values[0])
    if len(values) != 9:
        raise TypeError(f"a rotation takes 9 components, not {len(values)}")
    return tuple(float(value) for value in values)


class _Rotation:
    """Nine numbers and the questions ROOT asks of any of them."""

    #: The matrix every subclass sets in its constructor, or computes from its own numbers.
    _m: Matrix = IDENTITY

    def _matrix(self) -> Matrix:
        return self._m

    def GetComponents(self, dest: Any = None) -> Any:
        values = self._matrix()
        if dest is not None:
            for index, value in enumerate(values):
                dest[index] = value
        return values

    def SetComponents(self, *values: Any) -> Any:
        self._m = _nine(values)
        return self

    def Rectify(self) -> Any:
        """``Rectify``: re-orthonormalise in place, the way ROOT repairs a drifted matrix."""
        m = self._matrix()
        x: tuple[float, ...] = (m[0], m[3], m[6])
        y: tuple[float, ...] = (m[1], m[4], m[7])
        ex = _unit(x)
        y = _minus(y, _scaled(ex, _dot(ex, y)))
        ey = _unit(y)
        ez = _cross(ex, ey)
        self._m = (ex[0], ey[0], ez[0], ex[1], ey[1], ez[1], ex[2], ey[2], ez[2])
        return self

    def Invert(self) -> Any:
        self._m = _transposed(self._matrix())
        return self

    def Inverse(self) -> Any:
        made = type(self).__new__(type(self))
        made._m = _transposed(self._matrix())
        return made

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, _Rotation):
            made = type(self).__new__(type(self))
            made._m = _product(self._matrix(), other._matrix())
            return made
        if isinstance(other, LorentzVector):
            return self._turned(other)
        try:
            values = tuple(other)
        except TypeError as why:
            raise TypeError(f"a rotation cannot multiply {type(other).__name__}") from why
        if len(values) != 3:
            raise TypeError(f"a rotation turns three numbers, not {len(values)}")
        x, y, z = values
        return self._turned_like(other, x, y, z)

    def _turned(self, four: Any) -> Any:
        """``r * v`` of a four-vector: its space part turned, its energy left alone."""
        p = four._cartesian()
        x, y, z = _applied(self._matrix(), p[0], p[1], p[2])
        return four._made((x, y, z, p[3]))

    def _turned_like(self, given: Any, x: float, y: float, z: float) -> Any:
        made = _applied(self._matrix(), float(x), float(y), float(z))
        vector, _, _ = _aim()
        return vector(*made)

    def __call__(self, *args: Any) -> Any:
        if len(args) == 1:
            one = args[0]
            if isinstance(one, LorentzVector):
                return self._turned(one)
            x, y, z = one[0], one[1], one[2]
        else:
            x, y, z = args
        value, _, _ = _aim()
        return value(*_applied(self._matrix(), float(x), float(y), float(z)))

    def _assign(self, other: Any) -> Any:
        matrix = other._matrix()
        if hasattr(self, "SetComponents") and not isinstance(self, Rotation3D):
            self.SetComponents(*matrix)
        else:
            self._m = matrix
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Rotation) and self._matrix() == other._matrix()

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __hash__(self) -> int:
        return hash(self._matrix())

    def __repr__(self) -> str:
        return f"<ROOT.Math.{type(self).__name__} ({_text(self._matrix())})>"


def _quaternion_grid(q: tuple[float, ...]) -> Matrix:
    """A quaternion's rotation matrix, each product of its four numbers named once."""
    u, i, j, k = q
    uu, ii, jj, kk = u * u, i * i, j * j, k * k
    ui, uj, uk, ij, ik, jk = u * i, u * j, u * k, i * j, i * k, j * k
    return (uu + ii - jj - kk, 2 * (ij - uk), 2 * (ik + uj),
            2 * (ij + uk), uu - ii + jj - kk, 2 * (jk - ui),
            2 * (ik - uj), 2 * (jk + ui), uu - ii - jj + kk)  # fmt: skip


def _axis_angle_matrix(axis: tuple[float, ...], cos: float, sin: float) -> Matrix:
    """Rodrigues' formula: the diagonal is ``cos`` plus the squared axis, the rest the cross."""
    x, y, z = axis
    c = 1.0 - cos
    xx, yy, zz = x * x * c, y * y * c, z * z * c
    xy, xz, yz = x * y * c, x * z * c, y * z * c
    xs, ys, zs = x * sin, y * sin, z * sin
    return (cos + xx, xy - zs, xz + ys,
            xy + zs, cos + yy, yz - xs,
            xz - ys, yz + xs, cos + zz)  # fmt: skip


def _unit(v: tuple[float, ...]) -> tuple[float, ...]:
    length = math.sqrt(sum(value * value for value in v))
    return tuple(value / length for value in v) if length else v


def _dot(one: tuple[float, ...], other: tuple[float, ...]) -> float:
    return sum(a * b for a, b in zip(one, other, strict=False))


def _scaled(v: tuple[float, ...], factor: float) -> tuple[float, ...]:
    return tuple(value * factor for value in v)


def _minus(one: tuple[float, ...], other: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(a - b for a, b in zip(one, other, strict=False))


def _cross(one: tuple[float, ...], other: tuple[float, ...]) -> tuple[float, ...]:
    return (one[1] * other[2] - one[2] * other[1],
            one[2] * other[0] - one[0] * other[2],
            one[0] * other[1] - one[1] * other[0])  # fmt: skip


class Rotation3D(_Rotation):
    """``Rotation3D``: the nine components, as kept - the rotation every other one writes."""

    def __init__(self, *values: Any) -> None:
        if len(values) == 1 and isinstance(values[0], _Rotation):
            self._m = values[0]._matrix()
        else:
            self._m = _nine(values) if values else IDENTITY

    def Rectify(self) -> Any:
        return super().Rectify()


def _about(axis: str, angle: float) -> Matrix:
    cos, sin = math.cos(angle), math.sin(angle)
    if axis == "X":
        return (1.0, 0.0, 0.0, 0.0, cos, -sin, 0.0, sin, cos)
    if axis == "Y":
        return (cos, 0.0, sin, 0.0, 1.0, 0.0, -sin, 0.0, cos)
    return (cos, -sin, 0.0, sin, cos, 0.0, 0.0, 0.0, 1.0)


class _AxisRotation(_Rotation):
    """A rotation about one axis, kept as the angle ROOT reports back."""

    AXIS = "Z"

    def __init__(self, angle: float = 0.0) -> None:
        self._angle = float(angle)

    def _matrix(self) -> Matrix:
        """The matrix of the angle - or, for one made by composing, the matrix given."""
        angle = getattr(self, "_angle", None)
        return self._m if angle is None else _about(self.AXIS, angle)

    def SetComponents(self, *values: Any) -> Any:
        """The nine numbers of a matrix, whose angle this axis then reads back."""
        self.SetAngle(self._angle_from(_nine(values)))
        return self

    def SetAngle(self, angle: float) -> Any:
        self._angle = float(angle)
        return self

    def Angle(self) -> float:
        angle = getattr(self, "_angle", None)
        return self._angle_from(self._m) if angle is None else angle

    def GetAngle(self) -> float:
        """``GetAngle()``: ROOT's other spelling of :meth:`Angle`."""
        return self.Angle()

    def CosAngle(self) -> float:
        return math.cos(self.Angle())

    def SinAngle(self) -> float:
        return math.sin(self.Angle())

    def _angle_from(self, matrix: Matrix) -> float:
        """The angle a matrix this axis was not made by still means: ROOT's own extraction."""
        if self.AXIS == "X":
            return math.atan2(matrix[7], matrix[4])
        if self.AXIS == "Y":
            return math.atan2(matrix[2], matrix[0])
        return math.atan2(matrix[3], matrix[0])

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, _AxisRotation) and other.AXIS == self.AXIS:
            return type(self)(self.Angle() + other.Angle())
        return super().__mul__(other)

    def __imul__(self, other: Any) -> Any:
        if isinstance(other, _AxisRotation) and other.AXIS == self.AXIS:
            self.SetAngle(self.Angle() + other.Angle())
            return self
        made = self * other
        self._m = made._matrix()
        self.__dict__.pop("_angle", None)
        return self

    def _assign(self, other: Any) -> Any:
        if isinstance(other, _AxisRotation) and other.AXIS == self.AXIS:
            return self.SetAngle(other.Angle())
        self._m = other._matrix()
        self.__dict__.pop("_angle", None)
        return self

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _AxisRotation) and other.AXIS == self.AXIS:
            return self.Angle() == other.Angle()
        return super().__eq__(other)


class RotationX(_AxisRotation):
    """``RotationX``: an angle about the x axis."""

    AXIS = "X"


class RotationY(_AxisRotation):
    """``RotationY``: an angle about the y axis."""

    AXIS = "Y"


class RotationZ(_AxisRotation):
    """``RotationZ``: an angle about the z axis."""

    AXIS = "Z"


class RotationZYX(_Rotation):
    """``RotationZYX``/``EulerAngles``: phi about z, then theta about y, then psi about x."""

    def __init__(self, phi: Any = 0.0, theta: float = 0.0, psi: float = 0.0) -> None:
        if isinstance(phi, _Rotation):
            self._angles: tuple[float, ...] = self._from_matrix(phi._matrix())
        else:
            self._angles = (float(phi), float(theta), float(psi))

    def _matrix(self) -> Matrix:
        phi, theta, psi = self._angles
        return _product(_product(_about("Z", phi), _about("Y", theta)), _about("X", psi))

    def _from_matrix(self, matrix: Matrix) -> tuple[float, float, float]:
        """ROOT's own extraction: theta from -sin(theta) at (2,0), then phi and psi."""
        theta = math.asin(max(-1.0, min(1.0, -matrix[6])))
        if abs(matrix[6]) < 1.0 - 1e-12:
            phi = math.atan2(matrix[3], matrix[0])
            psi = math.atan2(matrix[7], matrix[8])
        else:
            phi = math.atan2(-matrix[1], matrix[4])
            psi = 0.0
        return phi, theta, psi

    def SetComponents(self, *values: Any) -> Any:
        if len(values) == 3:
            self._angles = tuple(float(value) for value in values)
        elif len(values) == 1 and not isinstance(values[0], (int, float)):
            self.SetComponents(*values[0])
        else:
            self._angles = self._from_matrix(_nine(values))
        return self

    def Phi(self) -> float:
        return self._angles[0]

    def Theta(self) -> float:
        return self._angles[1]

    def Psi(self) -> float:
        return self._angles[2]

    def SetPhi(self, value: float) -> Any:
        self._angles = (float(value), self._angles[1], self._angles[2])
        return self

    def SetTheta(self, value: float) -> Any:
        self._angles = (self._angles[0], float(value), self._angles[2])
        return self

    def SetPsi(self, value: float) -> Any:
        self._angles = (self._angles[0], self._angles[1], float(value))
        return self

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, RotationZYX):
            made = RotationZYX()
            made._angles = self._from_matrix(_product(self._matrix(), other._matrix()))
            return made
        return super().__mul__(other)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, RotationZYX):
            return self._angles == other._angles
        return super().__eq__(other)


#: ROOT's ``EulerAngles`` is a typedef for ``RotationZYX``, not a second class.
EulerAngles = RotationZYX


class AxisAngle(_Rotation):
    """``AxisAngle``: a direction and an angle, which is ROOT's own rotation form."""

    def __init__(self, axis: Any = None, angle: float = 0.0) -> None:
        self._axis: tuple[float, ...] = (0.0, 0.0, 1.0)
        self._angle = float(angle)
        if isinstance(axis, _Rotation):
            self._axis, self._angle = _axis_angle(axis._matrix())
        elif axis is not None:
            self._axis = _unit(tuple(float(value) for value in axis))

    def _matrix(self) -> Matrix:
        """Rodrigues' formula, which is the matrix ROOT builds from an axis and an angle."""
        return _axis_angle_matrix(self._axis, math.cos(self._angle), math.sin(self._angle))

    def SetComponents(self, *values: Any) -> Any:
        if len(values) == 4:
            self._axis = _unit(tuple(float(value) for value in values[:3]))
            self._angle = float(values[3])
        else:
            axis, angle = _axis_angle(_nine(values))
            self._axis, self._angle = axis, angle
        return self

    def Axis(self) -> Any:
        vector, _, _ = _aim()
        return vector(*self._axis)

    def Angle(self) -> float:
        return self._angle

    def GetAngle(self) -> float:
        """``GetAngle()``: ROOT's other spelling of :meth:`Angle`."""
        return self.Angle()

    def Rectify(self) -> Any:
        self._axis = _unit(self._axis)
        return self


def _axis_angle(matrix: Matrix) -> tuple[tuple[float, ...], float]:
    """The axis and angle a rotation matrix means, by ROOT's trace rule."""
    cos = max(-1.0, min(1.0, (matrix[0] + matrix[4] + matrix[8] - 1.0) / 2.0))
    angle = math.acos(cos)
    axis = (matrix[7] - matrix[5], matrix[2] - matrix[6], matrix[3] - matrix[1])
    if not any(axis):
        return (0.0, 0.0, 1.0), angle
    return _unit(axis), angle


def _templated(cls: Any) -> Any:
    """``Transform3D<double>`` is this class: the scalar changes no answer here."""

    def of(cls: Any, scalar: Any) -> Any:
        return cls

    cls.__class_getitem__ = classmethod(of)
    return cls


class Quaternion(_Rotation):
    """``Quaternion``: ROOT's (u, i, j, k), with u the scalar part."""

    def __init__(self, u: Any = 1.0, i: float = 0.0, j: float = 0.0, k: float = 0.0) -> None:
        if isinstance(u, _Rotation):
            self._q: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0)
            self.SetComponents(*u._matrix())
        else:
            self._q = (float(u), float(i), float(j), float(k))

    def U(self) -> float:
        return self._q[0]
    def I(self) -> float:  # noqa: E743 - ROOT's own name for the i component
        return self._q[1]

    def J(self) -> float:
        return self._q[2]

    def K(self) -> float:
        return self._q[3]

    def _matrix(self) -> Matrix:
        """ROOT's quaternion-to-matrix: ``u`` and the axis it turns about."""
        return _quaternion_grid(self._q)

    def SetComponents(self, *values: Any) -> Any:
        if len(values) == 4:
            self._q = tuple(float(value) for value in values)
        else:
            self._q = _quaternion_of(_nine(values))
        return self

    def GetComponents(self, dest: Any = None) -> Any:
        if dest is not None:
            for index, value in enumerate(self._q):
                dest[index] = value
        return self._q

    def Rectify(self) -> Any:
        self._q = _unit(self._q)
        return self

    def Invert(self) -> Any:
        u, i, j, k = self._q
        self._q = (u, -i, -j, -k)
        return self

    def Inverse(self) -> Any:
        made = Quaternion(*self._q)
        return made.Invert()

    def Distance(self, other: Any) -> float:
        """``Distance``: how far apart two rotations are, the way ROOT measures it."""
        mine, theirs = self._matrix(), other._matrix()
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(mine, theirs, strict=False)))

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Quaternion):
            u1, i1, j1, k1 = self._q
            u2, i2, j2, k2 = other._q
            return Quaternion(u1 * u2 - i1 * i2 - j1 * j2 - k1 * k2,
                              u1 * i2 + i1 * u2 + j1 * k2 - k1 * j2,
                              u1 * j2 - i1 * k2 + j1 * u2 + k1 * i2,
                              u1 * k2 + i1 * j2 - j1 * i2 + k1 * u2)  # fmt: skip
        return super().__mul__(other)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Quaternion):
            return self._q == other._q
        return super().__eq__(other)


def _quaternion_of(matrix: Matrix) -> tuple[float, float, float, float]:
    """ROOT's matrix-to-quaternion extraction: the biggest of the four terms decides the branch."""
    trace = matrix[0] + matrix[4] + matrix[8]
    if trace > 0:
        return _quaternion_from_trace(matrix, trace)
    if matrix[0] > matrix[4] and matrix[0] > matrix[8]:
        return _quaternion_from_first(matrix)
    if matrix[4] > matrix[8]:
        return _quaternion_from_second(matrix)
    return _quaternion_from_third(matrix)


def _quaternion_from_trace(matrix: Matrix, trace: float) -> tuple[float, float, float, float]:
    s = math.sqrt(trace + 1.0) * 2
    return (0.25 * s, (matrix[7] - matrix[5]) / s, (matrix[2] - matrix[6]) / s,
            (matrix[3] - matrix[1]) / s)  # fmt: skip


def _quaternion_from_first(matrix: Matrix) -> tuple[float, float, float, float]:
    """The x component is the big one: ROOT's first off-diagonal branch."""
    s = math.sqrt(1.0 + matrix[0] - matrix[4] - matrix[8]) * 2
    return ((matrix[7] - matrix[5]) / s, 0.25 * s, (matrix[1] + matrix[3]) / s,
            (matrix[2] + matrix[6]) / s)  # fmt: skip


def _quaternion_from_second(matrix: Matrix) -> tuple[float, float, float, float]:
    """The y component is the big one."""
    s = math.sqrt(1.0 + matrix[4] - matrix[0] - matrix[8]) * 2
    return ((matrix[2] - matrix[6]) / s, (matrix[1] + matrix[3]) / s, 0.25 * s,
            (matrix[5] + matrix[7]) / s)  # fmt: skip


def _quaternion_from_third(matrix: Matrix) -> tuple[float, float, float, float]:
    """The z component is the big one."""
    s = math.sqrt(1.0 + matrix[8] - matrix[0] - matrix[4]) * 2
    return ((matrix[3] - matrix[1]) / s, (matrix[2] + matrix[6]) / s,
            (matrix[5] + matrix[7]) / s, 0.25 * s)  # fmt: skip


def _boost_row(axis: int, beta: tuple[float, ...], b2: float, gamma: float,
               bp: float) -> tuple[float, ...]:  # fmt: skip
    """One spatial row: the beta dyad, with ``1 +`` on this row's own diagonal."""
    terms = [bp * beta[axis] * other / b2 for other in beta]
    terms[axis] += 1.0
    return (*terms, gamma * beta[axis])


def _boost_block(bx: float, by: float, bz: float, b2: float, gamma: float,
                 bp: float) -> tuple[float, ...]:  # fmt: skip
    """The four rows of a Lorentz boost, the time row last, as ROOT orders them."""
    beta = (bx, by, bz)
    rows = [_boost_row(axis, beta, b2, gamma, bp) for axis in range(3)]
    return (*rows[0], *rows[1], *rows[2], *(gamma * component for component in beta), gamma)


class _Boost:
    """A Lorentz boost, kept as its three beta components."""

    def __init__(self, *beta: Any) -> None:
        values = tuple(float(value) for value in beta) if beta else (0.0, 0.0, 0.0)
        self._beta: tuple[float, ...] = values if len(values) == 3 else (values[0], 0.0, 0.0)

    def Beta(self) -> float:
        return math.sqrt(_dot(self._beta, self._beta))

    def BetaVector(self) -> Any:
        vector, _, _ = _aim()
        return vector(*self._beta)

    def Gamma(self) -> float:
        b = self.Beta()
        return 1.0 / math.sqrt(1.0 - b * b)

    def SetBeta(self, beta: float) -> Any:
        self._beta = (float(beta), 0.0, 0.0)
        return self

    def GetComponents(self, dest: Any = None) -> Any:
        if dest is not None:
            for index, value in enumerate(self._beta):
                dest[index] = value
        return self._beta

    def SetComponents(self, *values: Any) -> Any:
        if len(values) == 1 and not isinstance(values[0], (int, float)):
            values = tuple(values[0])
        self._beta = tuple(float(value) for value in values)
        return self

    def _matrix(self) -> tuple[float, ...]:
        """The 4x4 block ROOT builds: ``LorentzRotation``'s own numbers, row-major."""
        bx, by, bz = self._beta
        b2 = bx * bx + by * by + bz * bz
        if b2 == 0:
            return LorentzRotation.IDENTITY
        gamma = 1.0 / math.sqrt(1.0 - b2)
        # ROOT's own ``bp``: the coefficient of the ``(beta . p) beta / beta2`` term.
        return _boost_block(bx, by, bz, b2, gamma, gamma - 1.0)

    def GetLorentzRotation(self) -> Any:
        made = LorentzRotation()
        made._m = self._matrix()
        return made

    def Invert(self) -> Any:
        self._beta = tuple(-value for value in self._beta)
        return self

    def Inverse(self) -> Any:
        return type(self)(*(-value for value in self._beta))

    def Rectify(self) -> Any:
        """``Rectify``: a boost faster than light is clamped to the axis ROOT would keep."""
        b = self.Beta()
        if b >= 1.0:
            self._beta = _unit(self._beta)
        return self

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, (LorentzVector,)):
            return self._boosted(other)
        if isinstance(other, (Boost, BoostX, BoostY, BoostZ, LorentzRotation)):
            made = self.GetLorentzRotation() * other.GetLorentzRotation()
            return made
        raise TypeError(f"a boost cannot multiply {type(other).__name__}")

    def _boosted(self, four: Any) -> Any:
        p = four._cartesian()
        m = self._matrix()
        t = m[12] * p[0] + m[13] * p[1] + m[14] * p[2] + m[15] * p[3]
        x = m[0] * p[0] + m[1] * p[1] + m[2] * p[2] + m[3] * p[3]
        y = m[4] * p[0] + m[5] * p[1] + m[6] * p[2] + m[7] * p[3]
        z = m[8] * p[0] + m[9] * p[1] + m[10] * p[2] + m[11] * p[3]
        return four._made((x, y, z, t))

    def __call__(self, *args: Any) -> Any:
        if len(args) == 1:
            return self._boosted(args[0])
        x, y, z, t = (float(value) for value in args)
        vector, _, _ = _aim()
        return vector(*self._boosted_xyz(x, y, z, t))

    def _boosted_xyz(self, x: float, y: float, z: float, t: float) -> tuple[float, ...]:
        m = self._matrix()
        return (m[0] * x + m[1] * y + m[2] * z + m[3] * t,
                m[4] * x + m[5] * y + m[6] * z + m[7] * t,
                m[8] * x + m[9] * y + m[10] * z + m[11] * t,
                m[12] * x + m[13] * y + m[14] * z + m[15] * t)  # fmt: skip

    def _assign(self, other: Any) -> Any:
        self._beta = tuple(other._beta)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Boost) and self._beta == other._beta

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __hash__(self) -> int:
        return hash(self._beta)

    def __repr__(self) -> str:
        return f"<ROOT.Math.{type(self).__name__} beta={_text(self._beta)}>"


class Boost(_Boost):
    """``Boost``: three beta components."""


class BoostX(_Boost):
    """``BoostX``: a boost along x."""

    def __init__(self, beta: float = 0.0) -> None:
        super().__init__(beta, 0.0, 0.0)


class BoostY(_Boost):
    """``BoostY``: a boost along y."""

    def __init__(self, beta: float = 0.0) -> None:
        super().__init__(0.0, beta, 0.0)


class BoostZ(_Boost):
    """``BoostZ``: a boost along z."""

    def __init__(self, beta: float = 0.0) -> None:
        super().__init__(0.0, 0.0, beta)


class LorentzRotation:
    """``LorentzRotation``: sixteen numbers, row-major, as ROOT's ``GetComponents`` lists them."""

    #: What ROOT calls a Lorentz rotation's four-by-four identity.
    IDENTITY = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)  # fmt: skip

    def __init__(self, *values: Any) -> None:
        self._m: tuple[float, ...] = self.IDENTITY
        if values:
            self.SetComponents(*values)

    def GetComponents(self, dest: Any = None) -> Any:
        if dest is not None:
            for index, value in enumerate(self._m):
                dest[index] = value
        return self._m

    def SetComponents(self, *values: Any) -> Any:
        if len(values) == 1 and not isinstance(values[0], (int, float)):
            values = tuple(values[0])
        if len(values) != 16:
            raise TypeError(f"a Lorentz rotation takes 16 components, not {len(values)}")
        self._m = tuple(float(value) for value in values)
        return self

    def Rectify(self) -> Any:
        return self

    def GetLorentzRotation(self) -> Any:
        """``GetLorentzRotation()``: itself, which is how a rotation, boost or quaternion is
        handed to something that takes a Lorentz rotation."""
        return self

    def Invert(self) -> Any:
        self._m = self._inverse()
        return self

    def Inverse(self) -> Any:
        made = LorentzRotation()
        made._m = self._inverse()
        return made

    def _inverse(self) -> tuple[float, ...]:
        """The inverse of a boost-plus-rotation block, which is its Minkowski transpose."""
        m = self._m
        return (m[0], m[4], m[8], -m[12], m[1], m[5], m[9], -m[13],
                m[2], m[6], m[10], -m[14], -m[3], -m[7], -m[11], m[15])  # fmt: skip

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, LorentzRotation):
            made = LorentzRotation()
            made._m = tuple(sum(self._m[row * 4 + k] * other._m[k * 4 + column] for k in range(4))
                            for row in range(4) for column in range(4))  # fmt: skip
            return made
        if isinstance(other, (Boost, BoostX, BoostY, BoostZ)):
            return self * other.GetLorentzRotation()
        if isinstance(other, LorentzVector):
            return self._turned(other)
        raise TypeError(f"a Lorentz rotation cannot multiply {type(other).__name__}")

    def _turned(self, four: Any) -> Any:
        p = four._cartesian()
        m = self._m
        return four._made(tuple(sum(m[row * 4 + column] * p[column] for column in range(4))
                                for row in range(4)))  # fmt: skip

    def __call__(self, *args: Any) -> Any:
        if len(args) == 1 and isinstance(args[0], LorentzVector):
            return self._turned(args[0])
        p = tuple(float(value) for value in args)
        m = self._m
        return tuple(sum(m[row * 4 + column] * p[column] for column in range(4))
                     for row in range(4))  # fmt: skip

    def _assign(self, other: Any) -> Any:
        self._m = other._m
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __eq__(self, other: object) -> bool:
        return isinstance(other, LorentzRotation) and self._m == other._m

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __hash__(self) -> int:
        return hash(self._m)

    def __repr__(self) -> str:
        return f"<ROOT.Math.LorentzRotation {_text(self._m)}>"


class Translation3D(_Rotation):
    """``Translation3D``: the three numbers of a displacement, kept as a matrix's last column."""

    def __init__(self, *values: Any) -> None:
        if len(values) == 1 and not isinstance(values[0], (int, float)):
            self.SetXYZ(*values[0])
        else:
            self.SetXYZ(*(values or (0.0, 0.0, 0.0)))

    def SetXYZ(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> Any:
        self._m = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, float(x), float(y), float(z))
        return self

    def Vect(self) -> Any:
        vector, _, _ = _aim()
        return vector(self._m[6], self._m[7], self._m[8])

    def GetComponents(self, dest: Any = None) -> Any:
        values = (self._m[6], self._m[7], self._m[8])
        if dest is not None:
            for index, value in enumerate(values):
                dest[index] = value
        return values

    def SetComponents(self, *values: Any) -> Any:
        single = len(values) == 1 and not isinstance(values[0], (int, float))
        values = tuple(values[0]) if single else values
        if len(values) == 9:
            self._m = _nine(values)
            return self
        return self.SetXYZ(*tuple(float(value) for value in values))

    def Invert(self) -> Any:
        self._m = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, -self._m[6], -self._m[7], -self._m[8])
        return self

    def Inverse(self) -> Any:
        x, y, z = self.GetComponents()
        return Translation3D(-x, -y, -z)

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Translation3D):
            mine = self.GetComponents()
            theirs = other.GetComponents()
            return Translation3D(*(a + b for a, b in zip(mine, theirs, strict=False)))
        if isinstance(other, LorentzVector):
            p = other._cartesian()
            return other._made((p[0] + self._m[6], p[1] + self._m[7], p[2] + self._m[8], p[3]))
        _, point, _ = _aim()
        x, y, z = other
        return point(x + self._m[6], y + self._m[7], z + self._m[8])

    def __imul__(self, other: Any) -> Any:
        made = self * other
        self._m = made._m
        return self

    def __call__(self, *args: Any) -> Any:
        return self.__mul__(args[0] if len(args) == 1 else args)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Translation3D) and self._m == other._m

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __repr__(self) -> str:
        return f"<ROOT.Math.Translation3D {_text(self.GetComponents())}>"


class Plane3D:
    """``Plane3D``: ``A x + B y + C z + D = 0``, as ROOT keeps it."""

    def __init__(self, *values: Any) -> None:
        self._p: tuple[float, ...] = (0.0, 0.0, 1.0, 0.0)
        if len(values) == 4:
            self._p = tuple(float(value) for value in values)
            self.Normalize()
        elif len(values) == 2:
            normal, point = values
            self._from_normal(normal, point)
        elif len(values) == 3:
            self._from_points(values)

    def _from_normal(self, normal: Any, point: Any) -> None:
        a, b, c = normal
        self._p = (float(a), float(b), float(c), -(a * point[0] + b * point[1] + c * point[2]))

    def _from_points(self, points: Any) -> None:
        one, two, three = (tuple(float(value) for value in point) for point in points)
        u = _minus(two, one)
        v = _minus(three, one)
        normal = _cross(u, v)
        self._from_normal(normal, one)

    def Normalize(self) -> Any:
        """``Normalize()``: scale ``(A, B, C, D)`` so the normal is a unit vector, as ROOT's
        four-number constructor does."""
        a, b, c, d = self._p
        length = math.sqrt(a * a + b * b + c * c)
        if length:
            self._p = (a / length, b / length, c / length, d / length)
        return self

    def A(self) -> float:
        return self._p[0]

    def B(self) -> float:
        return self._p[1]

    def C(self) -> float:
        return self._p[2]

    def D(self) -> float:
        return self._p[3]

    def Normal(self) -> Any:
        vector, _, _ = _aim()
        return vector(*self._p[:3])

    def HesseDistance(self) -> float:
        return self._p[3]

    def Distance(self, point: Any) -> float:
        a, b, c, d = self._p
        return float(a * point[0] + b * point[1] + c * point[2] + d)

    def ProjectOntoPlane(self, point: Any) -> Any:
        normal = tuple(self._p[:3])
        length2 = _dot(normal, normal)
        point = tuple(float(value) for value in point)
        distance = self.Distance(point)
        moved = _minus(point, _scaled(normal, distance / length2)) if length2 else point
        _, point_class, _ = _aim()
        return point_class(*moved)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Plane3D) and self._p == other._p

    def __ne__(self, other: object) -> bool:
        return not self == other

    def _assign(self, other: Any) -> Any:
        self._p = other._p
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __repr__(self) -> str:
        return f"<ROOT.Math.Plane3D {_text(self._p)}>"


class Transform3D(_Rotation):
    """``Transform3D``: a rotation and a displacement, applied as ``r * point + v``."""

    def __init__(self, rotation: Any = None, translation: Any = None) -> None:
        self._m: Matrix = IDENTITY
        self._v: tuple[float, ...] = (0.0, 0.0, 0.0)
        if self._twelve(rotation, translation):
            return
        if isinstance(rotation, _Rotation):
            self._m = rotation._matrix()
        elif rotation is not None:
            self._m = _nine(tuple(rotation))
        if isinstance(translation, Translation3D):
            self._v = tuple(translation.GetComponents())
        elif translation is not None:
            self._v = tuple(float(value) for value in translation)

    def _twelve(self, rotation: Any, translation: Any) -> bool:
        """``Transform3D(begin, end)``: twelve numbers, taken as the components - or no."""
        if translation is not None or rotation is None or isinstance(rotation, _Rotation):
            return False
        given = tuple(rotation) if not isinstance(rotation, (int, float)) else (rotation,)
        if len(given) != 12:
            return False
        self.SetComponents(*given)
        return True

    def Rotation(self) -> Any:
        made = Rotation3D()
        made._m = self._m
        return made

    def Translation(self) -> Any:
        return Translation3D(*self._v)

    def GetDecomposition(self, rotation: Any = None, translation: Any = None) -> tuple[Any, Any]:
        return self.Rotation(), self.Translation()

    def GetComponents(self, dest: Any = None) -> Any:
        values = (*self._m, *self._v)
        if dest is not None:
            for index, value in enumerate(values):
                dest[index] = value
        return values

    def SetComponents(self, *values: Any) -> Any:
        if len(values) == 1 and not isinstance(values[0], (int, float)):
            values = tuple(values[0])
        if len(values) != 12:
            raise TypeError(f"a transform takes 12 components, not {len(values)}")
        numbers = tuple(float(value) for value in values)
        self._m = numbers[:9]
        self._v = numbers[9:]
        return self

    def Invert(self) -> Any:
        inverse = self._inverted()
        self._m, self._v = inverse._m, inverse._v
        return self

    def Inverse(self) -> Any:
        return self._inverted()

    def _inverted(self) -> Transform3D:
        transpose = _transposed(self._m)
        moved = _applied(transpose, -self._v[0], -self._v[1], -self._v[2])
        made = Transform3D()
        made._m = transpose
        made._v = moved
        return made

    def ApplyInverse(self, point: Any) -> Any:
        return self._inverted()(point)

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Transform3D):
            made = Transform3D(Rotation3D(*_product(self._m, other._m)))
            moved = _applied(self._m, *other._v)
            made._v = (moved[0] + self._v[0], moved[1] + self._v[1], moved[2] + self._v[2])
            return made
        if isinstance(other, Translation3D):
            return self * Transform3D(None, other)
        if isinstance(other, _Rotation):
            return self * Transform3D(other, None)
        if isinstance(other, LorentzVector):
            p = other._cartesian()
            x, y, z = _applied(self._m, p[0], p[1], p[2])
            return other._made((x + self._v[0], y + self._v[1], z + self._v[2], p[3]))
        _, point, _ = _aim()
        x, y, z = other
        moved = _applied(self._m, float(x), float(y), float(z))
        return point(moved[0] + self._v[0], moved[1] + self._v[1], moved[2] + self._v[2])

    def __imul__(self, other: Any) -> Any:
        made = self * other
        self._m, self._v = made._m, made._v
        return self

    def __call__(self, *args: Any) -> Any:
        return self.__mul__(args[0] if len(args) == 1 else args)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Transform3D) and (self._m, self._v) == (other._m, other._v)

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __repr__(self) -> str:
        return f"<ROOT.Math.Transform3D {_text((*self._m, *self._v))}>"


class ERROR_This_Rotation_Conversion_is_NOT_Supported:
    """``gv_detail::ERROR_This_Rotation_Conversion_is_NOT_Supported``: the type ROOT uses
    to fail a conversion at compile time, which a Python conversion cannot express."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class gv_detail:
    """``ROOT::Math::gv_detail``: what GenVector's implementation details are called."""

    ERROR_This_Rotation_Conversion_is_NOT_Supported = (
        ERROR_This_Rotation_Conversion_is_NOT_Supported)


class _Tag:
    """GenVector's coordinate-system tags: types only, with nothing to hold."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class DefaultCoordinateSystemTag(_Tag):
    """``DefaultCoordinateSystemTag``: coordinates with no frame of their own."""


class GlobalCoordinateSystemTag(_Tag):
    """``GlobalCoordinateSystemTag``: coordinates in the detector's global frame."""


class LocalCoordinateSystemTag(_Tag):
    """``LocalCoordinateSystemTag``: coordinates in a volume's own frame."""


class GenVector_exception(RuntimeError):
    """``GenVector_exception``: what a failed conversion raises, once throws are enabled."""

    #: Whether a failed conversion raises at all, as ROOT's static switch decides.
    ENABLED = False

    def what(self) -> str:
        return str(self)

    def EnableThrow(self) -> None:
        GenVector_exception.ENABLED = True

    def DisableThrow(self) -> None:
        GenVector_exception.ENABLED = False

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class BitReproducibleException(RuntimeError):
    """``BitReproducibleException``: raised when a stored value is not the one written."""

    def what(self) -> str:
        return str(self)

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class BitReproducible:
    """``BitReproducible``: a double as the two 32-bit words ROOT stores, bit for bit."""

    @staticmethod
    def D2x(value: float) -> int:
        """``D2x``: the double's 64 bits, as a signed integer."""
        import struct

        return int(struct.unpack("<q", struct.pack("<d", float(value)))[0])

    @staticmethod
    def Dto2longs(value: float) -> tuple[int, int]:
        """``Dto2longs``: the low and high 32-bit words, in the order ROOT stores them."""
        import struct

        low, high = struct.unpack("<II", struct.pack("<d", float(value)))
        return low, high

    @staticmethod
    def Longs2double(words: Any) -> float:
        """``Longs2double``: the double those two words are."""
        import struct

        low, high = (int(value) for value in words)
        packed = struct.pack("<II", low & 0xFFFFFFFF, high & 0xFFFFFFFF)
        return float(struct.unpack("<d", packed)[0])

    @staticmethod
    def Output(value: float, dest: Any = None) -> Any:
        """``Output``: the exponent of ten and the two halves, as ROOT writes them to a stream."""
        words = BitReproducible.Dto2longs(value)
        written = [0, *words]
        if dest is not None:
            dest.extend(written)
        return written

    @staticmethod
    def Input(words: Any) -> float:
        """``Input``: the double those three words are."""
        return BitReproducible.Longs2double(words[1:3])

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class GenVector_detail:
    """``ROOT::Math::GenVector_detail``: the bit-for-bit storage helpers."""

    BitReproducible = BitReproducible
    BitReproducibleException = BitReproducibleException


class Impl:
    """``ROOT::Math::Impl``: the classes the public rotations and transforms are built on."""

    Plane3D = Plane3D
    Transform3D = Transform3D
    Translation3D = Translation3D


for _kind in (Translation3D, Plane3D, Transform3D):
    _templated(_kind)
