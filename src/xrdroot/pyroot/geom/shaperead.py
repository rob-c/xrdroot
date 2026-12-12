"""Each ``TGeo`` solid made again from a file's record of it.

:mod:`~xrdroot.pyroot.geom.shapewrite` the other way about: a constructor's numbers are picked
out of all a file keeps, and a solid built up after it is made - section by section, facet by
facet, of two others - is built up again.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from . import polyshapes, shapes
from .polyshapes import TGeoPcon, TGeoTessellated, TGeoXtru
from .shapes import TGeoArb8, TGeoShape

__all__ = ["TGeoImportedShape", "field", "made_shape"]

#: The numbers a trapezoid's constructor takes after its half length and its lean.
_FACES = ("fH1", "fBl1", "fTl1", "fAlpha1", "fH2", "fBl2", "fTl2", "fAlpha2")

#: The solid kinds xrdroot has ROOT's class for, and the members of ROOT's file that class is
#: made from, in its constructor's order.
_KINDS: dict[str, tuple[type, tuple[str, ...]]] = {
    "TGeoBBox": (shapes.TGeoBBox, ("fDX", "fDY", "fDZ")),
    "TGeoTube": (shapes.TGeoTube, ("fRmin", "fRmax", "fDz")),
    "TGeoTubeSeg": (shapes.TGeoTubeSeg, ("fRmin", "fRmax", "fDz", "fPhi1", "fPhi2")),
    "TGeoCtub": (shapes.TGeoCtub, ("fRmin", "fRmax", "fDz", "fPhi1", "fPhi2", "fNlow",
                                   "fNhigh")),
    "TGeoEltu": (shapes.TGeoEltu, ("fRmin", "fRmax", "fDz")),
    "TGeoHype": (shapes.TGeoHype, ("fRmin", "fStIn", "fRmax", "fStOut", "fDz")),
    "TGeoCone": (shapes.TGeoCone, ("fDz", "fRmin1", "fRmax1", "fRmin2", "fRmax2")),
    "TGeoConeSeg": (shapes.TGeoConeSeg, ("fDz", "fRmin1", "fRmax1", "fRmin2", "fRmax2", "fPhi1",
                                         "fPhi2")),
    "TGeoTrap": (shapes.TGeoTrap, ("fDz", "fTheta", "fPhi", *_FACES)),
    "TGeoGtra": (shapes.TGeoGtra, ("fDz", "fTheta", "fPhi", "fTwistAngle", *_FACES)),
    "TGeoTrd1": (shapes.TGeoTrd1, ("fDx1", "fDx2", "fDy", "fDz")),
    "TGeoTrd2": (shapes.TGeoTrd2, ("fDx1", "fDx2", "fDy1", "fDy2", "fDz")),
    "TGeoPara": (shapes.TGeoPara, ("fX", "fY", "fZ", "fAlpha", "fTheta", "fPhi")),
    "TGeoParaboloid": (shapes.TGeoParaboloid, ("fRlo", "fRhi", "fDz")),
    "TGeoArb8": (TGeoArb8, ("fDz",)),
    "TGeoSphere": (shapes.TGeoSphere, ("fRmin", "fRmax", "fTheta1", "fTheta2", "fPhi1",
                                       "fPhi2")),
    "TGeoTorus": (shapes.TGeoTorus, ("fR", "fRmin", "fRmax", "fPhi1", "fDphi")),
    "TGeoPcon": (TGeoPcon, ("fPhi1", "fDphi", "fNz")),
    "TGeoPgon": (polyshapes.TGeoPgon, ("fPhi1", "fDphi", "fNedges", "fNz")),
    "TGeoXtru": (TGeoXtru, ("fNz",)),
}  # fmt: skip

#: What tells one solid kind from another: the numbers only its constructor takes, the kinds
#: that take the numbers of the kinds above them first. A file writes a solid's bounding box
#: under it as well - every solid derives from ``TGeoBBox`` - so a record that does not say
#: which class it is of is known by them.
_SIGNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("TGeoPgon", ("fNz", "fNedges")),
    ("TGeoPcon", ("fNz", "fZ")),
    ("TGeoSphere", ("fTheta1",)),
    ("TGeoConeSeg", ("fRmin1", "fPhi1")),
    ("TGeoCone", ("fRmin1",)),
    ("TGeoTubeSeg", ("fRmin", "fPhi1")),
    ("TGeoTube", ("fRmin",)),
    ("TGeoTrd2", ("fDx1", "fDy1")),
    ("TGeoTrd1", ("fDx1",)),
    ("TGeoTrap", ("fH1",)),
    ("TGeoArb8", ("fXY",)),
    ("TGeoBBox", ("fDX",)),
)


class TGeoImportedShape(TGeoShape):
    """A solid of a kind xrdroot has no class for - a ``TGeoHalfSpace``, say - as the file
    holds it.

    The file names the solid's class and keeps every number in it; those are kept, and a
    measurement or a picture of the solid is refused by name rather than guessed at.
    """

    def __init__(self, name: Any, kind: str, members: Any) -> None:
        super().__init__(str(name))
        self._kind, self._members = kind, dict(members)

    def GetKind(self) -> str:
        """The class ROOT's file gave the solid."""
        return self._kind

    def _mesh(self, steps: int) -> Any:
        raise UnsupportedFeatureError(
            f"the solid {self.GetName() or self._kind} is a {self._kind}, which "
            f"xrdroot.pyroot has no class for, so it cannot be measured or drawn; make the "
            f"geometry with TGeoManager's own Make methods instead of reading this file"
        )


def field(entry: Any, name: str) -> Any:
    """One number of a solid, which a class deriving from another keeps in its base's part."""
    found = entry.get(name)
    if found is not None:
        return found
    for part in entry.values():
        if isinstance(part, dict):
            found = field(part, name)
            if found is not None:
                return found
    return None


def made_shape(entry: Any, found: Callable[[Any], Any]) -> Any:
    """The solid ROOT's file describes, as ROOT's class for it: the one the file names, or the
    one its numbers say. ``found`` is what makes the two shapes of a composite."""
    name = str(field(entry, "fName") or "")
    kind = getattr(entry, "classname", "")
    if kind == "TGeoCompositeShape":
        return _joined(name, entry, found)
    if kind == "TGeoTessellated":
        return _faceted(name, entry)
    if kind in ("", "TGeoShape"):  # which says nothing of the solid it is
        kind = _by_its_numbers(entry) or kind
    return _solid(name, kind, entry)


def _by_its_numbers(entry: Any) -> str:
    """The solid that only its own class has the members of, or none."""
    return next((one for one, signs in _SIGNS
                 if all(field(entry, sign) is not None for sign in signs)), "")  # fmt: skip


def _solid(name: str, kind: str, entry: Any) -> Any:
    """One solid of the kind it is, or - should it be of another, or a number be missing - the
    numbers kept and the solid refused by name rather than made from guessed ones."""
    made, fields = _KINDS.get(kind, (None, ()))
    values = [field(entry, one) for one in fields]
    if made is None or any(value is None for value in values):
        return TGeoImportedShape(name, kind or next(iter(entry)), entry)
    return _finished(made(*(float(number) for value in values for number in np.ravel(value))),
                     name, entry)  # fmt: skip


def _finished(shape: Any, name: str, entry: Any) -> Any:
    """What its constructor was not told: its name, its middle, and what it is built up of."""
    shape.SetName(name)
    if type(shape) is shapes.TGeoBBox:
        shape._extra = [field(entry, "fOrigin")]
    for of, finish in _BUILT_UP.items():
        if isinstance(shape, of):
            finish(shape, entry)
    return shape


def _sections(shape: Any, entry: Any) -> None:
    """A polycone's sections, which the file keeps as three arrays rather than in the
    constructor's arguments."""
    columns = (np.ravel(field(entry, name)) for name in ("fZ", "fRmin", "fRmax"))
    for index, section in enumerate(zip(*columns, strict=False)):
        shape.DefineSection(index, *section)


def _corners(shape: Any, entry: Any) -> None:
    for index, corner in enumerate(np.ravel(field(entry, "fXY")).reshape(8, 2)):
        shape.SetVertex(index, *corner)


def _outline(shape: Any, entry: Any) -> None:
    """An extruded polygon's outline, and where and how large it is at each section."""
    shape.DefinePolygon(len(entry["fX"]), entry["fX"], entry["fY"])
    columns = (entry[name] for name in ("fZ", "fX0", "fY0", "fScale"))
    for index, section in enumerate(zip(*columns, strict=True)):
        shape.DefineSection(index, *section)


#: What gives each kind built up after it is made the rest of what it is.
_BUILT_UP: dict[type, Callable[[Any, Any], None]] = {
    TGeoPcon: _sections, TGeoArb8: _corners, TGeoXtru: _outline,
}  # fmt: skip


def _joined(name: str, entry: Any, found: Callable[[Any], Any]) -> Any:
    """A composite of two shapes, which its title says the expression of."""
    shape = polyshapes.TGeoCompositeShape(name, found(entry["fNode"]))
    shape.SetTitle(str(field(entry, "fTitle") or ""))
    return shape


def _faceted(name: str, entry: Any) -> Any:
    """The facets, by the corners each has of those there are."""
    shape = TGeoTessellated(name, [vertex["fVec"] for vertex in entry["fVertices"]])
    for facet in entry["fFacets"]:
        shape.AddFacet(*facet["fIvert"][: facet["fNvert"]])
    shape._closed_body = bool(entry["fClosedBody"])
    return shape
