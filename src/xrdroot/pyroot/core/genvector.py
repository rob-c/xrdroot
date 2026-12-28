"""``ROOT::Math``'s vectors: ``PtEtaPhiMVector``, ``PxPyPzEVector``, ``XYZVector`` and kin.

GenVector keeps a vector in the coordinates it was made in - a
``PtEtaPhiMVector`` holds pt, eta, phi and the mass - so ``M()`` of one is
the mass it was given, not one worked back from a sum of squares, and it
prints in those coordinates, ``(pt,eta,phi,m)``, as ``operator<<`` does.
Here each vector keeps its own four (or three, or two) numbers the same way;
anything asked of it in another system is worked out through Cartesian
components, and a sum of two takes the left one's coordinates, as C++'s
templates do. ROOT's ``Eta`` of a vector along the beam is ``z ± 22756``.
"""

from __future__ import annotations

import functools
import math
import numbers
import operator
from collections.abc import Callable, Mapping
from typing import Any, ClassVar

import numpy as np

__all__ = [
    "LorentzVector",
    "FourVectorColumns",
    "four_vector",
    "PxPyPzEVector",
    "PxPyPzMVector",
    "PtEtaPhiEVector",
    "PtEtaPhiMVector",
    "XYZTVector",
    "XYZTVectorF",
    "DisplacementVector3D",
    "PositionVector3D",
    "XYZVector",
    "XYZVectorF",
    "XYZPoint",
    "XYZPointF",
    "Polar3DVector",
    "Polar3DPoint",
    "Polar3DPointF",
    "RhoEtaPhiVector",
    "RhoEtaPhiPoint",
    "RhoEtaPhiPointF",
    "RhoZPhiVector",
    "RhoZPhiPoint",
    "RhoZPhiPointF",
    "XYVector",
    "XYPoint",
    "Polar2DVector",
    "Polar2DPoint",
    "DisplacementVector2D",
    "PositionVector2D",
    "VectorUtil",
    "etaMax",
]

#: GenVector's ``etaMax``: what ``Eta`` adds to ``z`` along the beam.
ETA_MAX = 22756.0


class _EtaMax:
    """``ROOT::Math::etaMax<T>()``: 22756 cast to any scalar, which is exactly 22756."""

    def __call__(self) -> float:
        return ETA_MAX

    def __getitem__(self, kind: Any) -> _EtaMax:
        del kind
        return self


#: ROOT::Math's ``etaMax`` function template, called with or without its scalar argument.
etaMax = _EtaMax()
#: Where ``CylindricalEta3D`` adjusts ``rho`` to reproduce ``z`` more faithfully.
ETA_BIG = -0.3 * math.log(2.220446049250313e-16)

Quad = tuple[float, float, float, float]


def eta_from(rho: float, z: float) -> float:
    """GenVector's ``Eta_FromRhoZ``."""
    if rho > 0:
        return math.asinh(z / rho)
    if z == 0:
        return 0.0
    return z + ETA_MAX if z > 0 else z - ETA_MAX


def _signed_root(squared: float) -> float:
    return -math.sqrt(-squared) if squared < 0 else math.sqrt(squared)


def _energy(p2: float, m: float) -> float:
    """The energy of momentum squared ``p2`` and mass ``m``; a negative mass is space-like."""
    return math.sqrt(p2 + m * m) if m >= 0 else _signed_root(p2 - m * m)


def _transverse(pt: float, eta: float, phi: float) -> tuple[float, float, float]:
    return pt * math.cos(phi), pt * math.sin(phi), pt * _sinh(eta)


def _sinh(eta: float) -> float:
    """C++'s ``sinh``: an overflow is an infinity, as IEEE arithmetic has it."""
    try:
        return math.sinh(eta)
    except OverflowError:
        return math.copysign(math.inf, eta)


def _cosh(eta: float) -> float:
    """C++'s ``cosh``: an overflow is an infinity."""
    try:
        return math.cosh(eta)
    except OverflowError:
        return math.inf


def _from_pt_eta_phi_e(c: Quad) -> Quad:
    return (*_transverse(c[0], c[1], c[2]), c[3])


def _from_pt_eta_phi_m(c: Quad) -> Quad:
    x, y, z = _transverse(c[0], c[1], c[2])
    return x, y, z, _energy(x * x + y * y + z * z, c[3])


def _from_px_py_pz_m(c: Quad) -> Quad:
    return c[0], c[1], c[2], _energy(c[0] ** 2 + c[1] ** 2 + c[2] ** 2, c[3])


def _mass(x: Quad) -> float:
    return _signed_root(x[3] ** 2 - x[0] ** 2 - x[1] ** 2 - x[2] ** 2)


def _pt2(x: Any) -> Any:
    """GenVector's ``Perp2`` of a four-vector, ``fX*fX + fY*fY``: of numbers, or of columns."""
    return x[0] * x[0] + x[1] * x[1]


def _pt(x: Quad) -> float:
    """GenVector's ``Pt``, the root of ``Perp2`` - not ``hypot``, which rounds differently."""
    return math.sqrt(_pt2(x))


def _phi(x: Quad) -> float:
    return 0.0 if x[0] == 0 and x[1] == 0 else math.atan2(x[1], x[0])


#: Each four-dimensional system: its coordinates' names, to Cartesian, and back.
SYSTEMS_4D: dict[str, tuple[tuple[str, ...], Callable[[Quad], Quad], Callable[[Quad], Quad]]] = {
    "PxPyPzE4D": (("Px", "Py", "Pz", "E"), lambda c: c, lambda x: x),
    "PxPyPzM4D": (("Px", "Py", "Pz", "M"), _from_px_py_pz_m, lambda x: (*x[:3], _mass(x))),
    "PtEtaPhiE4D": (
        ("Pt", "Eta", "Phi", "E"),
        _from_pt_eta_phi_e,
        lambda x: (_pt(x), eta_from(_pt(x), x[2]), _phi(x), x[3]),
    ),
    "PtEtaPhiM4D": (
        ("Pt", "Eta", "Phi", "M"),
        _from_pt_eta_phi_m,
        lambda x: (_pt(x), eta_from(_pt(x), x[2]), _phi(x), _mass(x)),
    ),
}


def _text(values: Any) -> str:
    """How ``operator<<`` writes a vector: its coordinates at six digits, in brackets."""
    return "(" + ",".join(f"{value:g}" for value in values) + ")"


#: The other names each coordinate is asked for by.
ALIASES = {"Pt": ("Rho", "Perp"), "E": ("T", "e", "t"), "M": ("Mag",),
           "Px": ("X", "x"), "Py": ("Y", "y"), "Pz": ("Z", "z"),
           "Rho": ("rho", "Perp"), "Eta": ("eta",), "Phi": ("phi",)}  # fmt: skip


def _p2(x: Quad) -> float:
    return x[0] ** 2 + x[1] ** 2 + x[2] ** 2


#: What a four-vector is asked, from its Cartesian components.
DERIVED_4D: dict[str, Callable[[Quad], float]] = {
    "Px": lambda x: x[0],
    "Py": lambda x: x[1],
    "Pz": lambda x: x[2],
    "E": lambda x: x[3],
    "M": _mass,
    "M2": lambda x: x[3] ** 2 - _p2(x),
    "Mag2": lambda x: x[3] ** 2 - _p2(x),
    "Pt": _pt,
    "Perp2": _pt2,
    "Pt2": _pt2,
    "Eta": lambda x: eta_from(_pt(x), x[2]),
    "Phi": _phi,
    "P": lambda x: math.sqrt(_p2(x)),
    "R": lambda x: math.sqrt(_p2(x)),
    "P2": _p2,
    "Theta": lambda x: 0.0 if _p2(x) == 0 else math.atan2(_pt(x), x[2]),
    "Rapidity": lambda x: 0.5 * math.log((x[3] + x[2]) / (x[3] - x[2])),
    "Mt2": lambda x: x[3] ** 2 - x[2] ** 2,
    "Mt": lambda x: _signed_root(x[3] ** 2 - x[2] ** 2),
    "Et2": lambda x: 0.0 if _p2(x) == 0 else x[3] ** 2 * _pt(x) ** 2 / _p2(x),
    "Et": lambda x: math.copysign(x[3] * _pt(x) / math.sqrt(_p2(x)), x[3]) if _p2(x) else 0.0,
    "Beta": lambda x: math.sqrt(_p2(x)) / x[3],
    "Gamma": lambda x: 1.0 / math.sqrt(1.0 - _p2(x) / x[3] ** 2),
}
for _name, _others in ALIASES.items():
    for _other in _others:
        DERIVED_4D[_other] = DERIVED_4D[_name]
for _name, _others in {"Mag2": ("mag2",), "Perp2": ("perp2",), "Eta": ("eta",),
                       "Phi": ("phi",), "Theta": ("theta",)}.items():  # fmt: skip
    for _other in _others:
        DERIVED_4D[_other] = DERIVED_4D[_name]


@functools.cache
def _own_index(names: tuple[str, ...], name: str) -> int | None:
    """Where ``name`` - or a name it is another word for - is among a system's coordinates."""
    own = [coord for coord in names if coord == name or name in ALIASES.get(coord, ())]
    return names.index(own[0]) if own else None


def _getter(name: str) -> Any:
    def get(self: Any) -> float:
        return float(self._get(name))

    get.__doc__ = f"``{name}()``."
    return get


def _setter(name: str) -> Any:
    def set_(self: Any, value: float) -> None:
        self._set(name, float(value))

    set_.__doc__ = f"``Set{name}(value)``."
    return set_


#: The coordinate systems a vector's own coordinates are the Cartesian ones in.
CARTESIAN = frozenset({"PxPyPzE4D", "Cartesian3D", "Cartesian2D"})


class _Vector:
    """What every GenVector class shares: its own coordinates, and questions answered from them."""

    SYSTEM = ""
    NAMES: tuple[str, ...] = ()
    DERIVED: ClassVar[dict[str, Callable[[Any], float]]] = {}
    SYSTEMS: ClassVar[dict[str, Any]] = {}
    SETTABLE: tuple[str, ...] = ()
    #: How many numbers the vector keeps: 2, 3 or 4, as ROOT's ``Dimension()`` answers.
    DIMENSION = 3
    #: Whether the template's scalar is ``float``, as ``LorentzVector<...4D<float>>`` is.
    SINGLE_PRECISION: ClassVar[bool] = False

    def __init__(self, *args: Any) -> None:
        if len(args) == 1 and isinstance(args[0], _Vector):
            self._set_cartesian(args[0]._cartesian())
        else:
            self._c: Any = tuple(map(float, args)) if args else (0.0,) * len(self.NAMES)

    def _cartesian(self) -> Any:
        """The vector's Cartesian components, worked out from its own."""
        if self.SYSTEM in CARTESIAN:
            return self._c
        return self.SYSTEMS[self.SYSTEM][1](self._c)

    def _set_cartesian(self, x: Any) -> None:
        """Make the vector the one with Cartesian components ``x``, in its own coordinates."""
        given = tuple(map(float, x))
        self._c = given if self.SYSTEM in CARTESIAN else self.SYSTEMS[self.SYSTEM][2](given)

    def _get(self, name: str) -> float:
        at = _own_index(self.NAMES, name)
        if at is not None:
            return float(self._c[at])
        if self.SYSTEM == "CylindricalEta3D":
            return float(_ETA_READS[name](self._c))
        return float(self.DERIVED[name](self._cartesian()))

    def _set(self, name: str, value: float) -> None:
        """One coordinate changed, in whichever system has it, the others there kept."""
        system = self.SYSTEM if name in self.NAMES else self._system_with(name)
        names, to_cartesian, from_cartesian = self.SYSTEMS[system]
        values = list(from_cartesian(self._cartesian()) if system != self.SYSTEM else self._c)
        values[names.index(name)] = value
        if system == self.SYSTEM:
            self._c = tuple(values)
        else:
            self._set_cartesian(to_cartesian(tuple(values)))

    def _system_with(self, name: str) -> str:
        return next(key for key, (names, _, _) in self.SYSTEMS.items() if name in names)

    def Coordinates(self) -> Any:
        return self

    def Dimension(self) -> int:
        """``Dimension()``: how many numbers the vector keeps."""
        return self.DIMENSION

    def Mag2(self) -> float:
        """``Mag2()``: the squared length, three-vector or four-vector."""
        return float(self.DERIVED["Mag2"](self._cartesian()))

    def Perp2(self) -> float:
        """``Perp2()``: the squared transverse length."""
        x = self._cartesian()
        return float(x[0] * x[0] + x[1] * x[1])

    def Unit(self) -> Any:
        """``Unit()``: the same direction at unit length, or the vector itself when it has none."""
        c = self._cartesian()
        length = math.sqrt(sum(value * value for value in c))
        return self._made(tuple(value / length for value in c)) if length else self._made(c)

    def unit(self) -> Any:
        """Floating turn in the vector's plane, keeping the other components."""
        return self.Unit()

    def Rotate(self, angle: float) -> Any:
        """``Rotate(angle)``: turn the vector in its plane, in place."""
        x, y = self._cartesian()[:2]
        cos, sin = math.cos(float(angle)), math.sin(float(angle))
        self._set_cartesian((x * cos - y * sin, x * sin + y * cos, *self._cartesian()[2:]))
        return self

    def SetCoordinates(self, *values: Any) -> Any:
        """``SetCoordinates(x, y, z)`` - or ``(p)``, from as many numbers at ``p``: an array,
        or a pointer into one, ``&v[0]``."""
        if len(values) == 1 and not isinstance(values[0], numbers.Number):
            values = tuple(values[0][index] for index in range(len(self._c)))
        self._c = tuple(float(value) for value in values)
        return self

    def GetCoordinates(self, dest: Any = None) -> Any:
        if dest is not None:
            for index, value in enumerate(self._c):
                dest[index] = value
        return self._c

    def cxx_write(self, stream: Any) -> None:
        """``os << v``, number by number, so that the stream's own precision writes them."""
        for at, value in enumerate(self._c):
            stream << ("," if at else "(") << value
        stream << ")"

    def __str__(self) -> str:
        return _text(self._c)

    def __repr__(self) -> str:
        return f"<ROOT.Math.{type(self).__name__} {_text(self._c)}>"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Vector) and self._c == other._c

    def __hash__(self) -> int:
        return hash(self._c)

    def __iter__(self) -> Any:
        return iter(self._cartesian())

    def __getitem__(self, index: int) -> float:
        return float(self._cartesian()[index])

    def _made(self, x: Any) -> Any:
        """A vector of this class with Cartesian components ``x``, a tuple of floats."""
        made = type(self).__new__(type(self))
        if self.SYSTEM in CARTESIAN:  # the components are the coordinates: kept as they are
            made._c = x
            return made
        made._set_cartesian(x)
        return made

    def __add__(self, other: _Vector) -> Any:
        return self._made(tuple(map(operator.add, self._cartesian(), other._cartesian())))

    def __sub__(self, other: _Vector) -> Any:
        return self._made(tuple(map(operator.sub, self._cartesian(), other._cartesian())))

    def __neg__(self) -> Any:
        return self._made(tuple(map(operator.neg, self._cartesian())))

    def __mul__(self, a: Any) -> Any:
        if isinstance(a, _Vector):
            return self.Dot(a)
        factor = float(a)
        return self._made(tuple(value * factor for value in self._cartesian()))

    def __rmul__(self, a: Any) -> Any:
        return self * a

    def _assign(self, other: _Vector) -> Any:
        """``operator=``: the other vector's numbers, in this vector's own coordinates."""
        self._set_cartesian(other._cartesian())
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __itruediv__(self, a: float) -> Any:
        self._set_cartesian(tuple(value / float(a) for value in self._cartesian()))
        return self

    def __truediv__(self, a: float) -> Any:
        divisor = float(a)
        return self._made(tuple(value / divisor for value in self._cartesian()))

    def __iadd__(self, other: _Vector) -> Any:
        self._set_cartesian(
            tuple(a + b for a, b in zip(self._cartesian(), other._cartesian(), strict=False))
        )
        return self

    def __isub__(self, other: _Vector) -> Any:
        self._set_cartesian(
            tuple(a - b for a, b in zip(self._cartesian(), other._cartesian(), strict=False))
        )
        return self

    def __imul__(self, a: Any) -> Any:
        self._set_cartesian(tuple(value * float(a) for value in self._cartesian()))
        return self

    def Dot(self, other: _Vector) -> float:
        """The Euclidean dot product; a four-vector's is Minkowski's."""
        return float(
            sum(a * b for a, b in zip(self._cartesian(), other._cartesian(), strict=False))
        )


def _dress(cls: Any) -> Any:
    """A vector class given a getter for every question and a setter per own coordinate."""
    for name in cls.DERIVED:
        setattr(cls, name, _getter(name))
    for coord in cls.SETTABLE:
        setattr(cls, f"Set{coord}", _setter(coord))
    return cls


class LorentzVector(_Vector):
    """``ROOT::Math::LorentzVector``: a four-vector in the coordinates it was made in.

    ``LorentzVector["ROOT::Math::PtEtaPhiM4D<double>"]`` is the class of that
    system, as PyROOT spells a template; the named ones below are those.
    """

    SYSTEM = "PxPyPzE4D"
    NAMES = SYSTEMS_4D["PxPyPzE4D"][0]
    DERIVED = DERIVED_4D
    DIMENSION = 4
    SYSTEMS = SYSTEMS_4D
    SETTABLE = ("Px", "Py", "Pz", "E", "M", "Pt", "Eta", "Phi")

    def __class_getitem__(cls, system: Any) -> Any:
        wanted = str(getattr(system, "__name__", system))
        for made in (PxPyPzEVector, PxPyPzMVector, PtEtaPhiEVector, PtEtaPhiMVector):
            if made.SYSTEM in wanted:
                return _single_precision(made) if "4D<float>" in wanted else made
        raise TypeError(f"ROOT::Math has no four-vector coordinates {wanted!r}")

    def SetPxPyPzE(self, px: float, py: float, pz: float, e: float) -> Any:
        self._set_cartesian((px, py, pz, e))
        return self

    SetXYZT = SetPxPyPzE

    def SetX(self, value: float) -> Any:
        """``SetX``: the x component, whichever system the vector is kept in."""
        self._set("Px", float(value))
        return self

    def SetY(self, value: float) -> Any:
        """``SetY``: the y component."""
        self._set("Py", float(value))
        return self

    def SetZ(self, value: float) -> Any:
        """``SetZ``: the z component."""
        self._set("Pz", float(value))
        return self

    def SetT(self, value: float) -> Any:
        """``SetT``: the time component, which GenVector calls the energy."""
        self._set("E", float(value))
        return self

    def Dot(self, other: _Vector) -> float:
        a, b = self._cartesian(), other._cartesian()
        return float(a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2])

    def Vect(self) -> XYZVector:
        x = self._cartesian()
        return XYZVector(x[0], x[1], x[2])

    def BoostToCM(self) -> XYZVector:
        x = self._cartesian()
        return XYZVector(-x[0] / x[3], -x[1] / x[3], -x[2] / x[3])

    def isLightlike(self, tolerance: float = 100 * 2.220446049250313e-16) -> bool:
        x = self._cartesian()
        return bool(abs(x[3] ** 2 - _p2(x)) < tolerance * x[3] ** 2)

    def isTimelike(self) -> bool:
        return self._get("M2") > 0

    def isSpacelike(self) -> bool:
        return self._get("M2") < 0

    def ColinearRapidity(self) -> float:
        x = self._cartesian()
        p = math.sqrt(_p2(x))
        return 0.5 * math.log((x[3] + p) / (x[3] - p))

    def DeltaR(self, other: Any, useRapidity: bool = False) -> float:
        """``DeltaR(v[, useRapidity])``: the distance in eta (or rapidity) and phi."""
        delta = (
            float(self._get("Rapidity") - other.Rapidity())
            if useRapidity
            else float(self._get("Eta") - other.Eta())
        )
        dphi = float(self._get("Phi") - other.Phi())
        if dphi > math.pi or dphi <= -math.pi:
            if dphi > 0.0:
                n = int(dphi / (2.0 * math.pi) + 0.5)
                dphi -= 2.0 * math.pi * n
            else:
                n = int(0.5 - dphi / (2.0 * math.pi))
                dphi += 2.0 * math.pi * n
        result = math.sqrt(delta * delta + dphi * dphi)
        return float(np.float32(result)) if self.SINGLE_PRECISION else result


#: ``LorentzVector``'s lower-case accessors, kept for the old ``TLorentzVector`` spellings:
#: each is the capitalised one of its name here.
LOWER_4D = {
    "x": "Px", "y": "Py", "z": "Pz", "t": "E", "px": "Px", "py": "Py", "pz": "Pz", "e": "E",
    "r": "R", "theta": "Theta", "phi": "Phi", "rho": "Rho", "eta": "Eta", "pt": "Pt",
    "perp2": "Perp2", "mag2": "M2", "mag": "M", "mt": "Mt", "mt2": "Mt2", "energy": "E",
    "mass": "M", "mass2": "M2",
}  # fmt: skip


def _lower(upper: str) -> Any:
    def accessor(self: Any) -> float:
        return float(getattr(self, upper)())

    accessor.__doc__ = f"``{upper}()``, by its lower-case name."
    return accessor


for _name, _upper in LOWER_4D.items():
    setattr(LorentzVector, _name, _lower(_upper))


#: The float-scalar classes ``LorentzVector<...4D<float>>`` names, made once each.
_SINGLE_VECTORS: dict[type, type] = {}


def _single_precision(cls: type) -> type:
    """The class ROOT's ``LorentzVector<...4D<float>>`` names: the same vector, float-valued."""
    if cls not in _SINGLE_VECTORS:
        _SINGLE_VECTORS[cls] = type(f"{cls.__name__}F", (cls,), {"SINGLE_PRECISION": True})
    return _SINGLE_VECTORS[cls]


class PxPyPzEVector(LorentzVector):
    """``PxPyPzEVector``, also ``XYZTVector``: Cartesian momentum and energy."""


class PxPyPzMVector(LorentzVector):
    """``PxPyPzMVector``: Cartesian momentum, and the mass."""

    SYSTEM = "PxPyPzM4D"
    NAMES = SYSTEMS_4D["PxPyPzM4D"][0]


class PtEtaPhiEVector(LorentzVector):
    """``PtEtaPhiEVector``: transverse momentum, pseudorapidity, azimuth and energy."""

    SYSTEM = "PtEtaPhiE4D"
    NAMES = SYSTEMS_4D["PtEtaPhiE4D"][0]


class PtEtaPhiMVector(LorentzVector):
    """``PtEtaPhiMVector``: transverse momentum, pseudorapidity, azimuth and mass."""

    SYSTEM = "PtEtaPhiM4D"
    NAMES = SYSTEMS_4D["PtEtaPhiM4D"][0]


for _made in (LorentzVector, PxPyPzEVector, PxPyPzMVector, PtEtaPhiEVector, PtEtaPhiMVector):
    _dress(_made)

XYZTVector = PxPyPzEVector
XYZTVectorF = PxPyPzEVector

#: How a file spells the class of a four-vector: the coordinate system is the template's.
LORENTZ_SPELLING = "ROOT::Math::LorentzVector<"


def four_vector(classname: str, members: Mapping[str, Any]) -> LorentzVector | None:
    """The ``ROOT::Math::LorentzVector`` a file holds, made from the members it was read as -
    or ``None`` for a class that is not one.

    A collection of four-vectors split into branches reads as a column of each of its
    coordinates, ``fCoordinates.fX`` and the rest in the order the coordinate system keeps
    them, which is the order the vector of that system is made from; ROOT's reader hands a
    macro the vector itself, so that ``track.Pt()`` is GenVector's.
    """
    found = [made for made in (PxPyPzEVector, PxPyPzMVector, PtEtaPhiEVector, PtEtaPhiMVector)
             if made.SYSTEM in classname]  # fmt: skip
    values = [value for name, value in members.items() if name.startswith("fCoordinates.")]
    if not classname.startswith(LORENTZ_SPELLING) or not found or len(values) != 4:
        return None
    return found[0](*values)


#: What a column of Cartesian four-vectors answers all at once, every element to the last bit
#: what :data:`DERIVED_4D` answers of it: its coordinates, and ``Pt`` and ``Perp2``, which are
#: products, a sum and a correctly rounded root in NumPy as in C.
COLUMNAR_4D: dict[str, Callable[[Any], Any]] = {
    "Px": lambda x: x[0],
    "Py": lambda x: x[1],
    "Pz": lambda x: x[2],
    "E": lambda x: x[3],
    "Pt": lambda x: np.sqrt(_pt2(x)),
    "Perp2": _pt2,
    "Pt2": _pt2,
    "perp2": _pt2,
}
for _name, _others in ALIASES.items():
    for _other in _others:
        if _name in COLUMNAR_4D:
            COLUMNAR_4D[_other] = COLUMNAR_4D[_name]


class FourVectorColumns:
    """Many ``PxPyPzEVector``\\ s at once, a NumPy column of each coordinate.

    What a loop asks of each vector it is handed - ``track.Pt()`` - asked of the
    whole column in one go: each method gives the column of what the vectors'
    own methods give, element for element. A method :data:`COLUMNAR_4D` does not
    have is not there, so a loop asking for one runs a vector at a time. The columns
    are anything indexed by coordinate: what is never asked for need not have been read.
    """

    __slots__ = ("_columns",)

    def __init__(self, columns: Any) -> None:
        self._columns = columns

    def __getattr__(self, name: str) -> Callable[[], Any]:
        found = COLUMNAR_4D.get(name)
        if found is None:
            raise AttributeError(f"a column of four-vectors is not asked {name!r} all at once")
        columns = self._columns
        return lambda: found(columns)


# -- three and two dimensions ------------------------------------------------------------------


def _r3(x: Any) -> float:
    return math.sqrt(x[0] ** 2 + x[1] ** 2 + x[2] ** 2)


def _from_polar(c: Any) -> Any:
    r, theta, phi = c
    return (
        r * math.sin(theta) * math.cos(phi),
        r * math.sin(theta) * math.sin(phi),
        r * math.cos(theta),
    )


def _to_polar(x: Any) -> Any:
    r = _r3(x)
    return r, (0.0 if r == 0 else math.atan2(math.hypot(x[0], x[1]), x[2])), _phi(x)


def _cylindrical_z(rho: float, eta: float) -> float:
    """``CylindricalEta3D::Z()``: along the beam the eta itself stands for z."""
    if rho > 0:
        return rho * _sinh(eta)
    if eta == 0:
        return 0.0
    return eta - ETA_MAX if eta > 0 else eta + ETA_MAX


def _cylindrical_r(rho: float, eta: float) -> float:
    """``CylindricalEta3D::R()``: along the beam the eta past etaMax is rho's part."""
    if rho > 0:
        return rho * _cosh(eta)
    if eta > ETA_MAX:
        return eta - ETA_MAX
    if eta < -ETA_MAX:
        return -eta - ETA_MAX
    return 0.0


def _eta_x(c: Any) -> float:
    return float(c[0] * math.cos(c[2]))


def _eta_y(c: Any) -> float:
    return float(c[0] * math.sin(c[2]))


def _eta_z(c: Any) -> float:
    return _cylindrical_z(c[0], c[1])


def _eta_r(c: Any) -> float:
    return _cylindrical_r(c[0], c[1])


def _eta_mag2(c: Any) -> float:
    radius = _cylindrical_r(c[0], c[1])
    return radius * radius


def _eta_perp2(c: Any) -> float:
    return float(c[0] * c[0])


def _eta_theta(c: Any) -> float:
    rho, eta, _ = c
    if rho > 0:
        return math.pi if eta < -700 else 2.0 * math.atan(math.exp(-eta))
    return 0.0 if eta >= 0 else math.pi


#: What GenVector's cylindrical-eta coordinates answer beyond their own coordinates.
_ETA_READS: dict[str, Callable[[Any], float]] = {
    "X": _eta_x,
    "x": _eta_x,
    "Y": _eta_y,
    "y": _eta_y,
    "Z": _eta_z,
    "z": _eta_z,
    "R": _eta_r,
    "r": _eta_r,
    "Mag": _eta_r,
    "Mag2": _eta_mag2,
    "mag2": _eta_mag2,
    "Perp2": _eta_perp2,
    "perp2": _eta_perp2,
    "Theta": _eta_theta,
    "theta": _eta_theta,
}


def _from_rho_eta_phi(c: Any) -> Any:
    return _eta_x(c), _eta_y(c), _cylindrical_z(c[0], c[1])


def _to_rho_eta_phi(x: Any) -> Any:
    rho = math.hypot(x[0], x[1])
    eta = eta_from(rho, x[2])
    if abs(eta) > ETA_BIG:
        rho *= x[2] / _cylindrical_z(rho, eta)
    return rho, eta, _phi(x)


#: Each three-dimensional system: its coordinates' names, to Cartesian, and back.
SYSTEMS_3D: dict[str, Any] = {
    "Cartesian3D": (("X", "Y", "Z"), lambda c: c, lambda x: x),
    "Polar3D": (("R", "Theta", "Phi"), _from_polar, _to_polar),
    "CylindricalEta3D": (("Rho", "Eta", "Phi"), _from_rho_eta_phi, _to_rho_eta_phi),
    "Cylindrical3D": (
        ("Rho", "Z", "Phi"),
        lambda c: (c[0] * math.cos(c[2]), c[0] * math.sin(c[2]), c[1]),
        lambda x: (math.hypot(x[0], x[1]), x[2], _phi(x)),
    ),
}

#: What a three-vector is asked, from its Cartesian components.
DERIVED_3D: dict[str, Callable[[Any], float]] = {
    "X": lambda x: x[0],
    "Y": lambda x: x[1],
    "Z": lambda x: x[2],
    "R": _r3,
    "Mag2": lambda x: x[0] * x[0] + x[1] * x[1] + x[2] * x[2],  # as ROOT sums it: no root
    "Rho": lambda x: math.hypot(x[0], x[1]),
    "Perp2": lambda x: x[0] ** 2 + x[1] ** 2,
    "Eta": lambda x: eta_from(math.hypot(x[0], x[1]), x[2]),
    "Phi": _phi,
    "Theta": lambda x: _to_polar(x)[1],
}
for _name, _others in {"X": ("x",), "Y": ("y",), "Z": ("z",), "R": ("Mag", "r"),
                       "Rho": ("Perp", "rho"), "Mag2": ("mag2",), "Perp2": ("perp2",),
                       "Eta": ("eta",), "Phi": ("phi",), "Theta": ("theta",)}.items():  # fmt: skip
    for _other in _others:
        DERIVED_3D[_other] = DERIVED_3D[_name]


class DisplacementVector3D(_Vector):
    """``ROOT::Math::DisplacementVector3D``: a vector in space, in its own coordinates."""

    SYSTEM = "Cartesian3D"
    NAMES = SYSTEMS_3D["Cartesian3D"][0]
    DERIVED = DERIVED_3D
    SYSTEMS = SYSTEMS_3D
    SETTABLE = ("X", "Y", "Z", "R", "Theta", "Phi", "Rho", "Eta")

    def __class_getitem__(cls, system: Any) -> Any:
        wanted = str(getattr(system, "__name__", system))
        found = {"Polar3D": Polar3DVector, "CylindricalEta3D": RhoEtaPhiVector,
                 "Cylindrical3D": RhoZPhiVector, "Cartesian3D": XYZVector}  # fmt: skip
        for key in ("CylindricalEta3D", "Cylindrical3D", "Polar3D", "Cartesian3D"):
            if key in wanted:
                return found[key]
        raise TypeError(f"ROOT::Math has no three-vector coordinates {wanted!r}")

    def Unit(self) -> Any:
        c = self._cartesian()
        length = math.sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2])
        return self._made((c[0] / length, c[1] / length, c[2] / length) if length > 0 else c)

    def Cross(self, other: _Vector) -> Any:
        a, b = self._cartesian(), other._cartesian()
        return self._made((a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
                           a[0] * b[1] - a[1] * b[0]))  # fmt: skip

    def SetXYZ(self, x: float, y: float, z: float) -> Any:
        self._set_cartesian((x, y, z))
        return self


class XYZVector(DisplacementVector3D):
    """``XYZVector``: Cartesian components."""


class PositionVector3D(DisplacementVector3D):
    """``ROOT::Math::PositionVector3D``: a point in space, which here is a vector."""

    def __class_getitem__(cls, system: Any) -> Any:
        wanted = str(getattr(system, "__name__", system))
        found = {
            "Polar3D": Polar3DPoint,
            "CylindricalEta3D": RhoEtaPhiPoint,
            "Cylindrical3D": RhoZPhiPoint,
            "Cartesian3D": XYZPoint,
        }
        for key in ("CylindricalEta3D", "Cylindrical3D", "Polar3D", "Cartesian3D"):
            if key in wanted:
                return found[key]
        raise TypeError(f"ROOT::Math has no point coordinates {wanted!r}")


class XYZPoint(PositionVector3D):
    """``XYZPoint``: a point, in Cartesian components."""


class Polar3DPoint(PositionVector3D):
    """``Polar3DPoint``: a point in spherical coordinates ``(R, Theta, Phi)``."""

    SYSTEM = "Polar3D"
    NAMES = SYSTEMS_3D["Polar3D"][0]


class RhoEtaPhiPoint(PositionVector3D):
    """``RhoEtaPhiPoint``: a point in cylindrical-eta coordinates ``(Rho, Eta, Phi)``."""

    SYSTEM = "CylindricalEta3D"
    NAMES = SYSTEMS_3D["CylindricalEta3D"][0]


class RhoZPhiPoint(PositionVector3D):
    """``RhoZPhiPoint``: a point in cylindrical coordinates ``(Rho, Z, Phi)``."""

    SYSTEM = "Cylindrical3D"
    NAMES = SYSTEMS_3D["Cylindrical3D"][0]


XYZPointF = XYZPoint
Polar3DPointF = Polar3DPoint
RhoEtaPhiPointF = RhoEtaPhiPoint
RhoZPhiPointF = RhoZPhiPoint


class Polar3DVector(DisplacementVector3D):
    """``Polar3DVector``: length, polar angle and azimuth."""

    SYSTEM = "Polar3D"
    NAMES = SYSTEMS_3D["Polar3D"][0]


class RhoEtaPhiVector(DisplacementVector3D):
    """``RhoEtaPhiVector``: transverse length, pseudorapidity and azimuth."""

    SYSTEM = "CylindricalEta3D"
    NAMES = SYSTEMS_3D["CylindricalEta3D"][0]


class RhoZPhiVector(DisplacementVector3D):
    """``RhoZPhiVector``: transverse length, z and azimuth."""

    SYSTEM = "Cylindrical3D"
    NAMES = SYSTEMS_3D["Cylindrical3D"][0]


XYZVectorF = XYZVector

#: The two-dimensional systems.
SYSTEMS_2D: dict[str, Any] = {
    "Cartesian2D": (("X", "Y"), lambda c: c, lambda x: x),
    "Polar2D": (
        ("R", "Phi"),
        lambda c: (c[0] * math.cos(c[1]), c[0] * math.sin(c[1])),
        lambda x: (math.hypot(x[0], x[1]), _phi(x)),
    ),
}
DERIVED_2D: dict[str, Callable[[Any], float]] = {
    "X": lambda x: x[0],
    "Y": lambda x: x[1],
    "R": lambda x: math.hypot(x[0], x[1]),
    "Mag2": lambda x: x[0] ** 2 + x[1] ** 2,
    "Phi": _phi,
}
for _name, _others in {"X": ("x",), "Y": ("y",), "R": ("r",), "Mag2": ("mag2",),
                       "Phi": ("phi",)}.items():  # fmt: skip
    for _other in _others:
        DERIVED_2D[_other] = DERIVED_2D[_name]


class XYVector(_Vector):
    """``XYVector``: a vector in the plane, Cartesian."""

    DIMENSION = 2
    SYSTEM = "Cartesian2D"
    NAMES = SYSTEMS_2D["Cartesian2D"][0]
    DERIVED = DERIVED_2D
    SYSTEMS = SYSTEMS_2D
    SETTABLE = ("X", "Y", "R", "Phi")

    def SetXY(self, x: float, y: float) -> Any:
        """``SetXY(x, y)``: both Cartesian components of a two-vector."""
        self._set_cartesian((float(x), float(y)))
        return self

    def Unit(self) -> Any:
        length = math.hypot(*self._cartesian())
        return self / length if length > 0 else self._made(self._cartesian())


class Polar2DVector(XYVector):
    """``Polar2DVector``: length and azimuth."""

    SYSTEM = "Polar2D"
    NAMES = SYSTEMS_2D["Polar2D"][0]


XYPoint = XYVector
Polar2DPoint = Polar2DVector


class DisplacementVector2D(XYVector):
    """``DisplacementVector2D``: a vector in the plane, in the coordinates a template names."""

    def __class_getitem__(cls, system: Any) -> Any:
        wanted = str(getattr(system, "__name__", system))
        if "Polar2D" in wanted:
            return Polar2DVector
        if "Cartesian2D" in wanted:
            return XYVector
        raise TypeError(f"ROOT::Math has no two-vector coordinates {wanted!r}")


class PositionVector2D(XYVector):
    """``PositionVector2D``: a point in the plane, in the coordinates a template names."""

    def __class_getitem__(cls, system: Any) -> Any:
        wanted = str(getattr(system, "__name__", system))
        if "Polar2D" in wanted:
            return Polar2DVector
        if "Cartesian2D" in wanted:
            return XYVector
        raise TypeError(f"ROOT::Math has no point coordinates {wanted!r}")


for _kind in (DisplacementVector3D, XYZVector, PositionVector3D, XYZPoint, Polar3DVector,
              Polar3DPoint, RhoEtaPhiVector, RhoEtaPhiPoint, RhoZPhiVector, RhoZPhiPoint,
              XYVector, Polar2DVector, DisplacementVector2D, PositionVector2D):  # fmt: skip
    _dress(_kind)


def _three(v: Any) -> tuple[float, float, float]:
    """A vector's Cartesian components, in whatever spelling its class gives them."""
    from .rotations.components import three_of

    return three_of(v)


def _made_like(v: Any, components: tuple[float, float, float]) -> Any:
    """A vector of ``v``'s class with these Cartesian components."""
    if isinstance(v, _Vector):
        return v._made(components)
    return type(v)(*components)


def _rotate_by_matrix(v: Any, matrix: Any) -> Any:
    """``VectorUtil::Rotate(v, rot)``: the matrix's ``(i, j)`` elements applied to ``v``."""
    x, y, z = _three(v)
    return _made_like(
        v,
        (
            matrix(0, 0) * x + matrix(0, 1) * y + matrix(0, 2) * z,
            matrix(1, 0) * x + matrix(1, 1) * y + matrix(1, 2) * z,
            matrix(2, 0) * x + matrix(2, 1) * y + matrix(2, 2) * z,
        ),
    )


def _axis_row0(
    dx: float, dy: float, dz: float, sin_a: float, cos_a: float
) -> tuple[float, float, float]:
    one = 1.0 - cos_a
    return one * dx * dx + cos_a, one * dx * dy - sin_a * dz, one * dx * dz + sin_a * dy


def _axis_row1(
    dx: float, dy: float, dz: float, sin_a: float, cos_a: float
) -> tuple[float, float, float]:
    one = 1.0 - cos_a
    return one * dy * dx + sin_a * dz, one * dy * dy + cos_a, one * dy * dz - sin_a * dx


def _axis_row2(
    dx: float, dy: float, dz: float, sin_a: float, cos_a: float
) -> tuple[float, float, float]:
    one = 1.0 - cos_a
    return one * dz * dx - sin_a * dy, one * dz * dy + sin_a * dx, one * dz * dz + cos_a


def _rotate_about_axis(v: Any, alpha: Any, axis: Any) -> Any:
    """``VectorUtil::Rotate(v, alpha, axis)``: Rodrigues's matrix for that axis and angle."""
    x, y, z = _three(v)
    if math.fmod(alpha, 2.0 * math.pi) == 0.0:
        return _made_like(v, (x, y, z))
    ax, ay, az = _three(axis)
    length = math.sqrt(ax * ax + ay * ay + az * az)
    if length == 0.0:
        raise ValueError("Axis Vector has zero magnitude")
    sin_a, cos_a = math.sin(alpha), math.cos(alpha)
    dx, dy, dz = ax / length, ay / length, az / length
    row0 = _axis_row0(dx, dy, dz, sin_a, cos_a)
    row1 = _axis_row1(dx, dy, dz, sin_a, cos_a)
    row2 = _axis_row2(dx, dy, dz, sin_a, cos_a)
    return _made_like(
        v,
        (
            row0[0] * x + row0[1] * y + row0[2] * z,
            row1[0] * x + row1[1] * y + row1[2] * z,
            row2[0] * x + row2[1] * y + row2[2] * z,
        ),
    )


def _boosted(v: Any, bx: float, by: float, bz: float) -> Any:
    """``VectorUtil::boost``: ``v`` boosted by the velocity ``b``, as ``TLorentzVector`` is."""
    from .vectors import boosted

    return v._made(boosted((bx, by, bz), tuple(v._cartesian())))


class VectorUtil:
    """``ROOT::Math::VectorUtil``: what is asked of two vectors at once."""

    @staticmethod
    def DeltaPhi(v1: Any, v2: Any) -> float:
        dphi = float(v2.Phi() - v1.Phi())
        if dphi > math.pi:
            dphi -= 2.0 * math.pi
        elif dphi <= -math.pi:
            dphi += 2.0 * math.pi
        return dphi

    @staticmethod
    def DeltaR2(v1: Any, v2: Any) -> float:
        dphi = VectorUtil.DeltaPhi(v1, v2)
        deta = float(v2.Eta() - v1.Eta())
        return dphi * dphi + deta * deta

    @staticmethod
    def DeltaR(v1: Any, v2: Any) -> float:
        return math.sqrt(VectorUtil.DeltaR2(v1, v2))

    @staticmethod
    def DeltaR2RapidityPhi(v1: Any, v2: Any) -> float:
        dphi = VectorUtil.DeltaPhi(v1, v2)
        drap = float(v2.Rapidity() - v1.Rapidity())
        return dphi * dphi + drap * drap

    @staticmethod
    def DeltaRapidityPhi(v1: Any, v2: Any) -> float:
        return math.sqrt(VectorUtil.DeltaR2RapidityPhi(v1, v2))

    @staticmethod
    def CosTheta(v1: Any, v2: Any) -> float:
        ax, ay, az = _three(v1)
        bx, by, bz = _three(v2)
        ptot2 = (ax * ax + ay * ay + az * az) * (bx * bx + by * by + bz * bz)
        if ptot2 <= 0.0:
            return 0.0
        arg = (ax * bx + ay * by + az * bz) / math.sqrt(ptot2)
        return min(1.0, max(-1.0, arg))

    @staticmethod
    def Angle(v1: Any, v2: Any) -> float:
        return math.acos(VectorUtil.CosTheta(v1, v2))

    @staticmethod
    def ProjVector(v: Any, u: Any) -> Any:
        ux, uy, uz = _three(u)
        mag_u2 = ux * ux + uy * uy + uz * uz
        if mag_u2 == 0.0:
            return _made_like(v, (0.0, 0.0, 0.0))
        d = float(v.Dot(u)) / mag_u2
        return _made_like(v, (ux * d, uy * d, uz * d))

    @staticmethod
    def PerpVector(v: Any, u: Any) -> Any:
        return v - VectorUtil.ProjVector(v, u)

    @staticmethod
    def Perp2(v: Any, u: Any) -> float:
        ux, uy, uz = _three(u)
        mag_u2 = ux * ux + uy * uy + uz * uz
        prjvu = float(v.Dot(u))
        mag_v2 = float(v.Dot(v))
        return mag_v2 - prjvu * prjvu / mag_u2 if mag_u2 > 0.0 else mag_v2

    @staticmethod
    def Perp(v: Any, u: Any) -> float:
        return math.sqrt(VectorUtil.Perp2(v, u))

    @staticmethod
    def InvariantMass2(v1: Any, v2: Any) -> float:
        ee = float(v1.E() + v2.E())
        xx = float(v1.X() + v2.X())
        yy = float(v1.Y() + v2.Y())
        zz = float(v1.Z() + v2.Z())
        return ee * ee - xx * xx - yy * yy - zz * zz

    @staticmethod
    def InvariantMass(v1: Any, v2: Any) -> float:
        mm2 = VectorUtil.InvariantMass2(v1, v2)
        return -math.sqrt(-mm2) if mm2 < 0.0 else math.sqrt(mm2)

    @staticmethod
    def RotateX(v: Any, alpha: float) -> Any:
        x, y, z = _three(v)
        if math.fmod(alpha, 2.0 * math.pi) == 0.0:
            return _made_like(v, (x, y, z))
        sina, cosa = math.sin(alpha), math.cos(alpha)
        return _made_like(v, (x, y * cosa - z * sina, z * cosa + y * sina))

    @staticmethod
    def RotateY(v: Any, alpha: float) -> Any:
        x, y, z = _three(v)
        if math.fmod(alpha, 2.0 * math.pi) == 0.0:
            return _made_like(v, (x, y, z))
        sina, cosa = math.sin(alpha), math.cos(alpha)
        return _made_like(v, (x * cosa + z * sina, y, z * cosa - x * sina))

    @staticmethod
    def RotateZ(v: Any, alpha: float) -> Any:
        x, y, z = _three(v)
        if math.fmod(alpha, 2.0 * math.pi) == 0.0:
            return _made_like(v, (x, y, z))
        sina, cosa = math.sin(alpha), math.cos(alpha)
        return _made_like(v, (x * cosa - y * sina, y * cosa + x * sina, z))

    @staticmethod
    def Rotate(v: Any, alpha: Any, axis: Any = None) -> Any:
        if axis is None:
            return _rotate_by_matrix(v, alpha)
        return _rotate_about_axis(v, alpha, axis)

    @staticmethod
    def Mult(m: Any, v: Any) -> Any:
        x, y, z = _three(v)
        return _made_like(
            v,
            (
                m(0, 0) * x + m(0, 1) * y + m(0, 2) * z,
                m(1, 0) * x + m(1, 1) * y + m(1, 2) * z,
                m(2, 0) * x + m(2, 1) * y + m(2, 2) * z,
            ),
        )

    @staticmethod
    def boost(v: Any, b: Any) -> Any:
        """``boost(v, b)``: ``v`` boosted by the velocity ``b``, a three-vector."""
        x, y, z = _three(b)
        return _boosted(v, x, y, z)

    @staticmethod
    def boostX(v: Any, beta: float) -> Any:
        """``boostX(v, beta)``: ``v`` boosted along x at speed ``beta``."""
        return _boosted(v, float(beta), 0.0, 0.0)

    @staticmethod
    def boostY(v: Any, beta: float) -> Any:
        """``boostY(v, beta)``: ``v`` boosted along y at speed ``beta``."""
        return _boosted(v, 0.0, float(beta), 0.0)

    @staticmethod
    def boostZ(v: Any, beta: float) -> Any:
        """``boostZ(v, beta)``: ``v`` boosted along z at speed ``beta``."""
        return _boosted(v, 0.0, 0.0, float(beta))
