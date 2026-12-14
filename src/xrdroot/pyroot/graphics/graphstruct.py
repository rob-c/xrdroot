"""``TGraphStruct``: boxes of text and the arrows between them, laid out as graphviz does.

A macro adds ``TGraphNode``\\ s and ``TGraphEdge``\\ s, gives them colours and fonts, and draws
the structure; where each stands is worked out when it is drawn. ROOT asks graphviz's ``dot``
for that and here :mod:`xrdroot.layered` does it, which puts the nodes in the same layers and
order - where several places along a layer are as good, it need not choose the same one.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from typing import Any, ClassVar

from ...colors import saved
from ...layered import HEIGHT, WIDTH, lay_out
from ..core.collections import TList
from ..core.objects import TObject, _cpp_string
from .drawn import Drawn
from .shapes import TArrow, TEllipse, TPolyLine
from .text import TLatex

__all__ = ["TGraphEdge", "TGraphNode", "TGraphStruct"]

#: What a name is written as in a ``.dot`` file without quotes about it.
PLAIN = re.compile(r"[A-Za-z_]\w*|-?(\.\d+|\d+(\.\d*)?)", re.ASCII)
#: How many pixels each character of a node's name is wide in graphviz's 14-point Times, as
#: ROOT 6.40's graphviz measures it; any other is :data:`COMMON`.
ADVANCES = {
    3: "'",
    4: "|",
    5: " ,./:;\\ijlt",
    6: "!()-I[]`fr",
    7: "Js",
    8: "\"?acez",
    10: "FPS~",
    11: "+<=>ELTZ",
    12: "BCR",
    13: "ADGHKNOQUVXYw",
    15: "&m",
    16: "%",
    17: "@M",
    18: "W",
}
COMMON = 9
PIXELS = {one: wide for wide, ones in ADVANCES.items() for one in ones}
#: A pixel of a name in points, the room left about it, and how much wider than the name the
#: ellipse round it is: ``dot``'s, for an ellipse 36 points high round one line.
POINT, PADDING, ROUND = 0.75, 16.0, 1 / math.sqrt(1 - (24.5 / HEIGHT) ** 2)
#: The arrow at an edge's end: its size in the pad, its shape and its angle.
ARROW_SIZE, ARROW_SHAPE, ARROW_ANGLE = 0.03, "|>", 38.0


def _like(made: Drawn, held: Drawn, *groups: str) -> Any:
    """``made`` with the attributes of ``held`` whose members start as one of ``groups``."""
    made.members.update({member: value for member, value in held.members.items()
                         if member.startswith(groups)})  # fmt: skip
    return made


#: The attributes a macro gives back, in ROOT's order, and the value each is left out at -
#: ``None`` where ROOT always writes it.
SAVED: dict[str, float | None] = {
    "FillColor": None, "FillStyle": None, "LineColor": 1, "LineStyle": 1, "LineWidth": 1,
    "TextAlign": None, "TextColor": None, "TextFont": None, "TextSize": None,
}  # fmt: skip


def _saved_look(held: Drawn, out: list[str], variable: str) -> None:
    """A ``Set`` for each attribute ``held`` has, as ``SaveAttributes`` writes them."""
    for name, usual in SAVED.items():
        value = held.members.get(f"f{name}")
        if value is not None and value != usual:
            written = saved(value) if name.endswith("Color") else f"{value:g}"
            out.append(f"   {variable}->Set{name}({written});")


def _variables(nodes: Iterable[TGraphNode]) -> dict[int, str]:
    """Each node's variable in a macro: its name as ROOT has it, if C++ would take that."""
    named: dict[int, str] = {}
    for node in nodes:
        wanted = str(node.GetName())
        free = wanted.isidentifier() and wanted.isascii() and wanted not in named.values()
        named[id(node)] = wanted if free else f"graphnode{len(named)}"
    return named


class TGraphNode(Drawn):
    """``TGraphNode(name, title)``: an ellipse with its title written across it."""

    classname = "TGraphNode"
    groups: ClassVar[tuple[str, ...]] = ("line", "fill", "text")

    def __init__(self, name: str = "", title: str = "") -> None:
        super().__init__(fName=str(name), fTitle=str(title), fX=0.0, fY=0.0, fW=0.0, fH=0.0)

    def SetTextAngle(self, angle: float) -> None:
        """Nothing: a node's title is always level."""

    def width(self) -> float:
        """How wide the ellipse is: enough for the node's *name*, which is what graphviz would
        write in it, and not for the title that ROOT does."""
        name = sum(PIXELS.get(one, COMMON) for one in self.GetName()) * POINT
        return max(WIDTH, (name + PADDING) * ROUND)

    def pieces(self, pad: Any = None) -> list[tuple[Any, str]]:
        """``Paint``: the ellipse, and the title in its middle."""
        m = self.members
        shape = TEllipse(m["fX"], m["fY"], m["fW"], m["fH"])
        text = _like(TLatex(m["fX"], m["fY"], m["fTitle"]), self, "fText")
        text.SetTextAlign(22)
        return [(_like(shape, self, "fLine", "fFill"), ""), (text, "")]

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """Nothing: the structure writes its nodes."""


class TGraphEdge(Drawn):
    """``TGraphEdge(n1, n2)``: an arrow from one node to another."""

    classname = "TGraphEdge"
    groups: ClassVar[tuple[str, ...]] = ("line",)

    def __init__(self, n1: TGraphNode | None = None, n2: TGraphNode | None = None) -> None:
        super().__init__(fName="TGraphEdge", fTitle="Graph edge class")
        self._nodes = n1, n2
        self._points: Sequence[tuple[float, float]] = ()
        self._tip = 0.0, 0.0

    def GetNode1(self) -> TGraphNode | None:
        return self._nodes[0]

    def GetNode2(self) -> TGraphNode | None:
        return self._nodes[1]

    def pieces(self, pad: Any = None) -> list[tuple[Any, str]]:
        """``Paint``: the line, and the arrow from its end to the second node."""
        if not self._points:
            return []
        xs, ys = zip(*self._points, strict=True)
        line = _like(TPolyLine(len(xs), xs, ys), self, "fLine")
        arrow = TArrow(xs[-1], ys[-1], *self._tip, ARROW_SIZE, ARROW_SHAPE)
        arrow.SetAngle(ARROW_ANGLE)
        arrow.SetLineColor(self.members["fLineColor"])
        arrow.SetFillColor(self.members["fLineColor"])
        return [(line, ""), (arrow, ARROW_SHAPE)]

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """Nothing: the structure writes its edges."""


class TGraphStruct(Drawn):
    """The nodes and the edges, and the margin about them in the units they are placed in."""

    classname = "TGraphStruct"

    def __init__(self) -> None:
        super().__init__(fName="TGraphStruct", fTitle="Graph structure class")
        self._nodes, self._edges = TList(), TList()
        self._margin = 10.0
        self._size = 0.0, 0.0

    def AddNode(self, node: TGraphNode | str, title: str = "") -> TGraphNode:
        """A node made, or added - or the one already here of that name, as it is."""
        if isinstance(node, TGraphNode):
            self._nodes.Add(node)
            return node
        for held in self._nodes:
            if held.GetName() == str(node):
                return held  # type: ignore[no-any-return]
        return self.AddNode(TGraphNode(node, title))

    def AddEdge(self, edge: TGraphEdge | TGraphNode, to: TGraphNode | None = None) -> TGraphEdge:
        """An edge made between two nodes, or added."""
        made = edge if isinstance(edge, TGraphEdge) else TGraphEdge(edge, to)
        self._edges.Add(made)
        return made

    def GetListOfNodes(self) -> TList:
        return self._nodes

    def GetListOfEdges(self) -> TList:
        return self._edges

    def SetMargin(self, m: float = 10) -> None:
        self._margin = float(m)

    def _ends(self) -> list[tuple[int, int]]:
        """Each edge by its nodes' places in the list."""
        at = {id(node): number for number, node in enumerate(self._nodes)}
        return [(at[id(edge.GetNode1())], at[id(edge.GetNode2())]) for edge in self._edges]

    def Layout(self) -> int:
        """Work out where everything is, and say 0: that nothing went wrong."""
        widths = [node.width() for node in self._nodes]
        placed = lay_out(widths, self._ends())
        for node, (x, y), width in zip(self._nodes, placed.nodes, widths, strict=True):
            node.members.update(fX=x, fY=y, fW=width / 2, fH=HEIGHT / 2)
        for edge, route in zip(self._edges, placed.edges, strict=True):
            edge._points, edge._tip = route
        self._size = placed.size
        return 0

    def Draw(self, option: str = "") -> None:
        """Lay it out, give the pad its range, and draw each node and edge in the pad."""
        from .pads import gPad

        self.Layout()
        super().Draw(option)
        across, up = self._size
        gPad.Range(-self._margin, -self._margin, across + self._margin, up + self._margin)
        for held in (*self._nodes, *self._edges):
            held.Draw(option)

    def pieces(self, pad: Any = None) -> list[tuple[Any, str]]:
        """Nothing of its own: its nodes and edges are in the pad beside it."""
        return []

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """The statements that make it again: its nodes, its edges and its ``Draw``."""
        out += ["   ", "   TGraphStruct *graphstruct = new TGraphStruct();"]
        named = _variables(self._nodes)
        for node in self._nodes:
            said = node.GetName(), node.GetTitle()
            given = ", ".join(f'"{_cpp_string(text)}"' for text in said)
            variable = named[id(node)]
            out.append(f"   TGraphNode *{variable} = graphstruct->AddNode({given});")
            _saved_look(node, out, variable)
        for at, edge in enumerate(self._edges):
            ends = ", ".join(named[id(node)] for node in (edge.GetNode1(), edge.GetNode2()))
            declared = "" if at else "TGraphEdge *"
            out += ["   ", f"   {declared}graphedge = new TGraphEdge({ends});",
                    "   graphstruct->AddEdge(graphedge);"]  # fmt: skip
            _saved_look(edge, out, "graphedge")
        TObject.SavePrimitiveDraw(out, "graphstruct", option)

    def DumpAsDotFile(self, filename: str) -> None:
        """The structure as graphviz writes one, after it has been laid out."""
        if not filename:
            return
        self.Layout()
        named = [_dot_name(str(node.GetName())) for node in self._nodes]
        ends = self._ends()
        across, up = self._size
        lines = [f'graph [bb="0 0 {round(across)} {up:g}"];', 'node [label="\\N"];']
        for number, name in enumerate(named):
            lines += [f"{name} -> {named[head]};" for tail, head in sorted(ends) if tail == number]
            if not any(number in edge for edge in ends):
                lines.append(f"{name};")
        with open(filename, "w", encoding="utf-8") as out:
            out.write("".join(["digraph GVGraph {\n", *(f"\t{line}\n" for line in lines), "}\n"]))


def _dot_name(name: str) -> str:
    """A name as the language of ``.dot`` files has it."""
    return name if PLAIN.fullmatch(name) else '"' + name.replace('"', '\\"') + '"'
