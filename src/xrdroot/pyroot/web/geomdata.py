"""``RGeomDescription``: a geometry told to a web page, node by node.

It is the half of ROOT's geometry viewer that needs no browser: the list of the nodes of a
``TGeoManager``, which of them are drawn within the limits set, the JSON a page is sent, what a
page may ask - a search, the nodes below one, to have one hidden - and the answers. All of
that is here; what goes through the tree is :mod:`xrdroot.geom.description`'s.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Sequence
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...geom.description import ALWAYS, AT_THE_BOTTOM, NEVER, Description, Entry, Place, WrongChild
from ...pycxx.runtime.objects import NullPointer
from ..core.refs import load, store
from ..geom.manager import current_manager
from .geomtold import Config, Solids, base_of, drawing, item_of, json_of

__all__ = ["RGeomDescription", "RGeomNodeInfo", "entries_of"]

#: A circle's parts where neither the geometry nor the caller has said.
SEGMENTS = 20
#: The most and the fewest faces drawn for each place: a hundred for each of the places asked
#: for, as if those were no more and no fewer than these.
PLACES = (1000, 5000)
FACES_EACH = 100
#: A geometry of fewer nodes than this is told to a browser's list all at once, and of fewer
#: than the second where the browser has asked for as much as can be told.
AT_ONCE, OFFLINE = 1000, 1000000
#: A search finding more places than this many times those drawn is too much to answer.
TOO_MANY = 10
#: What a search looks at besides a node's name, by what it begins with.
MEMBERS = {"m:": "material", "c:": "color"}
#: What a browser's request is made of.
REQUEST = ("path", "first", "number", "sort", "reverse", "hidden", "reload", "regex")
#: ``TBufferJSON::kSkipTypeInfo + kNoSpaces``.
TERSE = 103


def entries_of(top: Any, volume: Any) -> tuple[list[Entry], list[Any], list[Any]]:
    """The nodes below ``volume`` - ``top`` its own node, where it has one - each once, as it is
    first come to from the top down: what is told of it, the node itself, and its volume."""
    nodes, volumes = [top], [volume]
    numbers = {id(top): 0}

    def visit(above: int) -> None:
        for node in volumes[above].GetNodes() or ():
            if id(node) not in numbers:
                numbers[id(node)] = len(nodes)
                nodes.append(node)
                volumes.append(node.GetVolume())
                visit(numbers[id(node)])

    visit(0)
    entries = []
    for number, (node, held) in enumerate(zip(nodes, volumes, strict=True)):
        entry = Entry(number, str((node or held).GetName()))
        entry.children = [numbers[id(child)] for child in held.GetNodes() or ()]
        entry.matrix = _packed(node.GetMatrix()) if node is not None else []
        _sized(entry, held.GetShape())
        _coloured(entry, held)
        _seen(entry, held)
        entries.append(entry)
    return entries, nodes, volumes


def _packed(matrix: Any) -> list[float]:
    """A placement as a page is sent it: nothing for one that moves nothing, the three numbers
    of a shift, the three of a stretch and a one, the nine of a turn, row by row, or all
    sixteen, column by column."""
    moved, turned = matrix.IsTranslation(), matrix.IsRotation()
    shift = [float(x) for x in matrix.GetTranslation()]
    if matrix.IsScale() and not (moved or turned):
        return [*map(float, matrix.parts()[1]), 1.0]
    if not (turned or matrix.IsScale()):
        return shift if moved else []
    turn = np.reshape(matrix.GetRotationMatrix(), (3, 3))  # and what it stretches by
    if not moved:
        return list(map(float, turn.ravel()))
    columns = np.column_stack([turn.T, np.zeros(3)]).ravel()
    return [*map(float, columns), *shift, 1.0]


def _sized(entry: Entry, shape: Any) -> None:
    if shape is not None and not shape.IsAssembly():
        entry.volume = float(shape.GetDX()) * float(shape.GetDY()) * float(shape.GetDZ())
        entry.faces = 1


def _coloured(entry: Entry, volume: Any) -> None:
    """The colour of a volume's lines, or of its inside where its lines are only black; and the
    material's name and how much is seen through it."""
    from ..core.troot import gROOT

    line, fill = int(volume.GetLineColor()), int(volume.GetFillColor())
    entry.color = str(gROOT.GetColor(fill if line == 1 and fill > 1 else line).AsHexString())
    material = volume.GetMaterial()
    if material is not None:
        entry.material = str(material.GetName())
        entry.opacity = float(np.float32((100 - volume.GetTransparency()) / 100.0))


def _seen(entry: Entry, volume: Any) -> None:
    entry.closed = not volume.IsVisDaughters()
    open_below = bool(entry.children) and not entry.closed
    entry.visible = (AT_THE_BOTTOM if open_below else ALWAYS) if volume.IsVisible() else NEVER


def _names(path: Any) -> list[str]:
    """A path as names: a list of them, or ``/`` and a name for each."""
    if isinstance(path, (str, bytes)) or hasattr(path, "c_str"):
        return [name for name in str(path).split("/") if name]
    return [str(name) for name in path]


class RGeomNodeInfo:
    """``ROOT::RGeomNodeInfo``: what a page shows of the node picked in it."""

    def __init__(self, path: list[str], node: Any, shape: Any, sent: Any) -> None:
        self.path, self.ri = path, sent
        self.node_type, self.node_name = str(node.ClassName()), str(node.GetName())
        self.shape_type, self.shape_name = str(shape.ClassName()), str(shape.GetName())


class RGeomDescription:
    """``ROOT::RGeomDescription``: the nodes of a geometry, and the JSON a page draws it from."""

    __cpp_name__ = "ROOT::RGeomDescription"

    def __init__(self) -> None:
        self.config = Config()
        self._compact, self._offline = 0, False
        self._active = ""
        self._highlighted: tuple[int, ...] = ()
        self._clicked: tuple[int, ...] = ()
        self._signals: list[tuple[Any, Callable[[str], Any]]] = []
        self._forget()

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raise UnsupportedFeatureError(
            f"RGeomDescription::{name} is not supported: xrdroot tells a geometry as the JSON a "
            "web page is sent, and this is not among the methods it has for that")

    def _forget(self) -> None:
        """No geometry: no nodes, nothing chosen, nothing drawn. The limits stay as they are."""
        self.tree = Description([])
        self.nodes: list[Any] = []
        self.volumes: list[Any] = []
        self._cut, self._drawn, self._search, self._found = 0, "", "", ""
        self._solids: Solids | None = None
        self._cut_as = (0, 0)

    # -- the geometry

    def Build(self, geometry: Any, name: Any = "") -> None:
        """``Build(manager, volume)``: the whole geometry, only the first place of the volume
        named drawn of it; or ``Build(volume)``, that volume and what is in it.

        A null ``TGeoVolume *`` or ``TGeoManager *`` - what ``Build((TGeoVolume *)nullptr)``
        hands over - is no geometry at all: nothing is described, and the limits a caller set
        stay as they were. Such a pointer arrives as the translator's null of its class, which
        is not ``None`` and has nothing of the geometry's own to ask.
        """
        self._forget()
        if geometry is None or isinstance(geometry, NullPointer):
            return
        if not hasattr(geometry, "GetTopNode"):
            self._describe(None, geometry)
            return
        self._configure(geometry)
        top = geometry.GetTopNode()
        self._describe(top, top.GetVolume())
        self.tree.chosen = self._way_to_volume(str(name)) if str(name) else ()

    def _configure(self, manager: Any) -> None:
        places = int(manager.GetMaxVisNodes())
        self.config.nsegm, self.config.vislevel = manager.GetNsegments(), manager.GetVisLevel()
        self.config.maxnumnodes = places
        self.config.maxnumfaces = min(max(places, PLACES[0]), PLACES[1]) * FACES_EACH

    def _describe(self, top: Any, volume: Any) -> None:
        entries, self.nodes, self.volumes = entries_of(top, volume)
        self.tree = Description(entries)

    def _way_to_volume(self, name: str) -> tuple[int, ...]:
        """The first place of a volume of that name, the top down; all where there is none."""
        for place in self.tree.places(0, all_of_them=True):
            if place.way and self.volumes[place.entry.number].GetName() == name:
                return place.way
        return ()

    def GetNumNodes(self) -> int:
        return len(self.tree.entries)

    def IsBuild(self) -> bool:
        return self.GetNumNodes() > 0

    # -- how it is told

    def SetJsonComp(self, level: Any = 0) -> None:
        """``SetJsonComp``: the compact level of ``TBufferJSON`` to write at."""
        self._compact = int(level)
        self.ClearDrawData()

    def GetJsonComp(self) -> int:
        return self._compact

    def SetPreferredOffline(self, on: Any) -> None:
        """``SetPreferredOffline``: is a page to be told as much as it may need at once?"""
        self._offline = bool(on)

    def IsPreferredOffline(self) -> bool:
        return self._offline

    # -- what is drawn of it

    def solids(self) -> Solids:
        """What is sent of each solid, made again when how finely it is cut has changed."""
        cut = (self.config.build_shapes, self.config.nsegm or SEGMENTS)
        if self._solids is None or self._cut_as != cut:
            self._solids, self._cut_as = Solids(current_manager(), *cut), cut
        return self._solids

    def _faces(self, number: int) -> int:
        return self.solids().sent(self.volumes[number].GetShape())[1]

    def _told(self, places: list[Place], *, all_nodes: bool = False, sent: int = 0) -> str:
        """The JSON of a drawing of ``places``, with the solids of the nodes from the ``sent``
        largest on."""
        tree = self.tree
        entries = tree.on_the_way(places)
        if all_nodes:
            there = {entry.number for entry in entries}
            entries += [entry for entry in tree.entries if entry.number not in there]
        solids = {}
        for place in places:
            number = place.entry.number
            if place.entry.rank >= sent and number not in solids:
                solids[number] = self.solids().sent(self.volumes[number].GetShape())[0]
        whole = any("shape" in one.members for one in solids.values())
        told = drawing(self.config, entries, len(tree.entries), places, solids)
        return json_of(told, self._compact, solids=whole)

    def ProduceJson(self, all_nodes: Any = False) -> str:
        """``ProduceJson``: what is drawn within the limits, as JSON."""
        config = self.config
        level, counts = self.tree.fitting(config.vislevel, config.maxnumnodes)
        self._cut, _ = self.tree.within(counts, self._faces, nodes=config.maxnumnodes,
                                        faces=config.maxnumfaces)  # fmt: skip
        places = [p for p in self.tree.places(level) if p.entry.rank < self._cut]
        return self._told(places, all_nodes=bool(all_nodes))

    def ProduceDrawData(self) -> None:
        self._drawn = "GDRAW:" + self.ProduceJson()

    def HasDrawData(self) -> bool:
        return bool(self._drawn) and self._cut > 0

    def GetDrawJson(self) -> str:
        return self._drawn

    def ClearDrawData(self) -> None:
        self._drawn = self._found = ""

    def ClearCache(self) -> None:
        """``ClearCache``: make the solids, and everything told of them, again."""
        self._solids, self._search = None, ""
        self.ClearDrawData()

    def ProduceDrawingFor(self, number: Any, out: Any, of_its_volume: Any = False) -> bool:
        """``ProduceDrawingFor``: a drawing of one node alone, or of every node of its volume,
        added to ``out``; ``NO`` where it is not seen."""
        places = []
        if 0 <= int(number) < self.GetNumNodes():
            volume = self.volumes[int(number)]
            places = [p for p in self.tree.places(self.config.vislevel)
                      if p.entry.number == int(number)
                      or (of_its_volume and self.volumes[p.entry.number] is volume)]  # fmt: skip
        store(out, str(load(out)) + (self._told(places) if places else "NO"))
        return bool(places)

    # -- looking for nodes

    def SearchVisibles(self, query: Any, nodes: Any, drawn: Any) -> int:
        """``SearchVisibles``: the nodes whose name begins with ``query`` - or the material, for
        ``m:`` and one, or the colour, for ``c:`` - as a tree of their own, and a drawing."""
        store(nodes, "FOUND:RESET")
        store(drawn, "")
        if not str(query):
            return 0
        matches = _matcher(str(query))
        level = self.config.vislevel
        found = [p for p in self.tree.places(level, all_of_them=True) if matches(p.entry)]
        most = self.config.maxnumnodes
        if not found or 0 < most * TOO_MANY < len(found):
            store(nodes, f"FOUND:Too many {len(found)}" if found else "FOUND:NO")
            return len(found)
        store(nodes, "FESCR:" + json_of(self._hierarchy(found), self._compact))
        store(drawn, "FDRAW:" + self._found_drawn([place for place in found if place.seen]))
        return len(found)

    def _hierarchy(self, found: list[Place]) -> list[Any]:
        """The nodes on the way to what was found, numbered as a tree of only those."""
        top = self.tree.entries[0]
        kept = {0: Entry(0, top.name, visible=top.visible, closed=top.closed, color=top.color)}
        for place in found:
            above = 0
            for number in self.tree.numbers(place.way)[1:]:
                if number not in kept:
                    one = self.tree.entries[number]
                    kept[number] = Entry(len(kept), one.name, [], one.visible, one.closed,
                                         one.color, one.material)  # fmt: skip
                if kept[number].number not in kept[above].children:
                    kept[above].children.append(kept[number].number)
                above = number
        return [base_of(entry) for entry in kept.values()]

    def _found_drawn(self, places: list[Place]) -> str:
        """The drawing of what was found: what is not drawn already is sent with its solids,
        unless that is more than the limits let it be."""
        config = self.config
        counts = self.tree.counted(iter(places))
        _, fits = self.tree.within(counts, self._faces, nodes=config.maxnumnodes,
                                   faces=config.maxnumfaces, skipped=self._cut)  # fmt: skip
        return self._told(places, sent=self._cut if fits else self.GetNumNodes())

    def SetSearch(self, query: Any, found: Any) -> bool:
        """``SetSearch``: what was looked for and the drawing of what it found; was it new?"""
        changed = (self._search, self._found) != (str(query), str(found))
        self._search, self._found = str(query), str(found)
        return changed

    def GetSearch(self) -> str:
        return self._search

    def GetSearchJson(self) -> str:
        return self._found

    def ProduceSearchData(self) -> None:
        """``ProduceSearchData``: the drawing of what was looked for, where there is none yet."""
        if self._search and not self._found:
            self._found = self._searched()

    def _searched(self) -> str:
        nodes, drawn = [""], [""]
        self.SearchVisibles(self._search, nodes, drawn)
        return drawn[0]

    # -- ways through the tree

    def IsPrincipalEndNode(self, number: Any) -> bool:
        """``IsPrincipalEndNode``: is the node drawn, and nothing in it?"""
        entry = self.tree.entries[int(number)]
        return (entry.rank < self._cut and entry.visible > NEVER and entry.drawable
                and not entry.children)  # fmt: skip

    def FindNodeId(self, way: Any) -> int:
        """``FindNodeId``: the node at the end of the way down; -1 for no such way."""
        try:
            return self.tree.numbers([int(at) for at in way])[-1]
        except WrongChild:
            return -1

    def MakeIdsByStack(self, way: Any) -> list[int]:
        """``MakeIdsByStack``: the nodes on the way down; none, and a word, for no such way."""
        try:
            return self.tree.numbers([int(at) for at in way])
        except WrongChild:
            print("Fail to convert stack into list of nodes")
            return []

    def MakeStackByIds(self, numbers: Any) -> list[int]:
        try:
            return list(self.tree.way_by_numbers([int(one) for one in numbers]))
        except WrongChild as wrong:
            print(wrong)
            return []

    def MakeStackByPath(self, path: Any) -> list[int]:
        return list(self.tree.way_by_names(_names(path)) or ())

    def MakePathByStack(self, way: Any) -> list[str]:
        return self.tree.names([int(at) for at in way])

    def MakeNodeInfo(self, way: Any) -> RGeomNodeInfo:
        """``MakeNodeInfo``: the node at a place: its way, its kind, and its solid."""
        number = self.FindNodeId(way)
        shape = self.volumes[number].GetShape()
        node = self.nodes[number] or self.volumes[number]
        return RGeomNodeInfo(self.MakePathByStack(way), node, shape, self.solids().sent(shape)[0])

    # -- what is shown

    def ChangeNodeVisibility(self, path: Any, on: Any) -> bool:
        """``ChangeNodeVisibility``: show or hide the volume of the node there, wherever it is
        placed; was it new?"""
        way = self.tree.way_by_names(_names(path))
        if way is None:
            return False
        volume = self.volumes[self.tree.numbers(way)[-1]]
        if volume.IsVisible() == bool(on):
            return False
        volume.SetVisibility(bool(on))
        for entry in self._of_volume(volume):
            _seen(entry, volume)
        self.ClearDrawData()
        return True

    def _of_volume(self, volume: Any) -> list[Entry]:
        return [entry for entry, one in zip(self.tree.entries, self.volumes, strict=True)
                if one is volume]  # fmt: skip

    def ProduceModifyReply(self, number: Any) -> str:
        """``ProduceModifyReply``: the nodes of the volume that was shown or hidden."""
        entries = self._of_volume(self.volumes[int(number)])
        return "MODIF:" + json_of([base_of(entry) for entry in entries], self._compact)

    def SelectTop(self, path: Any) -> bool:
        """``SelectTop``: draw only the node there and what is in it; was it new?"""
        names = _names(path)
        way = self.tree.way_by_names(names) if names else ()
        if way is None or way == self.tree.chosen:
            return False
        self.tree.chosen = way
        self.ClearDrawData()
        return True

    def GetSelectedStack(self) -> list[int]:
        return list(self.tree.chosen)

    def SetPhysNodeVisibility(self, path: Any, on: Any = True) -> bool:
        """``SetPhysNodeVisibility``: show or hide the node at that place alone; was it new?"""
        way = self.tree.way_by_names(_names(path))
        if way is None or self.tree.shown.get(way) == bool(on):
            return False
        self.tree.shown[way] = bool(on)
        self.ClearDrawData()
        return True

    def ClearPhysNodeVisibility(self, path: Any) -> bool:
        way = self.tree.way_by_names(_names(path))
        there = way is not None and self.tree.shown.pop(way, None) is not None
        if there:
            self.ClearDrawData()
        return there

    def ClearAllPhysVisibility(self) -> bool:
        there = bool(self.tree.shown)
        self.tree.shown.clear()
        self.ClearDrawData()
        return there

    # -- what a page asks

    def ProcessBrowserRequest(self, request: Any = "") -> str:
        """``ProcessBrowserRequest``: all the nodes, where they are few, or some of those in the
        node at the request's path."""
        asked = {"path": [], "first": 0, "number": 100}
        if str(request):
            asked = json.loads(str(request))
            _whole(asked, REQUEST, "ROOT::RBrowserRequest")
        if not asked["path"] and asked["first"] == 0 and self.told_at_once():
            nodes = json_of([base_of(entry) for entry in self.tree.entries], self._compact)
            return f"DESCR:{nodes}:__SELECTED_STACK__:{json_of(self.GetSelectedStack(), TERSE)}"
        return "BREPL:" + json_of(self._reply(asked), self._compact)

    def told_at_once(self) -> bool:
        """Is a browser sent every node, rather than those in the one it opens?"""
        return self.GetNumNodes() < (OFFLINE if self._offline else AT_ONCE)

    def _reply(self, asked: dict[str, Any]) -> Any:
        from ..core.told import Told

        way = self.tree.way_by_names(asked["path"]) if asked["path"] else None
        children, above = self._listed(asked["path"], way)
        first = int(asked["first"])
        ways = [(*above, at) if asked["path"] else () for at in range(len(children))]
        items = [self.refined(item_of(self.tree.entries[child], self._alone(child, one)), one)
                 for child, one in zip(children, ways, strict=True)]
        return Told("ROOT::RBrowserReply", {"path": list(asked["path"]),
                    "nchilds": len(children), "first": first,
                    "nodes": items[first : first + int(asked["number"])]})  # fmt: skip

    def _listed(self, path: Sequence[str], way: tuple[int, ...] | None
                ) -> tuple[list[int], tuple[int, ...]]:  # fmt: skip
        """The nodes in the one at ``path``, and the way to it; the top alone above them all."""
        if not path:
            return [0] if self.tree.entries else [], ()
        if way is None:
            return [], ()
        return self.tree.entries[self.tree.numbers(way)[-1]].children, way

    def _alone(self, number: int, way: tuple[int, ...]) -> int:
        """How a browser's line says a place is seen: as its node is, or shown or not there."""
        said = self.tree.shown.get(way)
        return self.tree.entries[number].visible if said is None else int(said)

    def refined(self, item: Any, way: tuple[int, ...]) -> Any:
        """A browser's line as it is sent: a description of more than the geometry adds to it."""
        item.members.update(top=way == self.tree.chosen, expanded=not way)
        return item

    def ChangeConfiguration(self, text: Any) -> bool:
        """``ChangeConfiguration``: the limits a page has set; were they new?"""
        given = json.loads(str(text))
        _whole(given, tuple(vars(Config())), "ROOT::RGeomConfig")
        made = Config(**{name: given[name] for name in vars(Config())})
        if made == self.config:
            return False
        self.config = made
        self.ClearDrawData()
        return True

    # -- who is told of a change

    def AddSignalHandler(self, whose: Any, called: Any) -> None:
        self._signals.append((whose, called))

    def RemoveSignalHandler(self, whose: Any) -> None:
        self._signals = [one for one in self._signals if one[0] is not whose]

    def IssueSignal(self, whose: Any, kind: Any) -> None:
        """``IssueSignal``: tell everybody but the one whose doing it is."""
        for owner, called in list(self._signals):
            if whose is None or owner is not whose:
                called(str(kind))

    def SavePrimitive(self, out: Any, name: Any) -> None:
        """``SavePrimitive``: the C++ that sets what is set here, ``name`` before each call."""
        config = self.config
        calls = [("SetVisLevel", config.vislevel, config.vislevel),
                 ("SetMaxVisNodes", config.maxnumnodes, config.maxnumnodes),
                 ("SetMaxVisFaces", config.maxnumfaces, config.maxnumfaces),
                 ("SetTopVisible", config.showtop, "true"),
                 ("SetBuildShapes", config.build_shapes != 1, config.build_shapes),
                 ("SetNSegments", config.nsegm, config.nsegm),
                 ("SetDrawOptions", config.drawopt, f'"{config.drawopt}"'),
                 ("SetJsonComp", self._compact, self._compact)]  # fmt: skip
        out << "".join(f"   {name}{call}({value});\n" for call, said, value in calls if said)


def _whole(given: dict[str, Any], names: Iterable[str], classname: str) -> None:
    """Refuse JSON that leaves a member out, at which ROOT stops altogether."""
    missing = [name for name in names if name not in given]
    if missing:
        raise UnsupportedFeatureError(
            f"the JSON of a {classname} without its {', '.join(missing)} is not supported: "
            "TBufferJSON reads a class with every member there; give each of them a value")


def _matcher(query: str) -> Callable[[Entry], bool]:
    """Whether a node's name - or its material or colour - has a match of a regular expression
    in it. A star with nothing before it to repeat counts for nothing, as in ROOT's own kind of
    expression, and what is no expression matches nothing."""
    member = MEMBERS.get(query[:2], "name")
    text = (query[2:] if member != "name" else query).lstrip("*")
    try:
        expression = re.compile(text) if text else None
    except re.error:
        expression = None
    if expression is None:
        return lambda entry: False
    return lambda entry: expression.search(str(getattr(entry, member))) is not None


def _setting(member: str, kind: Callable[[Any], Any], default: Any) -> tuple[Any, Any]:
    """The getter and the setter of one limit; setting one asks for the drawing again."""

    def get(self: RGeomDescription) -> Any:
        return getattr(self.config, member)

    def put(self: RGeomDescription, value: Any = default) -> None:
        setattr(self.config, member, kind(value))
        self.ClearDrawData()

    return get, put


for _getter, _setter, _member, _kind, _default in (
    ("GetMaxVisNodes", "SetMaxVisNodes", "maxnumnodes", int, 0),
    ("GetMaxVisFaces", "SetMaxVisFaces", "maxnumfaces", int, 0),
    ("GetVisLevel", "SetVisLevel", "vislevel", int, 3),
    ("GetTopVisible", "SetTopVisible", "showtop", bool, True),
    ("IsBuildShapes", "SetBuildShapes", "build_shapes", int, 1),
    ("GetNSegments", "SetNSegments", "nsegm", int, 0),
    ("GetDrawOptions", "SetDrawOptions", "drawopt", str, ""),
):
    _get, _put = _setting(_member, _kind, _default)
    _get.__name__, _put.__name__ = _getter, _setter
    setattr(RGeomDescription, _getter, _get)
    setattr(RGeomDescription, _setter, _put)


def _kept(name: str, member: str, kind: Callable[[Any], Any]) -> None:
    """``SetX`` and ``GetX`` of what a page has picked: setting it says whether it was new."""

    def put(self: RGeomDescription, value: Any) -> bool:
        made = kind(value)
        changed = getattr(self, member) != made
        setattr(self, member, made)
        return bool(changed)

    def get(self: RGeomDescription) -> Any:
        held = getattr(self, member)
        return list(held) if isinstance(held, tuple) else held

    put.__name__, get.__name__ = f"Set{name}", f"Get{name}"
    setattr(RGeomDescription, put.__name__, put)
    setattr(RGeomDescription, get.__name__, get)


_kept("ActiveItem", "_active", str)
_kept("HighlightedItem", "_highlighted", lambda way: tuple(int(at) for at in way))
_kept("ClickedItem", "_clicked", lambda way: tuple(int(at) for at in way))
