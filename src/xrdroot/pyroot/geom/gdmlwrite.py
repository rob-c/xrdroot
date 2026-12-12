"""The geometry being built, as plain GDML data: what ``TGeoManager::Export`` writes.

``TGeoManager::Export`` hands a geometry to ``TGDMLWrite`` when the file
asked for is a ``.gdml`` one, and to the ROOT file writer otherwise. This
module is the first half of that: it goes through the manager as ROOT does -
its matrices, its materials, then the tree of volumes from the top one - and
gives each thing the name, the numbers and the order ROOT's writer gives it,
in the plain :class:`~xrdroot.geom.gdml.Geometry` the GDML reader of
``geom.gdml`` takes back.

A solid GDML has no element for is refused by name rather than written as
something else: ROOT leaves the volume out and says so, which would be a
plausible-looking file that is not the geometry.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...geom.gdml import (
    BorderSurface,
    Element,
    Geometry,
    Isotope,
    Material,
    Matrix,
    OpticalSurface,
    Placement,
    SkinSurface,
    Solid,
    Volume,
    write,
)
from ..core.messages import Info
from .matrices import TGeoHMatrix, TGeoScale

__all__ = ["geometry_of", "to_gdml", "written_shapes"]

#: What a name loses to be one XML has: ``TGDMLWrite::GenName``'s list of them.
REFUSED = re.compile(r"[$:@%&/+;{}()\[\]]")
#: How many times a name changed for that is told of.
TOLD = 5


def _doubled(*names: str) -> Callable[[Any], tuple[float, ...]]:
    """A solid all of whose numbers are lengths along its axes, which GDML has whole."""
    return lambda shape: tuple(2 * getattr(shape, f"Get{name}")() for name in names)


def _round(shape: Any) -> tuple[float, float]:
    """Where a segment starts, and how far round it goes."""
    return shape.GetPhi1(), shape.GetPhi2() - shape.GetPhi1()


def _radii(shape: Any) -> tuple[float, ...]:
    return (shape.GetRmin1(), shape.GetRmax1(), shape.GetRmin2(), shape.GetRmax2(),
            2 * shape.GetDz())  # fmt: skip


def _tube(shape: Any) -> tuple[float, ...]:
    return shape.GetRmin(), shape.GetRmax(), 2 * shape.GetDz()


def _cut(shape: Any) -> tuple[float, ...]:
    ends = (f"GetN{end}{axis}" for end in ("low", "high") for axis in "xyz")
    return (*_tube(shape), *_round(shape), *(getattr(shape, name)() for name in ends))


def _trap(shape: Any) -> tuple[float, ...]:
    ends = [(2 * getattr(shape, f"GetH{end}")(), 2 * getattr(shape, f"GetBl{end}")(),
             2 * getattr(shape, f"GetTl{end}")(), getattr(shape, f"GetAlpha{end}")())
            for end in "12"]  # fmt: skip
    return 2 * shape.GetDz(), shape.GetTheta(), shape.GetPhi(), *ends[0], *ends[1]


#: Each shape GDML has a solid for: the class, the GDML element, and a reader of the shape's
#: numbers - ``(shape)`` giving ``params`` in the GDML reader's order.
_SHAPES: dict[str, tuple[str, Callable[[Any], tuple[float, ...]]]] = {
    "TGeoBBox": ("box", _doubled("DX", "DY", "DZ")),
    "TGeoTube": ("tube", lambda s: (*_tube(s), 0.0, 360.0)),
    "TGeoTubeSeg": ("tube", lambda s: (*_tube(s), *_round(s))),
    "TGeoCtub": ("cutTube", _cut),
    "TGeoCone": ("cone", lambda s: (*_radii(s), 0.0, 360.0)),
    "TGeoConeSeg": ("cone", lambda s: (*_radii(s), *_round(s))),
    "TGeoTrd1": ("trd", _doubled("Dx1", "Dx2", "Dy", "Dy", "Dz")),
    "TGeoTrd2": ("trd", _doubled("Dx1", "Dx2", "Dy1", "Dy2", "Dz")),
    "TGeoTrap": ("trap", _trap),
    "TGeoPara": ("para", lambda s: (*_doubled("X", "Y", "Z")(s), s.GetAlpha(), s.GetTheta(),
                                    s.GetPhi())),
    "TGeoSphere": ("sphere", lambda s: (s.GetRmin(), s.GetRmax(), *_round(s), s.GetTheta1(),
                                        s.GetTheta2() - s.GetTheta1())),
    "TGeoTorus": ("torus", lambda s: (s.GetR(), s.GetRmin(), s.GetRmax(), s.GetPhi1(),
                                      s.GetDphi())),
    "TGeoEltu": ("eltube", lambda s: (s.GetA(), s.GetB(), s.GetDz())),
    "TGeoHype": ("hype", lambda s: (s.GetRmin(), s.GetStIn(), s.GetRmax(), s.GetStOut(),
                                    2 * s.GetDz())),
    "TGeoParaboloid": ("paraboloid", lambda s: (s.GetRlo(), s.GetRhi(), s.GetDz())),
    "TGeoPcon": ("polycone", lambda s: (s.GetPhi1(), s.GetDphi())),
    "TGeoPgon": ("polyhedra", lambda s: (s.GetPhi1(), s.GetDphi(), s.GetNedges())),
    "TGeoXtru": ("xtru", lambda s: ()),
}  # fmt: skip
#: What ``written_shapes`` answers: the ROOT class names GDML has a solid for.
written_shapes = tuple(_SHAPES)
#: GDML's word for each ``TGeoBoolNode::EGeoBoolType``.
BOOLEANS = ("union", "intersection", "subtraction")


def to_gdml(manager: Any, filename: str, digits: int) -> None:
    """``TGDMLWrite::WriteGDMLfile``: the file, and what is said while it is written."""
    began = int(time.time())
    Info("TGDMLWrite::WriteGDMLfile", "Geant4 compatibility mode set")
    Info("TGDMLWrite::WriteGDMLfile",
         "Potentially slow with incremental suffix naming convention set")  # fmt: skip
    geometry = geometry_of(manager)
    took = int(time.time()) - began
    Info("TGDMLWrite::WriteGDMLfile", f"Exporting time: {took or '< 1'} s")
    write(filename, geometry, digits)
    Info("TGDMLWrite::WriteGDMLfile", f"File {filename} saved")


def geometry_of(manager: Any) -> Geometry:
    """The manager's tables as ``geom.gdml``'s plain data, ready to be written."""
    top = manager.GetTopVolume()
    if top is None:
        raise UnsupportedFeatureError(
            "TGeoManager::Export writes a geometry that has been closed, and this one has no "
            "top volume; call CloseGeometry, or SetTopVolume, before exporting it"
        )
    return _Exporter(manager).of(top)


class _Exporter:
    """One geometry on its way into a file, and the name each thing has there."""

    def __init__(self, manager: Any) -> None:
        self.manager = manager
        self.geometry = Geometry(setup="default")
        #: The name each object has been given, by what it is.
        self.names: dict[int, str] = {}
        self.given: dict[str, int] = {}
        self.told = 0

    def of(self, top: Any) -> Geometry:
        geometry, manager = self.geometry, self.manager
        for matrix in manager.GetListOfGDMLMatrices():
            values = tuple(matrix.Get(row, column) for row in range(matrix.GetRows())
                           for column in range(matrix.GetCols()))  # fmt: skip
            name = matrix.GetName()
            geometry.matrices[name] = Matrix(name, matrix.GetCols(), values)
        geometry.constants = dict(sorted(manager._constants.items()))
        Info("TGDMLWrite::ExtractMaterials", "Extracting materials")
        for material in manager.GetListOfMaterials():
            self.material(material)
        Info("TGDMLWrite::ExtractMaterials", f"{len(geometry.materials)} materials added")
        Info("TGDMLWrite::WriteGDMLfile", "Extracting volumes")
        geometry.world = self.names[id(top)] = top.GetName()
        self.volume(top)
        placed = sum(len(volume.placements) for volume in geometry.volumes.values())
        Info("TGDMLWrite::WriteGDMLfile", f"{len(geometry.solids)} solids added")
        Info("TGDMLWrite::WriteGDMLfile", f"{len(geometry.volumes)} volumes added")
        Info("TGDMLWrite::WriteGDMLfile", f"{placed} physvolumes added")
        self.surfaces()
        return geometry

    def name(self, thing: Any) -> str:
        """``GenName``: its name with what XML refuses left out, and a number after one that
        has been given already."""
        said = thing.GetName()
        name = REFUSED.sub("", said.replace("$", "").replace(" ", "_")).replace("_refl", "")
        name = "O" + name[1:] if name[:1].isdigit() else name
        if name != said:
            self.renamed()
        count = self.given.get(name, 0)
        self.given[name] = count + 1
        self.names[id(thing)] = f"{name}0x{count}" if count else name
        return self.names[id(thing)]

    def renamed(self) -> None:
        if self.told < TOLD:
            Info("TGDMLWrite::GenName", "WARNING! Name of the object was changed because it "
                                        "failed to comply with NCNAME xml datatype restrictions.")
        elif self.told == TOLD:
            Info("TGDMLWrite::GenName", "WARNING! Probably more names are going to be changed to "
                                        "comply with NCNAME xml datatype restriction, but it will "
                                        "not be displayed on the screen.")  # fmt: skip
        self.told += 1

    # -- what it is made of -------------------------------------------------------------

    def material(self, material: Any) -> None:
        """One material, of its own atoms or of elements - each an ``<element>`` named after
        the element's title, so that materials of the same one share it."""
        name = self.name(material)
        stated: dict[str, Any] = {"properties": _properties(material)}
        if material.IsMixture():
            stated["parts"] = self.parts(material)
        else:
            stated |= {"z": _protons(name, material.GetZ()), "a": material.GetA()}
        self.geometry.materials[name] = Material(name, material.GetDensity(), **stated)

    def parts(self, material: Any) -> tuple[tuple[str, float], ...]:
        """A mixture's elements by weight; parts that are the same are added together."""
        return _added((self.element(material.GetElement(index)), weight)
                      for index, weight in enumerate(material.GetWmixt().tolist()))  # fmt: skip

    def element(self, element: Any) -> str:
        name = f"{element.GetTitle()}_elm"
        shares = []
        for index in range(element.GetNisotopes()):
            isotope = element.GetIsotope(index)
            held = f"{isotope.GetName()}_iso"
            self.geometry.isotopes.setdefault(held, Isotope(
                held, isotope.GetZ(), isotope.GetN(), isotope.GetA()))  # fmt: skip
            shares.append((held, element.GetRelativeAbundance(index)))
        self.geometry.elements.setdefault(name, Element(
            name, element.GetName(), element.Z(), element.A(), _added(shares),
            element.N()))  # fmt: skip
        return name

    # -- the solids -----------------------------------------------------------------------

    def solid(self, shape: Any, volume: Any) -> str:
        """The name of a shape's solid, which is made the first time it is asked for."""
        if id(shape) in self.names:
            return self.names[id(shape)]
        if shape.IsComposite():
            return self.boolean(shape, volume)
        found = _SHAPES.get(type(shape).__name__)
        if found is None:
            raise UnsupportedFeatureError(
                f"TGeoManager::Export writes GDML, which has no solid for ROOT's "
                f"{type(shape).__name__}, so the geometry volume {volume.GetName()!r} is of "
                f"cannot be written; build the geometry of boxes, tubes, cones, trapezoids or "
                f"spheres, or write it as a ROOT file instead"
            )
        name, (element, params) = self.name(shape), found
        self.geometry.solids[name] = Solid(
            name, element, tuple(float(value) for value in params(shape)),
            rows=_ROWS.get(element, _no_rows)(shape, name))  # fmt: skip
        return name

    def boolean(self, shape: Any, volume: Any) -> str:
        """Two solids joined, written after both, each with where it is put."""
        name, node = self.name(shape), shape.GetBoolNode()
        operands = (self.solid(node.GetLeftShape(), volume),
                    self.solid(node.GetRightShape(), volume))  # fmt: skip
        self.geometry.solids[name] = Solid(
            name, BOOLEANS[node.GetBooleanOperator()], _operand(node.GetRightMatrix()), operands,
            _operand(node.GetLeftMatrix()))  # fmt: skip
        return name

    # -- the volumes -----------------------------------------------------------------------

    def volume(self, volume: Any) -> None:
        """One volume, and those placed in it that have not been written yet."""
        name = self.names.get(id(volume)) or self.name(volume)
        solid = material = ""
        if not volume.IsAssembly():
            material = self.names[id(volume.GetMaterial())] if volume.GetMaterial() else ""
            solid = self.solid(volume.GetShape(), volume)
        made = Volume(name, solid, material)
        for node in volume.GetNodes():
            if id(node.GetVolume()) not in self.names:
                self.volume(node.GetVolume())
            made.placements.append(self.placement(node))
        self.geometry.volumes[name] = made

    def placement(self, node: Any) -> Placement:
        """One node's volume, where it is put, how it is turned and how it is mirrored."""
        matrix = node.GetMatrix()
        scale = (1.0, 1.0, 1.0)
        turned = TGeoHMatrix()
        turned.Multiply(matrix)
        if matrix.IsReflection():
            scale = _mirrored(matrix.GetRotationMatrix())
            turned.Multiply(TGeoScale(*scale))
        return Placement(
            self.names[id(node.GetVolume())], _triple(matrix.GetTranslation()),
            _angles(turned.GetRotationMatrix()), self.name(node), node.GetNumber(),
            scale)  # fmt: skip

    # -- the surfaces ----------------------------------------------------------------------

    def surfaces(self) -> None:
        """The surfaces of what has been written, and the optical ones those use."""
        manager, geometry, names = self.manager, self.geometry, self.names
        for skin in manager.GetListOfSkinSurfaces():
            if id(skin.GetVolume()) in names:
                geometry.skins.append(SkinSurface(skin.GetName(), skin.GetTitle(),
                                                  names[id(skin.GetVolume())]))  # fmt: skip
        for border in manager.GetListOfBorderSurfaces():
            between = [names.get(id(node)) for node in (border.GetNode1(), border.GetNode2())]
            if None not in between:
                geometry.borders.append(BorderSurface(border.GetName(), border.GetTitle(),
                                                      *map(str, between)))  # fmt: skip
        used = {skin.surface for skin in geometry.skins}
        self.optical(used | {border.surface for border in geometry.borders})

    def optical(self, used: set[str]) -> None:
        for surface in self.manager.GetListOfOpticalSurfaces():
            name = surface.GetName()
            if name in used:
                self.geometry.surfaces[name] = OpticalSurface(
                    name, surface.ModelToString(surface.GetModel()),
                    surface.FinishToString(surface.GetFinish()),
                    surface.TypeToString(surface.GetType()), surface.GetValue(),
                    _properties(surface))  # fmt: skip


def _added(shares: Iterable[tuple[str, float]]) -> tuple[tuple[str, float], ...]:
    """What each is of the whole, by name, in the single precision ROOT adds them up in."""
    found: dict[str, np.float32] = {}
    for name, share in shares:
        found[name] = np.float32(float(found.get(name, 0.0)) + share)
    return tuple((name, float(found[name])) for name in sorted(found))


def _properties(thing: Any) -> tuple[tuple[str, str], ...]:
    """The matrices and then the constants a material or a surface refers to."""
    return tuple((held.GetName(), held.GetTitle())
                 for held in (*thing.GetProperties(), *thing.GetConstProperties()))  # fmt: skip


def _protons(name: str, z: float) -> float:
    """A material's ``Z``, of which Geant4 has none below one."""
    if z >= 1:
        return z
    if name.lower() != "vacuum":
        Info("TGDMLWrite::CreateMaterialN", f"WARNING! value of Z in {name} material can't be < 1 "
             f"in Geant4, that is why it was changed to 1, please check it manually! ")  # fmt: skip
    return 1.0


# -- the planes and corners of a solid ------------------------------------------------------


def _no_rows(shape: Any, name: str) -> tuple[tuple[float, ...], ...]:
    return ()


def _sides(shape: Any, name: str) -> tuple[tuple[float, ...], ...]:
    return tuple((shape.GetZ(at), shape.GetRmin(at), shape.GetRmax(at))
                 for at in range(int(shape.GetNz())))  # fmt: skip


def _planes(shape: Any, name: str) -> tuple[tuple[float, ...], ...]:
    """A polycone's planes, and one more where two at one place have no radius in common, which
    Geant4 needs."""
    planes = list(_sides(shape, name))
    for at in range(len(planes) - 1, 0, -1):
        (z, inner, outer), (below, least, most) = planes[at], planes[at - 1]
        if z == below and (least > outer or inner > most):
            gap = (outer, least) if least > outer else (most, inner)
            planes.insert(at, (z, *gap))
            Info("TGDMLWrite::CreatePolyconeN", f"WARNING! One plane was added to {name} solid to "
                                                f"be compatible with Geant4")  # fmt: skip
    return tuple(planes)


def _extruded(shape: Any, name: str) -> tuple[tuple[float, ...], ...]:
    corners = [(shape.GetX(at), shape.GetY(at)) for at in range(shape.GetNvert())]
    return (*corners, *((shape.GetZ(at), shape.GetXOffset(at), shape.GetYOffset(at),
                         shape.GetScale(at)) for at in range(int(shape.GetNz()))))  # fmt: skip


#: What has rows, and how they are found.
_ROWS = {"polycone": _planes, "polyhedra": _sides, "xtru": _extruded}


# -- places and turns -----------------------------------------------------------------------


def _triple(values: Any) -> tuple[float, float, float]:
    x, y, z = (float(value) for value in values)
    return x, y, z


def _angles(rotation: Any) -> tuple[float, float, float]:
    """``TGDMLWrite::GetXYZangles``: the turns by x, by y and by z that make a rotation."""
    r = [float(value) for value in rotation]
    degrees = 180.0 / math.acos(-1.0)
    cosine = math.sqrt(r[0] * r[0] + r[1] * r[1])
    b = math.atan2(-r[2], cosine) * degrees
    if cosine > 0.00001:
        return math.atan2(r[5], r[8]) * degrees, b, math.atan2(r[1], r[0]) * degrees
    return math.atan2(-r[7], r[4]) * degrees, b, 0.0


def _operand(matrix: Any) -> tuple[float, ...]:
    """Where a boolean puts one of its solids, its turn the other way round as GDML has it."""
    return (*_triple(matrix.GetTranslation()), *_angles(matrix.Inverse().GetRotationMatrix()))


def _mirrored(rotation: Any) -> tuple[float, float, float]:
    """The ``<scale>`` of a reflection: the axes it turns round, if it does only that, and
    otherwise the last, which leaves a turn to be said. ROOT says only the turn then, and the
    file it writes has lost the reflection."""
    diagonal = _triple(rotation[::4])
    return diagonal if {abs(value) for value in diagonal} == {1.0} else (1.0, 1.0, -1.0)
