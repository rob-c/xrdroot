"""What ROOT tells a web page of a geometry: its messages, and the solids in them.

A page is sent JSON of ``ROOT::RGeomDrawing``: the nodes on the way to anything drawn, the
places drawn, and at each the solid - as the ``TGeoShape`` it is, which the page knows how to
draw, or as the corners and triangles of it where it does not.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from ...geom.description import Entry, Place
from ..core.jsonbuffer import TBufferJSON
from ..core.told import Packed, Told, told
from ..geom.shapewrite import SHAPES, shape_id

__all__ = ["BARE", "Config", "Solids", "base_of", "drawing", "item_of", "json_of", "node_of"]

#: ``TBufferJSON::kSkipTypeInfo``: the compact levels from here on leave classes unnamed.
BARE = 100
#: The solids a page draws from their own numbers only at the finest setting: those with no
#: round wall, and the one made of others, which is sent cut at every setting but none.
FLAT = frozenset({
    "TGeoBBox", "TGeoArb8", "TGeoTrap", "TGeoGtra", "TGeoHalfSpace", "TGeoPara", "TGeoSphere",
    "TGeoTrd1", "TGeoTrd2", "TGeoXtru", "TGeoTessellated", "TGeoShapeAssembly",
})  # fmt: skip
#: From which ``build_shapes`` on a solid is sent as triangles: one made of others, one with
#: flat walls, one with round ones.
COMPOSITE, STRAIGHT, CYLINDRICAL = 1, 2, 3


@dataclass
class Config:
    """``ROOT::RGeomConfig``: how much of a geometry is drawn, and how."""

    vislevel: int = 0
    maxnumnodes: int = 0
    maxnumfaces: int = 0
    showtop: bool = False
    build_shapes: int = 1
    nsegm: int = 0
    drawopt: str = ""

    def told(self) -> Told:
        return Told("ROOT::RGeomConfig", asdict(self))


class Solids:
    """What is sent of each solid, made once; ``parts`` is how finely a circle is cut."""

    def __init__(self, manager: Any, level: int, parts: int) -> None:
        self.level, self.parts = level, parts
        listed = manager.GetListOfShapes() if manager is not None else ()
        self._numbers = {id(shape): at for at, shape in enumerate(listed)}
        self._made: dict[int, tuple[Any, Told, int]] = {}
        self._told = told()

    def sent(self, shape: Any) -> tuple[Told, int]:
        """What is sent of ``shape``, and for how many faces it counts: one, as a solid."""
        if id(shape) not in self._made:
            kind = shape.ClassName()
            least = CYLINDRICAL
            if kind == "TGeoCompositeShape":
                least = COMPOSITE
            elif kind in FLAT:
                least = STRAIGHT
            made = self._cut(shape) if self.level >= least else (self._whole(shape, kind), 1)
            self._made[id(shape)] = (shape, *made)
        return self._made[id(shape)][1:]

    def _whole(self, shape: Any, kind: str) -> Told:
        members = dict(self._told.flat(kind, SHAPES[kind](shape, self)))
        return Told("ROOT::RGeomShapeRenderInfo", {"shape": Told(kind, members)})

    def _cut(self, shape: Any) -> tuple[Told, int]:
        from ..eve7.polyshape import REveGeoPolyShape

        solid = REveGeoPolyShape()
        solid.BuildFromShape(shape, self.parts)
        raw = Packed(np.asarray(solid.fVertices, "<f4").tobytes())
        numbers = np.array([i for ring in solid.rings for i in ring], np.int32)
        return Told("ROOT::RGeomRawRenderInfo", {"raw": raw, "idx": numbers}), len(
            solid.rings)

    def shape_id(self, shape: Any) -> int:
        """A solid's number in the geometry, nought for one it does not list."""
        at = self._numbers.get(id(shape))
        return 0 if at is None else shape_id(at)

    def __call__(self, node: Any) -> None:
        """What joins a solid made of others, which a page is not told: it has the triangles."""


def _base(entry: Entry) -> dict[str, Any]:
    return {"id": entry.number, "name": entry.name, "chlds": list(entry.children),
            "vis": entry.visible, "nochlds": entry.closed, "color": entry.color,
            "material": entry.material}  # fmt: skip


def base_of(entry: Entry) -> Told:
    """``ROOT::RGeomNodeBase``: a node as a list of them shows it."""
    return Told("ROOT::RGeomNodeBase", _base(entry))


def node_of(entry: Entry) -> Told:
    """``ROOT::RGeomNode``: a node as a drawing needs it, its placement with it."""
    matrix = np.array(entry.matrix, np.float32)
    return Told("ROOT::RGeomNode", {**_base(entry), "matr": matrix})


def item_of(entry: Entry, told_alone: int) -> Told:
    """``ROOT::RGeoItem``: a node as a browser's line shows it, ``told_alone`` how it is seen
    at the place asked for."""
    plain = {"icon": "", "title": "", "fsize": "", "mtime": "", "checked": False,
             "expanded": False}  # fmt: skip
    return Told("ROOT::RGeoItem", {
        "name": entry.name, "nchilds": len(entry.children), **plain, "id": entry.number,
        "color": entry.color, "material": entry.material, "vis": entry.visible,
        "pvis": told_alone, "top": False,
    })  # fmt: skip


def _place(place: Place, sent: Told | None) -> Told:
    """``ROOT::RGeomVisible``: somewhere a solid is drawn; the page has the looks of one that
    is not sent already."""
    entry = place.entry
    color, opacity = (entry.color, entry.opacity) if sent is not None else ("", 1.0)
    return Told("ROOT::RGeomVisible", {
        "nodeid": entry.number, "seqid": place.sequence, "stack": list(place.way),
        "color": color, "opacity": opacity, "ri": sent,
    })  # fmt: skip


def drawing(config: Config, entries: Sequence[Entry], count: int, places: Iterable[Place],
            sent: Mapping[int, Told]) -> Told:  # fmt: skip
    """``ROOT::RGeomDrawing``: the ``entries`` a page needs of the ``count`` there are, and
    the ``places`` drawn with what is ``sent`` of each node's solid."""
    return Told("ROOT::RGeomDrawing", {
        "cfg": config.told(), "numnodes": count, "nodes": [node_of(one) for one in entries],
        "visibles": [_place(one, sent.get(one.entry.number)) for one in places],
    })  # fmt: skip


def json_of(value: Any, compact: int, *, solids: bool = False) -> str:
    """The JSON of what is told. A drawing that holds solids names their classes whatever the
    level says, since the page makes them by name - and leaves out the names it does not need."""
    if solids and compact >= BARE:
        return TBufferJSON.told(value, compact % BARE, bare=UNNAMED)
    return TBufferJSON.told(value, compact)


#: The classes a page knows by where they are, so their names are the ones left out.
UNNAMED = frozenset({
    "ROOT::RGeomDrawing", "ROOT::RGeomNode", "ROOT::RGeomVisible", "ROOT::RGeomShapeRenderInfo",
    "ROOT::RGeomRawRenderInfo",
})  # fmt: skip
