"""A geometry read from a GDML file, made into a ``TGeoManager`` as ``Import`` makes one.

:mod:`xrdroot.geom.gdml` reads the file into plain tables - elements, materials, solids,
volumes and their placements - because the engine knows no ROOT class. This module is the other
half: each table entry is made again as ROOT's class for it, through the very constructors a
macro would use, so an imported geometry is laid out, counted and drawn exactly as a built one.
The names, the medium of a volume, the halves of a solid's lengths and the order of the shapes
are what ROOT's ``TGDMLParse`` makes of the same file.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...errors import UnsupportedFeatureError
from ...geom import gdml
from ..core.messages import Warning
from . import polyshapes, shapes
from .elements import TGeoElement, TGeoIsotope
from .manager import TGeoManager, _said
from .materials import TGeoMaterial, TGeoMedium, TGeoMixture
from .matrices import TGeoCombiTrans, TGeoHMatrix, TGeoRotation, TGeoScale, TGeoTranslation
from .optical import TGDMLMatrix, TGeoBorderSurface, TGeoOpticalSurface, TGeoSkinSurface
from .volumes import TGeoVolume, TGeoVolumeAssembly

__all__ = ["from_gdml"]


def from_gdml(filename: str, title: str = "Geometry imported from GDML") -> TGeoManager:
    """The ``TGeoManager`` the GDML file at ``filename`` describes, closed and current."""
    geometry = gdml.read(filename)
    if geometry.world not in geometry.volumes:
        raise gdml.GdmlError(f"the <setup> names the volume {geometry.world!r}, which the file "
                             f"does not define")  # fmt: skip
    manager = TGeoManager("GDMLImport", title)
    importer = _Importer(manager, geometry)
    importer.build()
    manager.SetName(geometry.setup or manager.GetName())
    _unitless(geometry.unitless, filename)
    manager.SetTopVolume(importer.volumes[geometry.world])
    _said("TGeoNavigator::BuildCache", "--- Maximum geometry depth set to 100")
    manager.CloseGeometry()
    manager.DefaultColors()
    return manager


def _unitless(count: int, filename: str) -> None:
    """ROOT's word on lengths and angles of no unit, in the colours it says it in."""
    if count:
        Warning("TGDMLParse::GDMLReadFile",
                "\x1b[31m Found %d GDML entities missing explicit units, while the default units "
                "are currently ROOT units [cm, deg]. This can cause unexpected behaviour with "
                "respect to the GDML schema. To remove this warning, either use explicit units or "
                "call the static method TGeoManager::SetDefaultUnits(kG4Units) before importing "
                "the GDML file \x1b[34m%s \x1b[0m", count, filename)  # fmt: skip


def _short(name: str) -> str:
    """A name as ROOT's ``TGDMLParse::NameShort`` registers it: cut at the first ``0x``.

    A GDML file appends a hexadecimal address to a name - ``Iron0xccc`` - to keep
    it unique in the XML, since ROOT's tables need no such help. ROOT drops
    everything from the first ``0x`` the name states, not a trailing one only,
    and states no case of its own: ``0X`` is part of the name.
    """
    return name.partition("0x")[0]


#: The number of the medium made last, which ROOT counts for as long as it runs: those of the
#: second file read are numbered on from the first's.
_MEDIA: list[int] = []


def _next_medium(manager: TGeoManager) -> int:
    """The next medium's number: counted up from one more than the media there are when the
    first material of all is read."""
    if not _MEDIA:
        _MEDIA.append(manager.GetListOfMedia().GetSize() + 1)
    _MEDIA[0] += 1
    return _MEDIA[0]


class _Importer:
    """One file's tables on their way into a geometry, by the names the file gives them."""

    def __init__(self, manager: TGeoManager, geometry: gdml.Geometry) -> None:
        self.manager, self.geometry = manager, geometry
        self.table = manager.GetElementTable()
        self.isotopes: dict[str, Any] = {}
        self.elements: dict[str, Any] = {}
        self.materials: dict[str, Any] = {}
        self.media: dict[str, Any] = {}
        self.shapes: dict[str, Any] = {}
        self.volumes: dict[str, Any] = {}
        self.nodes: dict[str, Any] = {}

    def build(self) -> None:
        """Everything, each before what refers to it."""
        self.numbers()
        self.matter()
        for solid in self.geometry.solids.values():
            self.shapes[solid.name] = self.shape(solid)
        for volume in self.geometry.volumes.values():
            self.volumes[volume.name] = self.volume(volume)
        self.surfaces()

    def numbers(self) -> None:
        """The constants and the matrices that properties refer to."""
        for name, value in self.geometry.constants.items():
            self.manager.AddProperty(name, value)
        for matrix in self.geometry.matrices.values():
            self.manager.AddGDMLMatrix(_matrix(matrix))

    # -- what matter is made of -------------------------------------------------------

    def matter(self) -> None:
        """Isotopes, elements of them, materials of those, and a medium of each material."""
        for isotope in self.geometry.isotopes.values():
            name = _short(isotope.name)
            self.isotopes[isotope.name] = (
                self.table.FindIsotope(name) or TGeoIsotope(name, isotope.z, isotope.n, isotope.a))
        for element in self.geometry.elements.values():
            self.elements[element.name] = self.element(element)
        for material in self.geometry.materials.values():
            self.medium(_next_medium(self.manager), material)

    def element(self, element: gdml.Element) -> Any:
        """The table's element of that formula if there is one, whatever the file says of it.

        ROOT names an element by its ``formula`` and titles it with the ``name`` the file gives,
        the other way round from the attribute order; one of isotopes has its name for both.
        """
        name = _short(element.name)
        found = self.table.FindElement(name if element.isotopes else element.formula)
        if found is not None and found.Z() != 0:
            return found
        if not element.isotopes:
            return TGeoElement(element.formula, name, element.z, element.a)
        made = TGeoElement(name, name, len(element.isotopes))
        for isotope, share in sorted(element.isotopes):
            made.AddIsotope(self.isotopes[isotope], share)
        return made

    def medium(self, number: int, stated: gdml.Material) -> None:
        """A material of its own atoms, or a mixture of the parts it states, and its medium."""
        name = _short(stated.name)
        material = self.manager.GetMaterial(name)
        if material is None:
            material = self.atomic(name, stated) if stated.z is not None else self.mixture(stated)
        for prop, refers in stated.properties:
            constant = refers in self.geometry.constants
            add = material.AddConstProperty if constant else material.AddProperty
            add(prop, refers)
        self.materials[stated.name] = material
        medium = self.manager.GetMedium(name) or TGeoMedium(name, number, material)
        self.media[stated.name] = medium

    def atomic(self, name: str, stated: gdml.Material) -> TGeoMaterial:
        """A material of one kind of atom, which a composite may count as an element."""
        z = 0.0 if name.lower() == "vacuum" else float(stated.z or 0.0)
        found = self.table.FindElement(name)
        if found is None or found.Z() == 0:
            found = TGeoElement(name, name, int(z), stated.a)
        self.elements[stated.name] = found
        return TGeoMaterial(name, stated.a, z, stated.density)

    def mixture(self, stated: gdml.Material) -> TGeoMixture:
        """Every part by its share, in the order of their names, as ROOT's map has them."""
        mixture = TGeoMixture(_short(stated.name), len(stated.parts), stated.density)
        for part, share in sorted(stated.parts):
            held = self.elements.get(part) if stated.composite else self.part(part)
            if held is None:
                kinds = "no element" if stated.composite else "neither an element nor a material"
                raise gdml.GdmlError(f"a <material> is part {part!r}, which the file defines as "
                                     f"{kinds} before it")  # fmt: skip
            mixture.AddElement(held, int(share) if stated.composite else float(share))
        return mixture

    def part(self, name: str) -> Any:
        return self.materials.get(name) or self.elements.get(name)

    # -- shapes -------------------------------------------------------------------------

    def shape(self, solid: gdml.Solid) -> Any:
        """One solid: a shape of its kind, or two others joined."""
        if solid.shape in JOINS:
            first, second = (self.shapes[name] for name in solid.operands)
            return polyshapes.TGeoCompositeShape(_short(solid.name), JOINS[solid.shape](
                first, second, _operand(solid.first), _operand(solid.params)))  # fmt: skip
        make = SHAPES.get(solid.shape)
        if make is None:
            raise UnsupportedFeatureError(
                f"the GDML solid {_short(solid.name)!r} is a <{solid.shape}>, which xrdroot's "
                f"GDML reader does not build; build it with TGeoManager's own Make methods instead"
            )
        return make(_short(solid.name), solid)

    # -- volumes ------------------------------------------------------------------------

    def volume(self, stated: gdml.Volume) -> Any:
        if stated.solid:
            made: Any = TGeoVolume(_short(stated.name), self.shapes[stated.solid],
                                   self.media[stated.material])  # fmt: skip
        else:
            made = TGeoVolumeAssembly(_short(stated.name))
        for placed in stated.placements:
            if placed.volume not in self.volumes:
                raise gdml.GdmlError(f"a <physvol> places the volume {placed.volume!r}, which the "
                                     f"file does not define before it")  # fmt: skip
            node = made.AddNode(self.volumes[placed.volume], placed.copy,
                                _placed(placed, made.IsAssembly()))  # fmt: skip
            if placed.name:
                node.SetName(placed.name)
            self.nodes[node.GetName()] = node
        return made

    # -- surfaces -----------------------------------------------------------------------

    def surfaces(self) -> None:
        manager, words = self.manager, TGeoOpticalSurface
        for stated in self.geometry.surfaces.values():
            surface = TGeoOpticalSurface(
                stated.name, words.StringToModel(stated.model), words.StringToFinish(stated.finish),
                words.StringToType(stated.kind), stated.value)  # fmt: skip
            for name, refers in stated.properties:
                surface.AddProperty(name, refers)
            manager.AddOpticalSurface(surface)
        for skin in self.geometry.skins:
            manager.AddSkinSurface(TGeoSkinSurface(
                skin.name, skin.surface, manager.GetOpticalSurface(skin.surface),
                self.volumes[skin.volume]))  # fmt: skip
        for border in self.geometry.borders:
            if not {border.first, border.second} <= set(self.nodes):
                raise gdml.GdmlError(f"the border surface {border.name!r} is between "
                                     f"{border.first!r} and {border.second!r}, which are not both "
                                     f"<physvol>s of the file")  # fmt: skip
            manager.AddBorderSurface(TGeoBorderSurface(
                border.name, border.surface, manager.GetOpticalSurface(border.surface),
                self.nodes[border.first], self.nodes[border.second]))  # fmt: skip


def _matrix(stated: gdml.Matrix) -> TGDMLMatrix:
    made = TGDMLMatrix(stated.name, len(stated.values) // stated.columns, stated.columns)
    made.SetMatrixAsString(stated.text)
    for at, value in enumerate(stated.values):
        made.Set(*divmod(at, stated.columns), value)
    return made


# -- each solid, its lengths halved where ROOT keeps the half ----------------------------


def _tube(name: str, solid: gdml.Solid) -> Any:
    """A tube, a segment of one when it does not go right round as GDML's default does."""
    rmin, rmax, z, start, delta = solid.params
    if delta < 360.0:
        return shapes.TGeoTubeSeg(name, rmin, rmax, z / 2, start, start + delta)
    return shapes.TGeoTube(name, rmin, rmax, z / 2)


def _cone(name: str, solid: gdml.Solid) -> Any:
    *radii, z, start, delta = solid.params
    if delta < 360.0:
        return shapes.TGeoConeSeg(name, z / 2, *radii, start, start + delta)
    return shapes.TGeoCone(name, z / 2, *radii)


def _cut(name: str, solid: gdml.Solid) -> Any:
    rmin, rmax, z, start, delta, *normals = solid.params
    return shapes.TGeoCtub(name, rmin, rmax, z / 2, start, start + delta, *normals)


def _trap(name: str, solid: gdml.Solid) -> Any:
    z, theta, phi, y1, x1, x2, alpha1, y2, x3, x4, alpha2 = solid.params
    return shapes.TGeoTrap(name, z / 2, theta, phi, y1 / 2, x1 / 2, x2 / 2, alpha1, y2 / 2,
                           x3 / 2, x4 / 2, alpha2)  # fmt: skip


def _para(name: str, solid: gdml.Solid) -> Any:
    x, y, z, *angles = solid.params
    return shapes.TGeoPara(name, x / 2, y / 2, z / 2, *angles)


def _sphere(name: str, solid: gdml.Solid) -> Any:
    rmin, rmax, phi, dphi, theta, dtheta = solid.params
    return shapes.TGeoSphere(name, rmin, rmax, theta, theta + dtheta, phi, phi + dphi)


def _hype(name: str, solid: gdml.Solid) -> Any:
    *sides, z = solid.params
    return shapes.TGeoHype(name, *sides, z / 2)


def _planes(name: str, solid: gdml.Solid) -> Any:
    """A polycone, or a polyhedron of so many sides."""
    round_ = solid.params[:2]
    if solid.shape == "polycone":
        made: Any = polyshapes.TGeoPcon(name, *round_, len(solid.rows))
    else:
        made = polyshapes.TGeoPgon(name, *round_, int(solid.params[2]), len(solid.rows))
    for at, plane in enumerate(solid.rows):
        made.DefineSection(at, *plane)
    return made


def _extruded(name: str, solid: gdml.Solid) -> Any:
    corners = [row for row in solid.rows if len(row) == 2]
    sections = [row for row in solid.rows if len(row) != 2]
    made = polyshapes.TGeoXtru(name, len(sections))
    made.DefinePolygon(len(corners), [x for x, _y in corners], [y for _x, y in corners])
    for at, section in enumerate(sections):
        made.DefineSection(at, *section)
    return made


#: How each GDML solid is made.
SHAPES: dict[str, Callable[[str, gdml.Solid], Any]] = {
    "box": lambda name, solid: shapes.TGeoBBox(name, *(size / 2 for size in solid.params)),
    "tube": _tube, "cone": _cone, "cutTube": _cut, "trap": _trap, "para": _para,
    "trd": lambda name, solid: shapes.TGeoTrd2(name, *(size / 2 for size in solid.params)),
    "sphere": _sphere, "hype": _hype,
    "orb": lambda name, solid: shapes.TGeoSphere(name, 0.0, *solid.params, 0.0, 180.0, 0.0, 360.0),
    "torus": lambda name, solid: shapes.TGeoTorus(name, *solid.params),
    "eltube": lambda name, solid: shapes.TGeoEltu(name, *solid.params),
    "paraboloid": lambda name, solid: shapes.TGeoParaboloid(name, *solid.params),
    "polycone": _planes, "polyhedra": _planes, "xtru": _extruded,
}  # fmt: skip
#: How two are joined.
JOINS = {"subtraction": polyshapes.TGeoSubtraction, "union": polyshapes.TGeoUnion,
         "intersection": polyshapes.TGeoIntersection}  # fmt: skip


def _turned(angles: Any) -> TGeoRotation:
    """GDML's rotation: the mother's frame turned into the volume's by x, by y and by z."""
    rotation = TGeoRotation()
    rotation.RotateZ(-angles[2])
    rotation.RotateY(-angles[1])
    rotation.RotateX(-angles[0])
    return rotation


def _operand(place: tuple[float, ...]) -> TGeoCombiTrans:
    """Where a boolean puts one of its solids, whose turn GDML says the other way round."""
    return TGeoCombiTrans(*place[:3], _rotation(_turned(place[3:]).Inverse()))


def _rotation(matrix: Any) -> TGeoRotation:
    rotation = TGeoRotation()
    rotation.SetMatrix(matrix.GetRotationMatrix())
    return rotation


def _placed(placed: gdml.Placement, assembled: bool) -> Any:
    """Where a ``<physvol>`` puts its volume: its place, its turn and then its mirroring."""
    if assembled and placed.scale == (1.0, 1.0, 1.0):
        return TGeoCombiTrans(*placed.position, _turned(placed.rotation))
    transform = TGeoHMatrix()
    transform.SetBit(transform.kGeoTranslation)  # as SetTranslation says, though it be none
    transform.MultiplyLeft(_turned(placed.rotation))
    transform.MultiplyLeft(TGeoTranslation(*placed.position))
    if placed.scale != (1.0, 1.0, 1.0):
        transform.Multiply(TGeoScale(*placed.scale))
    return transform
