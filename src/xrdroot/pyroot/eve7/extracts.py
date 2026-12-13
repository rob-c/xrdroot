"""``REveGeoShapeExtract``: a solid of the display, with those below it, as a file keeps them.

It is how a simplified detector goes from the job that has the geometry to the one that only
shows it: each solid where it is in the world, its colours, and what of it is drawn.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...winfo import INFOS, Element
from ...writer import Record
from ..core.collections import TList
from ..core.objects import TNamed
from ..core.records import MEMBERS, recorded
from ..geom.manager import gGeoManager
from ..geom.shaperead import made_shape
from ..geom.shapewrite import SHAPES, shape_id
from .base import Rooted, accessors
from .polyshape import REveGeoPolyShape

__all__ = ["REveGeoShapeExtract", "read_extract"]

#: The names the two classes have in a file.
EXTRACT = "ROOT::Experimental::REveGeoShapeExtract"
POLY_SHAPE = "ROOT::Experimental::REveGeoPolyShape"
#: Where a thing is that has not been moved, a column after another.
UNMOVED = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


def _base(name: str, title: str, kind: int, checksum: int) -> Element:
    """A class's base, which a file knows by its checksum."""
    return ("TStreamerBase", name, title, kind, 0, 0, 0, (0, checksum, 0, 0, 0), "BASE", (1,))


def _numbers(name: str, title: str, kind: int, size: int, typename: str, count: int = 0
             ) -> Element:  # fmt: skip
    """A member that is a number, or ``count`` of them."""
    return ("TStreamerBasicType", name, title, kind + (20 if count else 0), size * (count or 1),
            count, int(count > 0), (count, 0, 0, 0, 0), typename, ())  # fmt: skip


def _pointer(name: str, title: str, typename: str) -> Element:
    return ("TStreamerObjectPointer", name, title, 64, 8, 0, 0, (0,) * 5, typename, ())


def _vector(name: str, of: str, kind: int) -> Element:
    return ("TStreamerSTL", name, "", 500, 24, 0, 0, (0,) * 5, f"vector<{of}>", (1, kind))


#: How ROOT 6.40 lays the two out in a file, in the shape of :data:`xrdroot.winfo.INFOS`, which
#: has the classes of ROOT's older libraries and not these.
EXTRACT_INFOS: dict[str, tuple[int, int, tuple[Element, ...]]] = {
    EXTRACT: (0x10A9EFB5, 1, (
        _base("TNamed", "The basis for a named object (name, title)", 67, -541636036),
        _numbers("fTrans", "Transformation matrix, 4x4 column major.", 8, 8, "double", 16),
        _numbers("fRGBA", "RGBA color.", 5, 4, "float", 4),
        _numbers("fRGBALine", "RGBA color.", 5, 4, "float", 4),
        _numbers("fRnrSelf", "Render this object.", 18, 1, "bool"),
        _numbers("fRnrElements", "Render children of this object.", 18, 1, "bool"),
        _numbers("fRnrFrame", "Also draw shape outline.", 18, 1, "bool"),
        _numbers("fMiniFrame", "Minimize shape outline when drawing.", 18, 1, "bool"),
        _pointer("fShape", "Shape to be drawn for this object.", "TGeoShape*"),
        _pointer("fElements", "Children elements.", "TList*"))),
    POLY_SHAPE: (0x734FC075, 1, (
        _base("TGeoBBox", "box primitive", 0, 1660143877),
        _vector("fVertices", "double", 8),
        _vector("fNormals", "double", 8),
        _vector("fPolyDesc", "unsigned int", 13),
        _numbers("fNbPols", "", 3, 4, "int"))),
}  # fmt: skip

for _name, _info in EXTRACT_INFOS.items():
    INFOS.setdefault(_name, _info)


def _numbers_of(count: int) -> Callable[[Any], list[float]]:
    """Take ``count`` numbers of an array, copied as ROOT copies them."""
    return lambda array: [float(array[i]) for i in range(count)]


def _itself(thing: Any) -> Any:
    return thing


@accessors(Trans=_numbers_of(16), RGBA=_numbers_of(4), RGBALine=_numbers_of(4), RnrSelf=bool,
           RnrElements=bool, RnrFrame=bool, MiniFrame=bool, Shape=_itself,
           Elements=_itself)  # fmt: skip
class REveGeoShapeExtract(Rooted, TNamed):
    """``REveGeoShapeExtract``: a solid, where it is, how it is drawn, and those below it."""

    def __init__(self, name: Any = "REveGeoShapeExtract", title: Any = "") -> None:
        TNamed.__init__(self, str(name), str(title or ""))
        self.fTrans = list(UNMOVED)
        self.fRGBA = [1.0] * 4
        self.fRGBALine = [1.0] * 4
        self.fRnrSelf = self.fRnrElements = self.fRnrFrame = self.fMiniFrame = True
        self.fShape: Any = None
        self.fElements: Any = None

    def ClassName(self) -> str:
        return EXTRACT

    def HasElements(self) -> bool:
        return self.fElements is not None and self.fElements.GetSize() > 0

    def AddElement(self, extract: Any) -> None:
        """``AddElement``: put another below this one, in a list made for the first."""
        if self.fElements is None:
            self.fElements = TList()
        self.fElements.Add(extract)


#: The members a file has of an extract by their own names: what is drawn of it.
DRAWN = ("fRnrSelf", "fRnrElements", "fRnrFrame", "fMiniFrame")


# -- written -------------------------------------------------------------------------------


class _Solids:
    """Each solid told once for a whole extract, so that two that share one still do."""

    def __init__(self) -> None:
        self.records: dict[int, Record] = {}

    def __call__(self, shape: Any) -> Record | None:
        if shape is None:
            return None
        if id(shape) not in self.records:
            kind = shape.ClassName()
            write = WRITTEN.get(kind)
            if write is None:
                raise UnsupportedFeatureError(
                    f"an extract holds a {kind}, {shape.GetName()!r}, which xrdroot does not "
                    f"write to a ROOT file; make it a REveGeoPolyShape with BuildFromShape first"
                )
            self.records[id(shape)] = Record(kind, write(shape, self), shape.GetTitle())
        return self.records[id(shape)]

    def shape_id(self, shape: Any) -> int:
        """The solid's number in the geometry there is, nought where that does not list it."""
        listed = list(gGeoManager.GetListOfShapes()) if gGeoManager else []
        return next((shape_id(at) for at, one in enumerate(listed) if one is shape), 0)


def _poly_shape(shape: Any, tell: Any) -> dict[str, Any]:
    return {"TGeoBBox": SHAPES["TGeoBBox"](shape, tell), "fVertices": shape.fVertices,
            "fNormals": shape.fNormals, "fPolyDesc": shape.GetPolyDesc(),
            "fNbPols": shape.GetNumFaces()}  # fmt: skip


#: How each solid is made into members, the display's own among ROOT's.
WRITTEN = {**SHAPES, POLY_SHAPE: _poly_shape}


def _told(extract: Any, writer: Any, tell: _Solids) -> dict[str, Any]:
    below = extract.GetElements()
    records = None if below is None else Record("TList", [
        Record(EXTRACT, _told(one, writer, tell), one.GetTitle()) for one in below])  # fmt: skip
    return {
        "TNamed": recorded(TNamed(extract.GetName(), extract.GetTitle()), writer).members,
        "fTrans": np.array(extract.fTrans), "fRGBA": np.array(extract.fRGBA, np.float32),
        "fRGBALine": np.array(extract.fRGBALine, np.float32),
        **{name: getattr(extract, name) for name in DRAWN},
        "fShape": tell(extract.fShape), "fElements": records,
    }  # fmt: skip


MEMBERS[EXTRACT] = lambda extract, writer: _told(extract, writer, _Solids())


# -- and read ------------------------------------------------------------------------------


def read_extract(members: Any, solids: dict[int, Any] | None = None) -> REveGeoShapeExtract:
    """The extract a file's record describes, with the solids it and those below it have: one
    that two of them share is written once, and is one solid again."""
    solids = {} if solids is None else solids
    named = members["TNamed"]
    made = REveGeoShapeExtract(named["fName"], named["fTitle"])
    for name in ("fTrans", "fRGBA", "fRGBALine"):
        setattr(made, name, [float(x) for x in members[name]])
    for name in DRAWN:
        setattr(made, name, bool(members[name]))
    solid = members["fShape"]
    if id(solid) not in solids:
        solids[id(solid)] = _solid(solid)
    made.fShape = solids[id(solid)]
    if members["fElements"] is not None:
        made.fElements = TList()
        for one in members["fElements"]:
            made.fElements.Add(read_extract(one, solids))
    return made


def _solid(entry: Any) -> Any:
    if entry is None:
        return None
    if "fPolyDesc" not in entry:
        return made_shape(entry, _solid)
    made = REveGeoPolyShape()
    made.keep(entry)
    return made
