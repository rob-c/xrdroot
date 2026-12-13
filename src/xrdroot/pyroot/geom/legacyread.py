"""A ``TGeometry`` read from a file, made one of :mod:`.legacy`'s again.

The reader hands back a geometry as its members: lists of materials, rotation matrices and
shapes, and the tree of nodes, each node's shape the very record in the list of shapes. Each
shape is made again as the class its record names, with the numbers its constructor is given,
and of its own material; each node is made again in its mother, with its place, its matrix, its
look, its visibility and whether its sons are hidden.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ..core.wrapping import register_members
from . import legacyshapes as old
from .legacy import TGeometry, TMaterial, TMixture, TNode, TRotMatrix
from .legacywrite import CORNERS

__all__ = ["geometry_from"]

#: The members each shape's constructor is given its numbers from, in its order. A ``TTRAP``
#: keeps its theta and phi in the ``fDx`` and ``fDy`` of the ``TBRIK`` it derives from, as ROOT
#: does, and a ``TELTU`` is a tube whose second half axis is its first times its aspect.
SHAPES: dict[str, tuple[str, ...]] = {
    "TBRIK": ("fDx", "fDy", "fDz"),
    "TTRD1": ("fDx", "fDx2", "fDy", "fDz"),
    "TTRD2": ("fDx", "fDx2", "fDy", "fDy2", "fDz"),
    "TTRAP": ("fDz", "fDx", "fDy", *CORNERS),
    "TGTRA": ("fDz", "fDx", "fDy", "fTwist", *CORNERS),
    "TPARA": ("fDx", "fDy", "fDz", "fAlpha", "fTheta", "fPhi"),
    "TTUBE": ("fRmin", "fRmax", "fDz", "fAspectRatio"),
    "TTUBS": ("fRmin", "fRmax", "fDz", "fPhi1", "fPhi2"),
    "TCONE": ("fDz", "fRmin", "fRmax", "fRmin2", "fRmax2"),
    "TCONS": ("fDz", "fRmin", "fRmax", "fRmin2", "fRmax2", "fPhi1", "fPhi2"),
    "TCTUB": ("fRmin", "fRmax", "fDz", "fPhi1", "fPhi2", "fCosLow", "fCosHigh"),
    "TSPHE": ("fRmin", "fRmax", "fThemin", "fThemax", "fPhimin", "fPhimax"),
    "TELTU": ("fRmax", "fAspectRatio", "fDz"),
    "TPCON": ("fPhi1", "fDphi1", "fNz"),
    "TPGON": ("fPhi1", "fDphi1", "fNdiv", "fNz"),
    "TXTRU": ("fNxy", "fNz"),
}
#: The arrays a polycone's sections, and an extruded polygon's, are kept in.
CONE_SECTIONS = ("fDz", "fRmin", "fRmax")
PRISM_SECTIONS = ("fZ", "fScale", "fX0", "fY0")


def _flat(members: dict[str, Any]) -> dict[str, Any]:
    """Every member by name, a class's own before its bases'."""
    found: dict[str, Any] = {}
    for name, value in members.items():
        if isinstance(value, dict) and name[:1] == "T":
            for inner, held in _flat(value).items():
                found.setdefault(inner, held)
        else:
            found.setdefault(name, value)
    return found


def _shape_class(classname: str) -> tuple[type, tuple[str, ...]]:
    if classname not in SHAPES:
        raise UnsupportedFeatureError(
            f"a {classname} in a geometry of the old package is not a shape this reader makes "
            f"again; it knows {', '.join(SHAPES)}"
        )
    return getattr(old, classname), SHAPES[classname]


def _numbers(flat: dict[str, Any], names: tuple[str, ...]) -> list[float]:
    """The numbers of those members in order, an array's one after another."""
    return [float(v) for name in names for v in np.atleast_1d(flat[name])]


def _defined(shape: Any, flat: dict[str, Any]) -> None:
    """Give a shape of sections and vertices those its record holds."""
    if isinstance(shape, old.TPCON):
        for at, section in enumerate(zip(*(flat[name] for name in CONE_SECTIONS), strict=True)):
            shape.DefineSection(at, *section)
    elif isinstance(shape, old.TXTRU):
        for at, (x, y) in enumerate(zip(flat["fXvtx"], flat["fYvtx"], strict=True)):
            shape.DefineVertex(at, x, y)
        for at, section in enumerate(zip(*(flat[name] for name in PRISM_SECTIONS), strict=True)):
            shape.DefineSection(at, *section)


def _styled(made: Any, flat: dict[str, Any], *members: str) -> None:
    """Give ``made`` the look its record has."""
    for member in members:
        getattr(made, f"Set{member}")(flat[f"f{member}"])


def _material(record: Any, made: dict[int, Any]) -> Any:
    if not isinstance(record, dict):
        return None
    if id(record) not in made:
        flat = _flat(record)
        lengths = (flat["fDensity"], flat["fRadLength"], flat["fInterLength"])
        material: Any
        if "fNmixt" in flat:
            material = TMixture(flat["fName"], flat["fTitle"], flat["fNmixt"])
            parts = zip(flat["fAmixt"], flat["fZmixt"], flat["fWmixt"], strict=True)
            for at, part in enumerate(parts):
                material.DefineElement(at, *part)
        else:
            material = TMaterial(flat["fName"], flat["fTitle"], flat["fA"], flat["fZ"], *lengths)
        _styled(material, flat, "FillColor", "FillStyle")
        made[id(record)] = material
    return made[id(record)]


def _shape(record: dict[str, Any], made: dict[int, Any]) -> Any:
    if id(record) not in made:
        flat = _flat(record)
        kind, names = _shape_class(getattr(record, "classname", "TShape"))
        numbers = _numbers(flat, names)
        if kind is old.TELTU:
            numbers[1] *= numbers[0]
        shape = kind(flat["fName"], flat["fTitle"], _material(flat["fMaterial"], made), *numbers)
        _defined(shape, flat)
        _styled(shape, flat, *LOOK)
        shape.SetVisibility(flat["fVisibility"])
        made[id(record)] = shape
    return made[id(record)]


#: The parts of how a shape or node is drawn.
LOOK = ("LineColor", "LineStyle", "LineWidth", "FillColor", "FillStyle")


def _matrix(record: Any, made: dict[int, Any]) -> Any:
    if not isinstance(record, dict):
        return None
    if id(record) not in made:
        flat = _flat(record)
        matrix = TRotMatrix(flat["fName"], flat["fTitle"], list(flat["fMatrix"]))
        matrix.keep_angles((flat["fTheta"], flat["fPhi"], flat["fPsi"]), flat["fType"])
        made[id(record)] = matrix
    return made[id(record)]


def _node(record: dict[str, Any], geometry: TGeometry, parent: Any, made: dict[int, Any]) -> None:
    flat = _flat(record)
    geometry.SetCurrentNode(parent)
    node = TNode(flat["fName"], flat["fTitle"], _shape(flat["fShape"], made), flat["fX"],
                 flat["fY"], flat["fZ"], _matrix(flat["fMatrix"], made) or "",
                 flat["fOption"])  # fmt: skip
    _styled(node, flat, *LOOK)
    node._visibility, node._bits = int(flat["fVisibility"]), int(flat["fBits"])
    for daughter in flat["fNodes"] or ():
        _node(daughter, geometry, node, made)


def _each(flat: dict[str, Any], key: str) -> list[Any]:
    """A list the geometry holds, empty if it wrote none."""
    return list(flat.get(key) or ())


def geometry_from(members: dict[str, Any]) -> TGeometry:
    """The ``TGeometry`` whose members these are, its shapes and nodes made again."""
    flat = _flat(members)
    geometry = TGeometry(flat["fName"], flat["fTitle"])
    geometry.SetBomb(flat.get("fBomb", 1.0))
    made: dict[int, Any] = {}
    for record in _each(flat, "fMaterials"):
        _material(record, made)
    for record in _each(flat, "fMatrices"):
        _matrix(record, made)
    for record in _each(flat, "fShapes"):
        _shape(record, made)
    for record in _each(flat, "fNodes"):
        _node(record, geometry, None, made)
    geometry.SetCurrentNode(None)
    return geometry


register_members("TGeometry", geometry_from)
