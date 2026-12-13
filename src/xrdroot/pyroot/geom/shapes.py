"""The ``TGeo`` solids: each ROOT's parameters, its box, and its surface to draw.

Every shape keeps the numbers ROOT's constructor takes - a name first if
one is given - answers ROOT's getters for them, and hands
:mod:`xrdroot.geom.shapes` those numbers for its surface, tessellated with
the current geometry's ``GetNsegments()``. Its bounding box (``GetDX``,
``GetDY``, ``GetDZ``, ``GetOrigin``) is worked out from the numbers, as
``ComputeBBox`` does it, since a surface of flat facets falls short of a curve.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

import numpy as np

from ...geom import shapes as build
from ...geom.boxes import boxed, hollow_sphere, sector
from ...geom.mesh import Mesh
from ...geom.navigate import BIG, TOLERANCE
from ..core.objects import TNamed
from .changes import changed

__all__ = [
    "TGeoShape", "TGeoBBox", "TGeoArb8", "TGeoTrd1", "TGeoTrd2", "TGeoPara", "TGeoTrap",
    "TGeoGtra", "TGeoTube", "TGeoTubeSeg", "TGeoCtub", "TGeoCone", "TGeoConeSeg",
    "TGeoSphere", "TGeoTorus", "TGeoEltu", "TGeoParaboloid", "TGeoHype",
]  # fmt: skip


def segments() -> int:
    """``gGeoManager->GetNsegments()``: the steps a circle is drawn in."""
    from .manager import current_manager

    return int(current_manager().GetNsegments())


#: The solids whose constructor prints the sizes it was given when one is below zero.
_TOLD = ("TGeoTrd1", "TGeoTrd2")

#: Half the sides of a box, and the middle of it.
Box = tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]


def _segment(rmin: float, rmax: float, phi: list[float]) -> Box:
    """How far a ring's segment from ``phi[0]`` to ``phi[1]`` degrees reaches in x and y."""
    turn = phi[1] - phi[0]
    return sector(rmin, rmax, phi[0], turn if turn >= 0 else turn + 360.0)


def _turned(values: list[float], at: int) -> None:
    """The two angles from ``at`` as ROOT keeps them: the first not below zero, and the
    second past it."""
    values[at] += 360.0 if values[at] < 0 else 0.0
    while values[at + 1] <= values[at]:
        values[at + 1] += 360.0


class TGeoShape(TNamed):
    """``TGeoShape``: a solid, its parameters in ``PARAMETERS`` order, named or not."""

    #: The constructor's numbers, in its order.
    PARAMETERS: ClassVar[tuple[str, ...]] = ()
    #: The values of those left out of a constructor call.
    DEFAULTS: ClassVar[tuple[float, ...]] = ()

    def __init__(self, *args: Any) -> None:
        named = bool(args) and isinstance(args[0], str)
        super().__init__(args[0] if named else "", "")
        values = list(args[1:] if named else args)
        count = len(self.PARAMETERS)
        values += list(self.DEFAULTS[len(values) - count:]) if len(values) < count else []
        self._values = [float(v) for v in values[:count]]
        self._extra = values[count:]
        from .manager import current_manager

        current_manager().AddShape(self)
        if self.ClassName() in _TOLD and min(self._values) < 0:  # ROOT tells of these two alone
            kind = self.ClassName()[4:].lower()
            sizes = (f"{name.lower()}={value:f}" for name, value in
                     zip(self.PARAMETERS, self._values, strict=True))  # fmt: skip
            print(f"{kind} : {', '.join(sizes)}")

    def __getattr__(self, name: str) -> Any:
        if name.startswith("Get") and name[3:].lower() in _lowered(type(self).PARAMETERS):
            at = _lowered(type(self).PARAMETERS).index(name[3:].lower())
            return lambda: self.__dict__["_values"][at]
        raise AttributeError(f"ROOT's {type(self).__name__} has {name}; "
                             f"xrdroot.pyroot's does not yet")  # fmt: skip

    @staticmethod
    def Big() -> float:
        """``TGeoShape::Big``: the distance of a surface that is never met, 1e30."""
        return BIG

    @staticmethod
    def Tolerance() -> float:
        """``TGeoShape::Tolerance``: how near two surfaces are that count as one, 1e-10."""
        return TOLERANCE

    def _mesh(self, steps: int) -> Mesh:
        raise NotImplementedError

    def mesh(self) -> Mesh:
        """The surface, tessellated as the current geometry says."""
        return self._mesh(segments())

    def _box(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        low, high = self._mesh(max(segments(), 360)).extent()
        return 0.5 * (high - low), 0.5 * (high + low)

    def GetName(self) -> str:
        """A shape left unnamed is called what it is."""
        return super().GetName() or self.ClassName()

    def GetDX(self) -> float:
        return float(self._box()[0][0])

    def GetDY(self) -> float:
        return float(self._box()[0][1])

    def GetDZ(self) -> float:
        return float(self._box()[0][2])

    def GetOrigin(self) -> np.ndarray[Any, Any]:
        return self._box()[1]

    def ComputeBBox(self) -> None:
        """``ComputeBBox``: the box is found from the surface whenever it is asked for."""

    def GetNsegments(self) -> int:
        return segments()

    def IsComposite(self) -> bool:
        return False

    def IsAssembly(self) -> bool:
        return False

    def IsRunTimeShape(self) -> bool:
        """``IsRunTimeShape``: whether a size of it, given below zero, is its mother's to say."""
        from .inspecting import is_run_time

        return is_run_time(self)

    def GetMakeRuntimeShape(self, mother: Any, matrix: Any = None) -> Any:
        """``GetMakeRuntimeShape``: the solid with the sizes it was not given, taken from
        ``mother``, or nothing when it has them all or they cannot be found."""
        from .matrices import gGeoIdentity
        from .runtimeshapes import resolved

        return resolved(self, mother, matrix or gGeoIdentity)

    def InspectShape(self) -> None:
        """``InspectShape``: its numbers and its bounding box's, on standard output."""
        from .inspecting import inspected

        print("\n".join(inspected(self)))

    def Draw(self, option: str = "") -> None:
        """``Draw``: the shape alone, in a volume of its own, as ``TGeoPainter::DrawShape``."""
        from .volumes import TGeoVolume

        TGeoVolume(self.GetName(), self).Draw(option)


def _built(builder: Callable[..., Mesh], values: list[float], **keywords: Any) -> Mesh:
    """``builder``'s surface from a shape's numbers, in its constructor's order."""
    return builder(*values, **keywords)


def _lowered(names: tuple[str, ...]) -> list[str]:
    return [name.lower() for name in names]


class TGeoBBox(TGeoShape):
    """``TGeoBBox(dx, dy, dz[, origin])``: a box of half-sides ``dx, dy, dz``."""

    PARAMETERS = ("DX", "DY", "DZ")

    def _mesh(self, steps: int) -> Mesh:
        origin = self._extra[0] if self._extra and self._extra[0] is not None else (0, 0, 0)
        return _built(build.box, self._values, origin=[float(v) for v in origin[:3]])

    def SetBoxDimensions(self, dx: float, dy: float, dz: float, origin: Any = None) -> None:
        self._values = [float(dx), float(dy), float(dz)]
        self._extra = [origin]
        changed()


class TGeoArb8(TGeoShape):
    """``TGeoArb8(dz[, vertices])``: eight corners, set with ``SetVertex(i, x, y)``."""

    PARAMETERS = ("Dz",)

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        given = self._extra[0] if self._extra else None
        self._corners = np.zeros((8, 2)) if given is None else (
            np.asarray(given, dtype=np.float64)[:16].reshape(8, 2))  # fmt: skip

    def SetVertex(self, index: int, x: float, y: float) -> None:
        self._corners[int(index)] = (float(x), float(y))

    def GetVertices(self) -> np.ndarray[Any, Any]:
        return self._corners.reshape(16)

    def _mesh(self, steps: int) -> Mesh:
        return build.arb8(self._values[0], self._corners)


class TGeoTrd1(TGeoShape):
    """``TGeoTrd1(dx1, dx2, dy, dz)``: half-width in x from ``dx1`` at ``-dz`` to ``dx2``."""

    PARAMETERS = ("Dx1", "Dx2", "Dy", "Dz")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.trd1, self._values)


class TGeoTrd2(TGeoShape):
    """``TGeoTrd2(dx1, dx2, dy1, dy2, dz)``: half-widths in x and y changing along z."""

    PARAMETERS = ("Dx1", "Dx2", "Dy1", "Dy2", "Dz")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.trd2, self._values)


class TGeoPara(TGeoShape):
    """``TGeoPara(dx, dy, dz, alpha, theta, phi)``: a parallelepiped."""

    PARAMETERS = ("X", "Y", "Z", "Alpha", "Theta", "Phi")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.para, self._values)


class TGeoTrap(TGeoShape):
    """``TGeoTrap(dz, theta, phi, h1, bl1, tl1, alpha1, h2, bl2, tl2, alpha2)``."""

    PARAMETERS = ("Dz", "Theta", "Phi", "H1", "Bl1", "Tl1", "Alpha1", "H2", "Bl2", "Tl2",
                  "Alpha2")  # fmt: skip

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.trap, self._values)


class TGeoGtra(TGeoShape):
    """``TGeoGtra(dz, theta, phi, twist, h1, bl1, tl1, alpha1, h2, bl2, tl2, alpha2)``."""

    PARAMETERS = ("Dz", "Theta", "Phi", "TwistAngle", "H1", "Bl1", "Tl1", "Alpha1", "H2", "Bl2",
                  "Tl2", "Alpha2")  # fmt: skip

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.gtra, self._values)


class TGeoTube(TGeoShape):
    """``TGeoTube(rmin, rmax, dz)``: a cylinder, hollow inside ``rmin``."""

    PARAMETERS: ClassVar[tuple[str, ...]] = ("Rmin", "Rmax", "Dz")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.tube, self._values, steps=steps)

    def SetTubeDimensions(self, *values: float) -> None:
        self._values[: len(values)] = [float(v) for v in values]


class TGeoTubeSeg(TGeoTube):
    """``TGeoTubeSeg(rmin, rmax, dz, phi1, phi2)``: a tube over ``phi1..phi2`` degrees."""

    PARAMETERS = ("Rmin", "Rmax", "Dz", "Phi1", "Phi2")

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        _turned(self._values, 3)

    def _box(self) -> Box:
        rmin, rmax, dz, *phi = self._values
        return boxed(_segment(rmin, rmax, phi), -dz, dz)


class TGeoCtub(TGeoShape):
    """``TGeoCtub(rmin, rmax, dz, phi1, phi2, lx, ly, lz, tx, ty, tz)``: a tube cut by planes."""

    PARAMETERS = ("Rmin", "Rmax", "Dz", "Phi1", "Phi2", "Nlowx", "Nlowy", "Nlowz", "Nhighx",
                  "Nhighy", "Nhighz")  # fmt: skip

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        _turned(self._values, 3)

    def _mesh(self, steps: int) -> Mesh:
        v = self._values
        return build.ctub(v[0], v[1], v[2], v[3], v[4], v[5:8], v[8:11], steps)

    def _box(self) -> Box:
        """As wide as the segment, and as long as its cut ends make it."""
        low, high = self._mesh(max(segments(), 360)).extent()
        return boxed(_segment(self._values[0], self._values[1], self._values[3:5]), low[2], high[2])


class TGeoCone(TGeoShape):
    """``TGeoCone(dz, rmin1, rmax1, rmin2, rmax2)``: radii changing from ``-dz`` to ``+dz``."""

    PARAMETERS: ClassVar[tuple[str, ...]] = ("Dz", "Rmin1", "Rmax1", "Rmin2", "Rmax2")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.cone, self._values, steps=steps)


class TGeoConeSeg(TGeoCone):
    """``TGeoConeSeg(dz, rmin1, rmax1, rmin2, rmax2, phi1, phi2)``."""

    PARAMETERS = ("Dz", "Rmin1", "Rmax1", "Rmin2", "Rmax2", "Phi1", "Phi2")

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        _turned(self._values, 5)

    def _box(self) -> Box:
        dz, rmin1, rmax1, rmin2, rmax2, *phi = self._values
        return boxed(_segment(min(rmin1, rmin2), max(rmax1, rmax2), phi), -dz, dz)


class TGeoSphere(TGeoShape):
    """``TGeoSphere(rmin, rmax[, theta1, theta2, phi1, phi2])``: a shell, perhaps cut."""

    PARAMETERS = ("Rmin", "Rmax", "Theta1", "Theta2", "Phi1", "Phi2")
    DEFAULTS = (0.0, 180.0, 0.0, 360.0)

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        _turned(self._values, 4)

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.sphere, self._values, steps=steps)

    def _box(self) -> Box:
        rmin, rmax, *angles = self._values
        return hollow_sphere(rmin, rmax, (angles[0], angles[1]), (angles[2], angles[3]))


class TGeoTorus(TGeoShape):
    """``TGeoTorus(r, rmin, rmax[, phi1, dphi])``: a tube bent into a ring."""

    PARAMETERS = ("R", "Rmin", "Rmax", "Phi1", "Dphi")
    DEFAULTS = (0.0, 360.0)

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.torus, self._values, steps=steps)

    def _box(self) -> Box:
        radius, _, rmax, start, turn = self._values
        return boxed(sector(radius - rmax, radius + rmax, start, turn), -rmax, rmax)


class TGeoEltu(TGeoShape):
    """``TGeoEltu(a, b, dz)``: a cylinder of elliptic section."""

    PARAMETERS = ("A", "B", "Dz")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.eltu, self._values, steps=steps)


class TGeoParaboloid(TGeoShape):
    """``TGeoParaboloid(rlo, rhi, dz)``: a paraboloid of revolution, cut at ``+-dz``."""

    PARAMETERS = ("Rlo", "Rhi", "Dz")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.paraboloid, self._values, steps=steps)


class TGeoHype(TGeoShape):
    """``TGeoHype(rin, stin, rout, stout, dz)``: a tube with hyperbolic walls."""

    PARAMETERS = ("Rmin", "StIn", "Rmax", "StOut", "Dz")

    def _mesh(self, steps: int) -> Mesh:
        return _built(build.hype, self._values, steps=steps)
