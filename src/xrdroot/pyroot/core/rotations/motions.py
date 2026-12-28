"""GenVector's motions of space - a shift, and a rotation and then a shift - and its planes."""

from __future__ import annotations

import sys
from typing import Any

from pymaths import rotations as by

from ..genvector import DisplacementVector3D, LorentzVector, PositionVector3D, XYZVector
from ..objects import typed
from .components import Held, rows_written, three_of
from .turns import Rotation3D, Turn

__all__ = ["Impl", "Plane3D", "Transform3D", "Translation3D"]


class Templated(Held):
    """A class ROOT writes as a template of its number's type, which changes nothing here:
    ``Transform3D["double"]`` is ``Transform3D``."""

    def __class_getitem__(cls, scalar: Any) -> Any:
        return cls

    def __init__(self, *args: Any) -> None:
        self._identity()
        if args:
            self._made_of(*args)

    def _identity(self) -> None:
        raise NotImplementedError

    def _made_of(self, *args: Any) -> None:
        raise NotImplementedError


class Plane3D(Templated):
    """``Plane3D``: where ``a x + b y + c z + d`` is nought, with ``(a, b, c)`` at unit length."""

    COUNT = 4
    WHAT = "a plane"

    def _identity(self) -> None:
        self._p: by.Four = (0.0, 0.0, 1.0, 0.0)

    def _made_of(self, *args: Any) -> None:
        """From its four numbers, a normal and a point, or three points."""
        if len(args) == 2:
            self._p = by.plane_from_normal(three_of(args[0]), three_of(args[1]))
        elif len(args) == 3:
            self._p = by.plane_from_points(*map(three_of, args))
        elif len(args) == 1:
            self._become(args[0])
        else:
            a, b, c, d = map(float, args)
            self._p = by.normalised_plane((a, b, c, d))

    def _numbers(self) -> tuple[float, ...]:
        return self._p

    def A(self) -> float:
        return self._p[0]

    def B(self) -> float:
        return self._p[1]

    def C(self) -> float:
        return self._p[2]

    def D(self) -> float:
        return self._p[3]

    def Normal(self) -> Any:
        return XYZVector(*self._p[:3])

    def HesseDistance(self) -> float:
        return self._p[3]

    def Distance(self, point: Any) -> float:
        """``Distance(p)``: how far ``p`` is from the plane, with a sign for its side."""
        return by.plane_distance(self._p, three_of(point))

    def ProjectOntoPlane(self, point: Any) -> Any:
        """``ProjectOntoPlane(p)``: the point of the plane nearest to ``p``."""
        return point._made(by.projected(self._p, three_of(point)))


class Translation3D(Templated):
    """``Translation3D``: a shift, which moves a point and leaves a vector as it is."""

    COUNT = 3
    WHAT = "a translation"

    def _identity(self) -> None:
        self._d: by.Three = (0.0, 0.0, 0.0)

    def _made_of(self, *args: Any) -> None:
        """From three numbers, where three are, a vector, or the points it goes from and to."""
        if len(args) == 2 and isinstance(args[0], PositionVector3D):
            start, end = map(three_of, args)
            self._d = end[0] - start[0], end[1] - start[1], end[2] - start[2]
        elif len(args) == 1 and isinstance(args[0], Translation3D):
            self._become(args[0])
        elif len(args) == 1 and hasattr(args[0], "X"):
            self._d = three_of(args[0])
        else:
            self.SetComponents(*args)

    def _numbers(self) -> tuple[float, ...]:
        return self._d

    def _take(self, values: Any) -> None:
        self._d = values

    def SetXYZ(self, x: float, y: float, z: float) -> None:
        self._d = float(x), float(y), float(z)

    def Vect(self) -> Any:
        return XYZVector(*self._d)

    def Invert(self) -> None:
        x, y, z = self._d
        self._d = -x, -y, -z

    def _plus(self, v: by.Three) -> by.Three:
        return v[0] + self._d[0], v[1] + self._d[1], v[2] + self._d[2]

    def __call__(self, what: Any) -> Any:
        if isinstance(what, Plane3D):
            return Transform3D(self)(what)
        if isinstance(what, PositionVector3D):
            return what._made(self._plus(three_of(what)))
        if isinstance(what, (DisplacementVector3D, LorentzVector)):
            return what._made(what._cartesian())
        raise TypeError(f"a translation does not move a {type(what).__name__}")

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Translation3D):
            return Translation3D(*self._plus(other._d))
        if isinstance(other, Turn):
            return Transform3D(other, self)
        if isinstance(other, Transform3D):
            return Transform3D(other.Rotation(), XYZVector(*self._plus(other._parts()[1])))
        return self(other)

    def __rmul__(self, turn: Turn) -> Any:
        """``r * t``, of a rotation: the shift first and then the turn."""
        matrix = Rotation3D(turn)
        return Transform3D(matrix, matrix(self.Vect()))

    def Transform(self, one: Any, other: Any) -> None:
        """``Transform(p1, p2)``: ``p2`` set to ``p1`` moved."""
        other._assign(self(one))


class Transform3D(Templated):
    """``Transform3D``: a rotation and then a shift, in twelve numbers: the rotation's rows, the
    shift's component after each."""

    COUNT = 12
    WHAT = "a transform"

    def _identity(self) -> None:
        self._t: by.Affine = by.joined(by.IDENTITY, (0.0, 0.0, 0.0))

    def _made_of(self, *args: Any) -> None:
        """From a rotation, a shift or both; its twelve numbers, or where they are; a matrix; or
        three points and the three they are moved to."""
        if len(args) == 6:
            self._align([three_of(point) for point in args])
        elif len(args) == 2 and isinstance(args[0], Turn):
            self._t = by.joined(args[0]._matrix(), self._shift_of(args[1]))
        elif len(args) == 1:
            self._made_of_one(args[0])
        else:
            self.SetComponents(*args)

    def _made_of_one(self, given: Any) -> None:
        """From a rotation, a shift, another transform, a matrix, or where the twelve are."""
        if isinstance(given, Turn):
            self._t = by.joined(given._matrix(), (0.0, 0.0, 0.0))
        elif isinstance(given, Transform3D):
            self._become(given)
        elif isinstance(given, (Translation3D, DisplacementVector3D)):
            self._t = by.joined(by.IDENTITY, self._shift_of(given))
        elif callable(given):
            self.SetTransformMatrix(given)
        else:
            self.SetComponents(given)

    @staticmethod
    def _shift_of(shift: Any) -> by.Three:
        return shift._d if isinstance(shift, Translation3D) else three_of(shift)

    def _align(self, points: list[by.Three]) -> None:
        one, two, three, *after = points
        found = by.align((one, two, three), (after[0], after[1], after[2]))
        if found.flat:
            sys.stderr.write("Transform3D: Error : zero angle between axes\n")
        if found.unequal:
            sys.stderr.write("Transform3D: Warning: angles between axes are not equal\n")
        self._t = found.motion

    def _numbers(self) -> tuple[float, ...]:
        return self._t

    def _take(self, values: Any) -> None:
        self._t = values

    def _parts(self) -> tuple[by.Matrix, by.Three]:
        return by.separated(self._t)

    def SetTransformMatrix(self, m: Any) -> None:
        """``SetTransformMatrix(m)``: from the first three rows of a matrix."""
        self._take(tuple(float(m(row, column)) for row in range(3) for column in range(4)))

    def GetTransformMatrix(self, m: Any) -> None:
        """``GetTransformMatrix(m)``: into the first three rows of a matrix."""
        for at, value in enumerate(self._t):
            m[at // 4, at % 4] = value

    @typed
    def Rotation(self, kind: Any = None) -> Any:
        """``Rotation()``, or ``Rotation<R>()``: the rotation, in ``Rotation3D`` or the named kind.

        ROOT's template member asks the named rotation class to take this transform's
        nine matrix numbers; ``Rotation<R>()`` is what a program writes for ``RotationZYX``,
        ``EulerAngles``, ``AxisAngle`` or ``Quaternion``.
        """
        rotation = Rotation3D(*self._parts()[0])
        if kind is None:
            return rotation
        if isinstance(kind, str):
            from . import turns

            short = kind.rsplit("::", 1)[-1]
            found = getattr(turns, short, None)
            if not isinstance(found, type) or not issubclass(found, Turn):
                raise TypeError(f"Transform3D.Rotation does not know the rotation {kind!r}")
            kind = found
        if not isinstance(kind, type) or not issubclass(kind, Turn):
            raise TypeError(f"Transform3D.Rotation takes a rotation class, not {kind!r}")
        return kind(rotation)

    def Translation(self) -> Any:
        return Translation3D(*self._parts()[1])

    def GetRotation(self, rotation: Turn) -> None:
        """``GetRotation(r)``: ``r`` set to the rotation, in whatever it is kept in."""
        rotation._become(self.Rotation())

    def GetTranslation(self, vector: Any) -> None:
        """``GetTranslation(v)``: ``v`` set to the shift."""
        vector.SetXYZ(*self._parts()[1])

    def GetDecomposition(self, rotation: Turn, vector: Any) -> None:
        """``GetDecomposition(r, v)``: the rotation and the shift, each into its own."""
        self.GetRotation(rotation)
        self.GetTranslation(vector)

    def Invert(self) -> None:
        inverse = by.invert_affine(self._t)
        if inverse is None:
            sys.stderr.write("Transform3D::inverse error: zero determinant\n")
        else:
            self._t = inverse

    def ApplyInverse(self, what: Any) -> Any:
        """``ApplyInverse(p)``: the point that is moved to ``p``, or the vector turned to it."""
        if isinstance(what, PositionVector3D):
            return what._made(by.move_back(self._t, three_of(what)))
        return what._made(by.turn(by.transposed(self._parts()[0]), three_of(what)))

    def Transform(self, one: Any, other: Any) -> None:
        """``Transform(p1, p2)``: ``p2`` set to ``p1`` moved."""
        other._assign(self(one))

    def __call__(self, what: Any) -> Any:
        if isinstance(what, Plane3D):
            made = Plane3D()
            made._p = by.move_plane(self._t, what._p)
            return made
        if isinstance(what, PositionVector3D):
            return what._made(by.move(self._t, three_of(what)))
        if isinstance(what, (DisplacementVector3D, LorentzVector)):
            return self.Rotation()(what)
        raise TypeError(f"a transform does not move a {type(what).__name__}")

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, Transform3D):
            return Transform3D(*by.multiply_affine(self._t, other._t))
        if isinstance(other, Translation3D):
            matrix, _ = self._parts()
            return Transform3D(*by.joined(matrix, by.move(self._t, other._d)))
        if isinstance(other, Turn):
            return Transform3D(self.Rotation() * other, self.Translation())
        return self(other)

    def __rmul__(self, turn: Turn) -> Any:
        """``r * t``, of a rotation: this and then the turn."""
        matrix = Rotation3D(turn)
        return Transform3D(matrix * self.Rotation(), matrix(self.Translation().Vect()))

    def cxx_write(self, stream: Any) -> None:
        rows_written(stream, self._t, 4)


class Impl:
    """``ROOT::Math::Impl``: the templates the public motions and planes are."""

    Plane3D = Plane3D
    Transform3D = Transform3D
    Translation3D = Translation3D
