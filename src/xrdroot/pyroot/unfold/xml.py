"""``TUnfoldBinningXML``: a binning scheme as an XML document, read and written.

The document has a ``BinningNode`` for each node, nested as they are, and an ``Axis`` for each of
its axes, one inside another, with a ``Bin`` for each width - one for a whole run of bins that
are as wide. A node without an axis has its bins' names, and one whose bins have weights of their
own a list of them.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import takewhile
from typing import Any

from ...cppstd.streams import ofstream
from ...unfold import Axis, Scheme
from ..core.wrapping import register_members
from ..vectors import TVectorD
from .schemes import TUnfoldBinning
from .tunfold import VERSION

__all__ = ["TUnfoldBinningXML"]

#: The document type, which ``WriteDTD`` writes and a document names.
DTD = f"""<!-- TUnfold Version {VERSION} -->
<!ELEMENT TUnfoldBinning (BinningNode)+ >
<!ELEMENT BinningNode ((Bins?,BinningNode*)|(Binfactorlist?,Axis,BinningNode*)) >
<!ATTLIST BinningNode name ID #REQUIRED firstbin CDATA "-1"
    factor CDATA "1.">
<!ELEMENT Axis ((Bin+,Axis?)|(Axis)) >
<!ATTLIST Axis name CDATA #REQUIRED lowEdge CDATA #REQUIRED>
<!ELEMENT Binfactorlist (#PCDATA)>
<!ATTLIST Binfactorlist length CDATA #REQUIRED>
<!ELEMENT Bin EMPTY>
<!ATTLIST Bin width CDATA #REQUIRED location CDATA #IMPLIED
    center CDATA #IMPLIED repeat CDATA #IMPLIED>
<!ELEMENT Bins (BinLabel)* >
<!ATTLIST Bins nbin CDATA #REQUIRED>
<!ELEMENT BinLabel EMPTY>
<!ATTLIST BinLabel index CDATA #REQUIRED name CDATA #REQUIRED>
"""

#: What a document starts with.
HEADER = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<!DOCTYPE TUnfoldBinning SYSTEM "tunfoldbinning.dtd">
<TUnfoldBinning>
"""

#: How many of a node's weights go on a line.
PER_LINE = 10

#: How near, in widths, an edge has to be to where even bins would put it to count as even.
EVEN = 1.0e-7


def _elements(node: Any, name: str) -> Iterator[Any]:
    """The elements of this name directly inside a node."""
    child = node.GetChildren()
    while child is not None:
        if child.GetNodeType() == child.kXMLElementNode and child.GetNodeName() == name:
            yield child
        child = child.GetNextNode()


def _attributes(node: Any) -> dict[str, str]:
    """A node's attributes by name."""
    return {str(each.GetName()): str(each.GetValue()) for each in node.GetAttributes() or ()}


def _names(bins: Any, size: int) -> str:
    """The names of a ``Bins`` element's ``size`` bins, each in its place, as the constructor
    reads them."""
    labels = [_attributes(each) for each in _elements(bins, "BinLabel")]
    named = {int(each.get("index", 0)): each["name"] for each in labels if "name" in each}
    last = max((at for at in named if at < size), default=-1)
    return ";".join(named.get(at, "") for at in range(last + 1))


def _run(axis: Axis, start: int) -> int:
    """How many bins from ``start`` on are evenly spaced."""
    width = axis.edges[start + 1] - axis.edges[start]

    def even(at: int) -> bool:
        edge = (at - start + 1) * width + axis.edges[start]
        centre = axis.centre(start) + (at - start) * width
        return (abs(edge - axis.edges[at + 1]) < width * EVEN
                and abs(centre - axis.centre(at)) < width * EVEN)  # fmt: skip

    return 1 + len(list(takewhile(even, range(start + 1, axis.inner))))


def _width(node: Any, found: dict[str, str]) -> float:
    """How wide a ``Bin`` element's bins are; ``node`` is whose axis they are on."""
    width = float(found.get("width", 0.0))
    if width <= 0.0:
        node.Error("AddAxisXML", "bin withd can not be smaller than zero")
    return width


def _repeat(node: Any, found: dict[str, str]) -> int:
    """How many bins a ``Bin`` element stands for: one, where it says fewer."""
    repeat = int(float(found.get("repeat", 1)))
    if repeat < 1:
        node.Warning("AddAxisXML", "attribute repeat=%d changed to repeat=1", repeat)
    return max(repeat, 1)


class TUnfoldBinningXML(TUnfoldBinning):
    """``TUnfoldBinningXML``: :class:`TUnfoldBinning` that an XML document describes."""

    CLASS_TITLE = "Complex binning schemes for TUnfoldDensity"
    classname = "TUnfoldBinningXML"

    # - reading

    @classmethod
    def ImportXML(cls, document: Any, name: Any = None) -> Any:
        """``ImportXML``: the scheme of this name in a document, or nothing."""
        root = document.GetRootNode()
        if root is None or root.GetNodeName() != "TUnfoldBinning":
            return None
        nodes = [(node, _attributes(node)) for node in _elements(root, "BinningNode")]
        named = [node for node, found in nodes
                 if "name" in found and name in (None, found["name"])]  # fmt: skip
        return cls.ImportXMLNode(named[0]) if named else None

    @classmethod
    def ImportXMLNode(cls, node: Any) -> Any:
        """A node of a document, and those inside it, as a scheme."""
        found, size, names = _attributes(node), 0, ""
        for bins in _elements(node, "Bins"):
            size = int(_attributes(bins).get("nbin", 0))
            names = _names(bins, size)
        made = cls(found["name"], size, names or None)
        made.AddAxisXML(node)
        factors = None
        for each in _elements(node, "Binfactorlist"):
            factors = made._weights(each)
        made.SetBinFactor(float(found.get("factor", 1.0)), factors)
        for child in _elements(node, "BinningNode"):
            made.AddBinning(cls.ImportXMLNode(child))
        return made

    def _weights(self, node: Any) -> Any:
        """The weights a ``Binfactorlist`` gives each bin, if it has one for each."""
        length = int(_attributes(node).get("length", 0))
        size = self.GetDistributionNumberOfBins()
        if length != size:
            node.Error("ImportXMLNode", "while reading per-bin factors node=%s length=%d "
                       "(expected %d)", self.GetName(), length, size)  # fmt: skip
            return None
        values = [float(word) for word in str(node.GetText() or "").split()[:length]]
        if len(values) != length:
            node.Error("ImportXMLNode", "while reading per-bin factors TUnfoldBinning=%s "
                       "expected %d found %d", self.GetName(), length, len(values))  # fmt: skip
            return None
        return TVectorD(length, values)

    def AddAxisXML(self, node: Any) -> None:
        """The axis a node of a document has, and those inside it."""
        for axis in [*_elements(node, "Axis")][-1:]:
            found = _attributes(axis)
            edges, flows = [float(found.get("lowEdge", 0.0))], set()
            for each in map(_attributes, _elements(axis, "Bin")):
                repeat = _repeat(node, each)
                if each.get("location") in ("underflow", "overflow"):
                    flows.add(each["location"])
                    continue
                low, width = edges[-1], _width(node, each)
                edges.extend(low + (at + 1) * width for at in range(repeat))
            if len(edges) > 1:
                self._add_axis(found["name"], edges, "underflow" in flows, "overflow" in flows)
            self.AddAxisXML(axis)

    # - writing

    @staticmethod
    def WriteDTD(out: Any = "tunfoldbinning.dtd") -> None:
        """``WriteDTD``: the document type, to a stream or a file."""
        if isinstance(out, str):
            file = ofstream(out)
            file << DTD
            file.close()
        else:
            out << DTD

    def ExportXML(*args: Any) -> int:
        """``binning.ExportXML(file)``, or ``TUnfoldBinningXML::ExportXML(binning, stream,
        writeHeader, writeFooter, indent)``."""
        if len(args) == 2 and isinstance(args[1], str):
            out = ofstream(args[1])
            status = TUnfoldBinningXML.ExportXML(args[0], out, True, True)
            out.close()
            return status
        binning, out, header, footer, indent = (*args, 0)[:5]
        if header:
            out << HEADER
        for piece in _node_text(binning.scheme, int(indent)):
            out << piece
        if footer:
            out << "</TUnfoldBinning>\n"
        return 1 if out.good() else 0


def _node_text(node: Scheme, indent: int) -> Iterator[Any]:
    """A node as a document has it, its numbers left to the stream to format."""
    margin = " " * indent
    yield f'{margin}<BinningNode name="{node.owner.GetName()}" firstbin="{node.first}"'
    if node.weight is None:
        yield from (' factor="', node.constant, '">\n')
    else:
        yield f'>\n{margin} <Binfactorlist length="{node.size}">\n'
        yield from _weight_text(node, margin)
        yield f"{margin} </Binfactorlist>\n"
    if node.axes:
        yield from _axes_text(node, indent)
    elif node.size:
        yield f'{margin} <Bins nbin="{node.size}">\n'
        for at, name in enumerate(node.names[: node.size]):
            yield f'{margin}  <BinLabel index="{at}" name="{name}" />\n'
        yield f"{margin} </Bins>\n"
    for child in node.children:
        yield from _node_text(child, indent + 1)
    yield f"{margin}</BinningNode>\n"


def _weight_text(node: Scheme, margin: str) -> Iterator[Any]:
    """The weights of a node's bins, so many to a line."""
    for at in range(node.size):
        if at % PER_LINE == 0:
            yield f"{margin} "
        yield from (" ", node.factor_of(at + node.first))
        if at % PER_LINE == PER_LINE - 1 or at == node.size - 1:
            yield "\n"


def _axes_text(node: Scheme, indent: int) -> Iterator[Any]:
    """A node's axes, each inside the one before."""
    for at, axis in enumerate(node.axes):
        margin = " " * (indent + 1 + at)
        yield from (f'{margin}<Axis name="{axis.name}" lowEdge="', axis.edges[0], '">\n')
        if axis.underflow:
            yield from _bin_text(f'{margin} <Bin location="underflow"', axis, -1, " />\n")
        start = 0
        while start < axis.inner:
            repeat = _run(axis, start)
            times = f' repeat="{repeat}"' if repeat > 1 else ""
            yield from _bin_text(f"{margin} <Bin{times}", axis, start, " />\n")
            start += repeat
        if axis.overflow:
            yield from _bin_text(f'{margin} <Bin location="overflow"', axis, axis.inner, "/>\n")
    for at in reversed(range(len(node.axes))):
        yield f"{' ' * (indent + 1 + at)}</Axis>\n"


def _bin_text(start: str, axis: Axis, at: int, end: str) -> Iterator[Any]:
    """One ``Bin``, with its width and its centre."""
    yield from (f'{start} width="', axis.width(at), '" center="', axis.centre(at), f'"{end}')


register_members("TUnfoldBinningXML", TUnfoldBinningXML.read)
