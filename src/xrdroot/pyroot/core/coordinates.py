"""GenVector's coordinates: ``Cartesian3D``, ``Polar3D`` and the four-vectors' systems.

A coordinates class is what a vector's ``Coordinates()`` returns and what
``DisplacementVector3D<Cartesian3D<double> >`` is built on: the same three (or
four, or two) numbers under another name, with every other projection worked out
from them. ``Cartesian3D<double>`` keeps x, y and z and answers ``R()`` by taking
a root; ``Polar3D<double>`` keeps r, theta and phi and answers ``X()`` with sines.
The scalar in the template is not part of any answer here, so one class stands for
``<double>``, ``<float>`` and ``<Double32_t>``.

ROOT's own ``operator<<`` writes a coordinates object in its own numbers, which is
what :func:`xrdroot.pyroot.core.genvector._text` does.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

from .genvector import (
    ALIASES,
    DERIVED_2D,
    DERIVED_3D,
    DERIVED_4D,
    SYSTEMS_2D,
    SYSTEMS_3D,
    SYSTEMS_4D,
    _getter,
    _setter,
    _text,
)

__all__ = [
    "Cartesian2D",
    "Polar2D",
    "Cartesian3D",
    "Polar3D",
    "Cylindrical3D",
    "CylindricalEta3D",
    "PxPyPzE4D",
    "PxPyPzM4D",
    "PtEtaPhiE4D",
    "PtEtaPhiM4D",
]

#: What PxPyPz*4D is asked for that a three-vector is not: E² is ROOT's own name for it.
DERIVED_4D.setdefault("E2", lambda x: x[3] * x[3])
for _lower, _upper in (("x", "X"), ("y", "Y"), ("z", "Z"), ("t", "T")):
    DERIVED_4D.setdefault(_lower, DERIVED_4D[_upper])


class _Coordinates:
    """One system's own numbers, and every projection of them the others name."""

    SYSTEM = ""
    NAMES: tuple[str, ...] = ()
    DERIVED: ClassVar[dict[str, Any]] = {}
    SYSTEMS: ClassVar[dict[str, Any]] = {}
    #: How many numbers the system keeps, and which of them may be set by name.
    DIMENSION = 2
    SETTABLE: tuple[str, ...] = ()
    #: The four-vector systems' setters, which reach every system through SetCoordinates.
    CARTESIAN_SETTER = "SetXY"
    IS_4D = False
    #: The numbers the system keeps, in its own coordinates.
    _c: tuple[float, ...] = ()

    def __init__(self, *args: Any) -> None:
        if len(args) == 1 and isinstance(args[0], _Coordinates):
            self._c = tuple(args[0]._c)
        elif len(args) == 1 and not isinstance(args[0], (int, float)):
            self._c = tuple(float(value) for value in args[0])
        else:
            self._c = tuple(float(value) for value in args) if args else (0.0,) * self.DIMENSION
        if len(self._c) != self.DIMENSION:
            raise TypeError(f"{type(self).__name__} takes {self.DIMENSION} numbers, "
                            f"not {len(self._c)}")

    def _cartesian(self) -> Any:
        """The components in the Cartesian system, which is where the projections start."""
        if self.SYSTEM.startswith("Cartesian") or self.SYSTEM == "PxPyPzE4D":
            return self._c
        _, to_cartesian, _ = self.SYSTEMS[self.SYSTEM]
        return to_cartesian(self._c)

    def _set_cartesian(self, x: Any) -> None:
        given = tuple(map(float, x))
        if self.SYSTEM.startswith("Cartesian") or self.SYSTEM == "PxPyPzE4D":
            self._c = given
        else:
            self._c = self.SYSTEMS[self.SYSTEM][2](given)

    def _get(self, name: str) -> float:
        if name in self.NAMES:
            return float(self._c[self.NAMES.index(name)])
        return float(self.DERIVED[name](self._cartesian()))

    def _named(self, name: str) -> tuple[str, int]:
        """Which system holds ``name``, and where - a coordinate, or a word for one."""
        for system, (names, _, _) in self.SYSTEMS.items():
            for at, literal in enumerate(names):
                if literal == name or name in ALIASES.get(literal, ()):
                    return system, at
        raise TypeError(f"{type(self).__name__} has no coordinate {name!r}")

    def _set(self, name: str, value: float) -> None:
        """One number, in whichever system holds it, the rest of that system kept."""
        system, at = self._named(name)
        if system == self.SYSTEM:
            values = list(self._c)
            values[at] = float(value)
            self._c = tuple(values)
            return
        _, to_cartesian, from_cartesian = self.SYSTEMS[system]
        values = list(from_cartesian(self._cartesian()))
        values[at] = float(value)
        self._set_cartesian(to_cartesian(tuple(values)))

    def Coordinates(self) -> Any:
        return self

    def GetCoordinates(self, dest: Any = None) -> Any:
        if dest is not None:
            for index, value in enumerate(self._c):
                dest[index] = value
        return self._c

    def SetCoordinates(self, *values: Any) -> Any:
        if len(values) == 1 and not isinstance(values[0], (int, float)):
            values = tuple(values[0])
        self._c = tuple(float(value) for value in values)
        return self

    def Scale(self, factor: float) -> Any:
        """``Scale(f)``: every Cartesian component times ``f``, as ROOT scales a coordinates."""
        self._set_cartesian(tuple(value * float(factor) for value in self._cartesian()))
        return self

    def Negate(self) -> Any:
        self._set_cartesian(tuple(-value for value in self._cartesian()))
        return self

    def Rotate(self, angle: float) -> Any:
        """``Rotate(angle)``: the plane's rotation, counter-clockwise, in place."""
        x, y = self._cartesian()
        cos, sin = math.cos(float(angle)), math.sin(float(angle))
        self._set_cartesian((x * cos - y * sin, x * sin + y * cos))
        return self

    def _assign(self, other: Any) -> Any:
        """``operator=``: the other's components, converted into this system's own numbers."""
        self._set_cartesian(other._cartesian())
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Coordinates) and self._c == other._c

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __hash__(self) -> int:
        return hash((self.SYSTEM, self._c))

    def __iter__(self) -> Any:
        return iter(self._c)

    def __str__(self) -> str:
        return _text(self._c)

    def __repr__(self) -> str:
        return f"<ROOT.Math.{type(self).__name__} {_text(self._c)}>"


def _dress(cls: Any) -> Any:
    """Add a getter per projection and a setter per settable coordinate."""
    for name in cls.DERIVED:
        if not hasattr(cls, name):
            setattr(cls, name, _getter(name))
    for name in cls.SETTABLE:
        setter = f"Set{name}"
        if not hasattr(cls, setter):
            setattr(cls, setter, _setter(name))
    return cls


def _cartesian_setter(cls: Any) -> Any:
    """``SetXYZ(x, y, z)`` (or ``SetXY``): the Cartesian numbers, in this system."""

    def set_cartesian(self: Any, *values: Any) -> Any:
        if len(values) == 1 and not isinstance(values[0], (int, float)):
            values = tuple(values[0])
        self._set_cartesian(tuple(float(value) for value in values))
        return self

    set_cartesian.__name__ = cls.CARTESIAN_SETTER
    set_cartesian.__doc__ = f"``{cls.CARTESIAN_SETTER}``: Cartesian components, in this system."
    setattr(cls, cls.CARTESIAN_SETTER, set_cartesian)
    return cls


def _templated(cls: Any) -> Any:
    """``Cartesian3D<double>`` is this class: the scalar changes nothing here."""

    def of(cls: Any, scalar: Any) -> Any:
        return cls

    cls.__class_getitem__ = classmethod(of)
    return cls


def _names(systems: dict[str, Any], system: str) -> tuple[str, ...]:
    names: tuple[str, ...] = tuple(systems[system][0])
    return names


class Cartesian2D(_Coordinates):
    """``Cartesian2D``: x and y, as kept."""

    SYSTEM = "Cartesian2D"
    NAMES = _names(SYSTEMS_2D, "Cartesian2D")
    DERIVED = DERIVED_2D
    SYSTEMS = SYSTEMS_2D
    SETTABLE = ("X", "Y", "R", "Phi")
    CARTESIAN_SETTER = "SetXY"


class Polar2D(_Coordinates):
    """``Polar2D``: r and phi, as kept."""

    SYSTEM = "Polar2D"
    NAMES = _names(SYSTEMS_2D, "Polar2D")
    DERIVED = DERIVED_2D
    SYSTEMS = SYSTEMS_2D
    SETTABLE = ("X", "Y", "R", "Phi")
    CARTESIAN_SETTER = "SetXY"


class Cartesian3D(_Coordinates):
    """``Cartesian3D``: x, y and z, as kept."""

    SYSTEM = "Cartesian3D"
    NAMES = _names(SYSTEMS_3D, "Cartesian3D")
    DERIVED = DERIVED_3D
    SYSTEMS = SYSTEMS_3D
    DIMENSION = 3
    SETTABLE = ("X", "Y", "Z", "R", "Rho", "Theta", "Phi", "Eta")
    CARTESIAN_SETTER = "SetXYZ"


class Polar3D(_Coordinates):
    """``Polar3D``: r, theta and phi, as kept."""

    SYSTEM = "Polar3D"
    NAMES = _names(SYSTEMS_3D, "Polar3D")
    DERIVED = DERIVED_3D
    SYSTEMS = SYSTEMS_3D
    DIMENSION = 3
    SETTABLE = ("X", "Y", "Z", "R", "Rho", "Theta", "Phi", "Eta")
    CARTESIAN_SETTER = "SetXYZ"


class Cylindrical3D(_Coordinates):
    """``Cylindrical3D``: rho, z and phi, as kept."""

    SYSTEM = "Cylindrical3D"
    NAMES = _names(SYSTEMS_3D, "Cylindrical3D")
    DERIVED = DERIVED_3D
    SYSTEMS = SYSTEMS_3D
    DIMENSION = 3
    SETTABLE = ("X", "Y", "Z", "R", "Rho", "Theta", "Phi", "Eta")
    CARTESIAN_SETTER = "SetXYZ"


class CylindricalEta3D(_Coordinates):
    """``CylindricalEta3D``: rho, eta and phi, as kept."""

    SYSTEM = "CylindricalEta3D"
    NAMES = _names(SYSTEMS_3D, "CylindricalEta3D")
    DERIVED = DERIVED_3D
    SYSTEMS = SYSTEMS_3D
    DIMENSION = 3
    SETTABLE = ("X", "Y", "Z", "R", "Rho", "Theta", "Phi", "Eta")
    CARTESIAN_SETTER = "SetXYZ"


class _Coordinates4D(_Coordinates):
    """A four-vector's system: four numbers, and every projection a Lorentz vector names."""

    DERIVED = DERIVED_4D
    SYSTEMS = SYSTEMS_4D
    DIMENSION = 4
    IS_4D = True
    SETTABLE = ("Px", "Py", "Pz", "E", "Pt", "M", "Eta", "Phi", "Theta", "T", "X", "Y", "Z")

    def SetPxPyPzE(self, px: float, py: float, pz: float, e: float) -> Any:
        self._set_cartesian((px, py, pz, e))
        return self

    SetXYZT = SetPxPyPzE


class PxPyPzE4D(_Coordinates4D):
    """``PxPyPzE4D``: momentum's three components and the energy, as kept."""

    SYSTEM = "PxPyPzE4D"
    NAMES = _names(SYSTEMS_4D, "PxPyPzE4D")


class PxPyPzM4D(_Coordinates4D):
    """``PxPyPzM4D``: momentum's three components and the mass, as kept."""

    SYSTEM = "PxPyPzM4D"
    NAMES = _names(SYSTEMS_4D, "PxPyPzM4D")


class PtEtaPhiE4D(_Coordinates4D):
    """``PtEtaPhiE4D``: transverse momentum, pseudorapidity, azimuth and energy."""

    SYSTEM = "PtEtaPhiE4D"
    NAMES = _names(SYSTEMS_4D, "PtEtaPhiE4D")


class PtEtaPhiM4D(_Coordinates4D):
    """``PtEtaPhiM4D``: transverse momentum, pseudorapidity, azimuth and mass."""

    SYSTEM = "PtEtaPhiM4D"
    NAMES = _names(SYSTEMS_4D, "PtEtaPhiM4D")


_COORDINATES = (Cartesian2D, Polar2D, Cartesian3D, Polar3D, Cylindrical3D, CylindricalEta3D,
                PxPyPzE4D, PxPyPzM4D, PtEtaPhiE4D, PtEtaPhiM4D)  # fmt: skip

for _kind in _COORDINATES:
    _dress(_kind)
    _cartesian_setter(_kind)
    _templated(_kind)
