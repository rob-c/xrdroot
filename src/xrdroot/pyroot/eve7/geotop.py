"""``REveGeoTopNode``: a whole geometry in the display, as a list a page opens and a picture.

``REveGeoTopNodeData`` is the geometry: the node it is looked at from - its apex - and the
description of what is in it. ``REveGeoTopNodeViz`` draws it: each solid is cut in triangles
once, and sent with the places it is put in.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np

from ...errors import UnsupportedFeatureError
from ...geom import IDENTITY
from ..core.timing import TStopwatch
from ..geom.manager import TGeoManager
from ..web.geomdata import RGeomDescription
from ..web.geomviewer import RGeomHierarchy
from .aunts import REveAuntAsList, REveSecondarySelectable
from .element import REveElement, live_manager
from .palette import rgba_of
from .polyshape import REveGeoPolyShape

__all__ = ["REveGeoTopNodeData", "REveGeoTopNodeViz", "REveGeomDescription", "REveGeomHierarchy"]

#: A place in a geometry: which of its nodes to go into, from the apex down.
Way = tuple[int, ...]


def _way(stack: Iterable[Any]) -> Way:
    return tuple(int(at) for at in stack)


class REveGeomDescription(RGeomDescription):
    """``REveGeomDescription``: what is in one node of a geometry, some of it hidden here."""

    __cpp_name__ = "ROOT::Experimental::REveGeomDescription"

    kRnrNone, kRnrSelf, kRnrChildren = 0, 1, 2

    #: The geometry last read; its own, whatever the current one becomes.
    _geometry: ClassVar[Any] = None

    def __init__(self) -> None:
        super().__init__()
        self.apex: Any = None
        self.apex_path: list[str] = []
        self.apex_way: list[int] = []
        #: What has been said of places: of the node there alone, and of what is in it too.
        self.said: dict[int, list[tuple[Way, bool]]] = {self.kRnrSelf: [], self.kRnrChildren: []}

    def ImportFile(self, path: Any) -> None:
        """``ImportFile``: read the geometry of a ROOT or a GDML file."""
        REveGeomDescription._geometry = TGeoManager.Import(str(path))

    @staticmethod
    def GetGeoManager() -> Any:
        return REveGeomDescription._geometry

    # -- the apex

    def LocateNodeWithPath(self, path: Iterable[Any]) -> Any:
        """``LocateNodeWithPath``: the node found by going into one after another by name, from
        the geometry's top."""
        return self._went(path)[0]

    def _went(self, path: Iterable[Any]) -> tuple[Any, list[int]]:
        node, way = self.GetGeoManager().GetTopNode(), []
        for name in map(str, path):
            print(name)
            inside = list(node.GetVolume().GetNodes() or ())
            names = [str(one.GetName()) for one in inside]
            if name not in names:
                raise RuntimeError(
                    f"Apex::LocateNodeWithPath(), can't locate node with path {name}")
            way.append(names.index(name))
            node = inside[way[-1]]
        return node, way

    def InitPath(self, path: Iterable[Any]) -> None:
        """``InitPath``: look at the geometry from the node at ``path``."""
        names = [str(name) for name in path]
        self.apex, self.apex_way = self._went(names)
        self.apex_path = names
        self.Build(self.apex.GetVolume())

    def GetApexNode(self) -> Any:
        return self.apex

    def GetApexPath(self) -> list[str]:
        return self.apex_path

    def GetIndexStack(self) -> list[int]:
        return self.apex_way

    # -- what is hidden in this display alone

    def ChangeEveVisibility(self, stack: Iterable[Any], flag: Any, on: Any) -> bool:
        """``ChangeEveVisibility``: show or hide the node at a place, or it and what is in it.

        Each is kept beside those before it, and a browser's line shows the last. But ROOT takes
        any word of a place to have hidden it: ``GetVisiblityForStack`` is false of it from then
        on, even where the word was to show it."""
        self.said[int(flag)].append((_way(stack), bool(on)))
        return True

    def GetVisiblityForStack(self, stack: Iterable[Any]) -> bool:
        way = _way(stack)
        alone = any(one == way for one, _ in self.said[self.kRnrSelf])
        within = any(one == way[: len(one)] for one, _ in self.said[self.kRnrChildren])
        return not (alone or within)

    def refined(self, item: Any, way: Way) -> Any:
        """A browser's line: shown with what is in it, and shown itself."""
        item, whole = super().refined(item, way), (*self.apex_way, *way)
        for member, flag in (("vis", self.kRnrChildren), ("pvis", self.kRnrSelf)):
            item.members[member] = int([True, *(on for one, on in self.said[flag]
                                                if one == whole)][-1])  # fmt: skip
        return item

    def told_at_once(self) -> bool:
        """Never: a page asks for the nodes of one that is opened."""
        return False


class REveGeomHierarchy(RGeomHierarchy):
    """``REveGeomHierarchy``: the list of the geometry's nodes, inside the display's page."""

    __cpp_name__ = "ROOT::Experimental::REveGeomHierarchy"

    def __init__(self, description: Any, threads: Any = False) -> None:
        super().__init__(description, threads)
        self._receiver: Any = None

    def SetReceiver(self, data: Any) -> None:
        self._receiver = data


class REveGeoTopNodeData(REveAuntAsList, REveElement):
    """``REveGeoTopNodeData``: the geometry of a file, and whoever draws it as nieces."""

    def __init__(self, path: Any) -> None:
        REveAuntAsList.__init__(self)
        REveElement.__init__(self)
        self._description = REveGeomDescription()
        self._description.AddSignalHandler(self, self.ProcessSignal)
        self._hierarchy = REveGeomHierarchy(self._description, True)
        self._hierarchy.SetReceiver(self)
        self._description.ImportFile(path)

    def RefDescription(self) -> REveGeomDescription:
        return self._description

    def _drawings(self) -> list[Any]:
        return [one for one in self.fNieces if isinstance(one, REveGeoTopNodeViz)]

    def InitPath(self, path: Any) -> None:
        """``InitPath``: look at the geometry from the node at ``/one/in/another``."""
        self._description.InitPath([name for name in str(path).replace("\\", "/").split("/")
                                    if name])  # fmt: skip
        self._drawn_again()

    def _drawn_again(self) -> None:
        for drawing in self._drawings():
            drawing.BuildDesc()

    def SetChannel(self, connection: Any, channel: Any) -> None:
        """``SetChannel``: show the list on a channel of a page; in batch mode there is none."""
        del connection, channel

    def VisibilityChanged(self, on: Any, flag: Any, path: Any) -> None:
        for drawing in self._drawings():
            drawing.VisibilityChanged(on, flag, path)

    def ProcessSignal(self, kind: Any) -> None:
        """``ProcessSignal``: the description says that something in it was changed: another
        part of it is to be drawn, or a node was clicked and is to be selected."""
        if str(kind) == "SelectTop":
            self._drawn_again()
        elif str(kind) == "ClickItem":
            print("REveGeoTopNodeData element CLICKED selected --------------------------------")
            for drawing in self._drawings():
                parts: set[int] = set()
                drawing.GetIndicesFromBrowserStack(self._description.GetClickedItem(), parts)
                live_manager().GetSelection().NewElementPicked(drawing.GetElementId(), False,
                                                               True, parts)  # fmt: skip


@dataclass
class _Put:
    """One node drawn: which solid, in what colour, where, and is it shown."""

    way: Way
    solid: int
    color: int
    matrix: list[float]
    visible: bool


class REveGeoTopNodeViz(REveSecondarySelectable, REveElement):
    """``REveGeoTopNodeViz``: the solids of a geometry's nodes, and where each is put."""

    kModeNone, kModeVisLevel, kModeLeafOnly, kModeMixed = range(4)

    def __init__(self, name: Any = "REveGeoTopNodeViz", title: Any = "") -> None:
        super().__init__(name, title)
        self.fAlwaysSecSelect = True
        self.fMode = self.kModeVisLevel
        self.fGeoData: Any = None
        self.solids: list[REveGeoPolyShape] = []
        self.places: list[_Put] = []

    # -- what is drawn

    def SetGeoData(self, data: Any, rebuild: Any = True) -> None:
        self.fGeoData = data
        if rebuild:
            self.BuildDesc()

    def _described(self) -> REveGeomDescription:
        if self.fGeoData is None:
            raise UnsupportedFeatureError(
                "a REveGeoTopNodeViz without a geometry is not supported: ROOT reads one where "
                "there is none; give it a REveGeoTopNodeData with SetGeoData")
        described: REveGeomDescription = self.fGeoData.RefDescription()
        return described

    def GetVizMode(self) -> int:
        return self.fMode

    def SetVizMode(self, mode: Any) -> None:
        """``SetVizMode``: which nodes are drawn, from the next time they are looked for."""
        self.fMode = int(mode)
        self.StampObjProps()

    def SetVisLevel(self, level: Any) -> None:
        if self.fGeoData is not None:
            self._described().SetVisLevel(level)
            self.StampObjProps()

    def _visits(self) -> Iterator[tuple[Any, Any, Way]]:
        """The nodes drawn in this mode, where each is, and the way to it."""
        return ((node, matrix, way) for node, matrix, way, drawn in self._walked() if drawn)

    def _walked(self) -> Iterator[tuple[Any, Any, Way, bool]]:
        """The nodes ROOT's iterator stops at, and is each drawn in this mode.

        Where only the first levels are drawn it looks one level further, and passes over the
        first node of each branch there."""
        described = self._described()
        level = int(described.GetVisLevel())
        by_level = self.fMode == self.kModeVisLevel
        depth = level + 1 if by_level else None
        for node, matrix, way in _inside(described.GetApexNode().GetVolume(), self._apex(), depth):
            deep = len(way) > level
            if not (by_level and deep and way[-1] == 0):
                yield node, matrix, way, self._draws(node, deep)

    def _draws(self, node: Any, deep: bool) -> bool:
        """Is a node drawn in this mode, which may be deeper than the levels shown?"""
        if deep and self.fMode in (self.kModeVisLevel, self.kModeMixed):
            return False
        return not (self.fMode in (self.kModeLeafOnly, self.kModeMixed)
                    and node.GetVolume().GetNodes())  # fmt: skip

    def _apex(self) -> Any:
        """Where the node the geometry is looked at from is in the whole of it."""
        described, matrix = self._described(), IDENTITY
        volume = described.GetGeoManager().GetTopNode().GetVolume()
        for at in described.GetIndexStack():
            node = volume.GetNodes()[at]
            matrix, volume = matrix @ node.GetMatrix()._xrd, node.GetVolume()
        return matrix

    def BuildDesc(self) -> None:
        """``BuildDesc``: look for the nodes to draw, and cut their solids in triangles."""
        timer = TStopwatch()
        print("collect shapes ")
        numbers: dict[int, int] = {}
        self.solids = []
        for node, _, _ in self._visits():
            shape = node.GetVolume().GetShape()
            if id(shape) not in numbers:
                numbers[id(shape)] = len(self.solids)
                self.solids.append(REveGeoPolyShape())
                self.solids[-1].BuildFromShape(shape)
        _finished("Shape", len(self.solids), timer, "")
        print("collect nodes ")
        self.places = [self._put(node, matrix, way, numbers) for node, matrix, way
                       in self._visits()]  # fmt: skip
        _finished("Node", len(self.places), timer, "NODES ")
        self.StampObjProps()

    def _put(self, node: Any, matrix: Any, way: Way, numbers: dict[int, int]) -> _Put:
        described, volume = self._described(), node.GetVolume()
        columns = np.eye(4)
        columns[:3, :3], columns[3, :3] = matrix.rotation.T, matrix.translation
        return _Put(way, numbers[id(volume.GetShape())], int(volume.GetLineColor()),
                    columns.astype(np.float32).ravel().tolist(),
                    described.GetVisiblityForStack((*described.GetIndexStack(), *way)))

    # -- which of them

    def GetIndicesFromBrowserStack(self, stack: Any, found: Any) -> None:
        """``GetIndicesFromBrowserStack``: the numbers of the nodes drawn at a place or in it.

        A node that is not drawn has the number of the next one that is, as in ROOT."""
        wanted, here, number = _way(stack), set(), 0
        for _, _, way, drawn in self._walked():
            if way[: len(wanted)] == wanted:
                here.add(number)
            number += drawn
        for at in sorted(here):
            (found.insert if hasattr(found, "insert") else found.add)(at)
        print(f"GetIndicesFromBrowserStack stack size {len(wanted)} res size {len(here)}")

    def VisibilityChanged(self, on: Any, flag: Any, path: Any) -> None:
        """``VisibilityChanged``: show or hide the node at a place, or it and what is in it.

        The way is from the top of the geometry, and no more is looked at than what is left of it
        beneath the apex."""
        way = _way(path)[len(self._described().GetIndexStack()):]
        length = len(way) if int(flag) == REveGeomDescription.kRnrChildren else None
        for put in self.places:
            if put.way[:length] == way:
                put.visible = bool(on)
        self.StampObjProps()

    def GetHighlightTooltip(self, parts: Any) -> str:
        """``GetHighlightTooltip``: the way to the first of the nodes, as the mode has them."""
        for number in sorted(int(part) for part in parts):
            print(f"highlight node with ID {number}")
            top = self._described().GetApexNode().GetVolume()
            for at, (_, _, way) in enumerate(self._visits()):
                if at == number:
                    return "/".join([str(top.GetName()), *_names(top, way)])
            return "GeoNode name"
        return ""

    # -- what a page is sent

    def BuildRenderData(self) -> None:
        """``BuildRenderData``: the colour of each node, its bytes in the place of a number."""
        buffers = self._drawn_by("makeGeoTopNode")
        packed = [red << 16 | green << 8 | blue
                  for red, green, blue, _ in (rgba_of(put.color) for put in self.places)]
        buffers.PushV(np.array(packed, np.uint32).view(np.float32).tolist())

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        described = self._described()
        box = described.GetApexNode().GetVolume().GetShape()
        half, middle = (box.GetDX(), box.GetDY(), box.GetDZ()), box.GetOrigin()
        print("BBox center: ({:f}, {:f}, {:f})".format(*middle))
        core.update(
            dataId=self.fGeoData.GetElementId(), visLevel=described.GetVisLevel(),
            fSecondarySelect=self.fAlwaysSecSelect,
            bbox=[side * float(x) for x in half for side in (-1, 1)],
            nodeVisibility=[put.visible for put in self.places],
            nodeShapeIds=[put.solid for put in self.places],
            nodeTrans=[x for put in self.places for x in put.matrix], **self._solids_sent(),
        )  # fmt: skip
        return size

    def _solids_sent(self) -> dict[str, list[Any]]:
        """Every solid's corners and triangles one after another, and where each begins."""
        corners: list[float] = []
        triangles: list[int] = []
        starts, sizes = [], []
        for solid in self.solids:
            first = len(corners) // 3
            starts.append(len(triangles))
            triangles += [first + at for ring in solid.rings for at in ring]
            sizes.append(len(triangles) - starts[-1])
            corners += solid.fVertices
        return {"shapeVertices": np.array(corners, np.float32).tolist(),
                "shapeIndices": triangles, "shapeIndicesOff": starts,
                "shapeIndicesSize": sizes}  # fmt: skip


def _finished(what: str, count: int, timer: TStopwatch, whose: str) -> None:
    """Say how many were found, and how long it took; then start the watch again."""
    timer.Stop()
    print(f"{what} size {count}")
    print(f"{whose}Real time: {timer.RealTime():.3f} s")
    print(f"{whose}CPU  time: {timer.CpuTime():.3f} s")
    timer.Start()


def _inside(volume: Any, matrix: Any, depth: int | None, way: Way = ()
            ) -> Iterator[tuple[Any, Any, Way]]:  # fmt: skip
    """Every node in ``volume``, each before those in it, ``depth`` of them down."""
    if depth is not None and len(way) >= depth:
        return
    for at, node in enumerate(volume.GetNodes() or ()):
        here, below = matrix @ node.GetMatrix()._xrd, (*way, at)
        yield node, here, below
        yield from _inside(node.GetVolume(), here, depth, below)


def _names(volume: Any, way: Way) -> Iterator[str]:
    """The names of the nodes on a way down from ``volume``."""
    for at in way:
        node = volume.GetNodes()[at]
        yield str(node.GetName())
        volume = node.GetVolume()
