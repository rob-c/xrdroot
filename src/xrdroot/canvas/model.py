"""What a canvas is made of: pads, and the things drawn in them.

A ``TCanvas`` is a ``TPad`` with a window round it, and a pad is a
rectangle - placed as a fraction of the pad it is in, with margins round
the frame its axes are drawn in - and a list of what to draw in it, each
entry with the option it was drawn with: ``"hist same"``, ``"ap"``,
``"colz"``. Pads nest, as entries of that list.

The objects a pad draws are the classes the rest of the library reads - a
histogram is a :class:`~xrdroot.Histogram` here as anywhere - or one of the
drawing classes, the text, lines, boxes and legends, which come back as a
:class:`Primitive`: the class, and its members looked up by name however
deep in its bases ROOT keeps them.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from .colors import Colors

__all__ = ["PRIMITIVES", "Canvas", "Pad", "Primitive", "lookup"]

#: The classes a pad holds that are data, and so picture: the engine objects its
#: histograms, graphs and functions are, as the rest of the library reads them.
def _data_classes() -> tuple[type, ...]:
    """The data classes a pad may hold, imported here rather than at the top so a pad
    being read does not pay for the drawing classes it never holds."""
    from ..efficiency import Efficiency
    from ..function import Function
    from ..graph import Graph
    from ..graph2d import Graph2D
    from ..hist import Histogram
    from ..scatterplot import ScatterPlot
    from ..stacks import MultiGraph, Stack

    return (Stack, MultiGraph, Histogram, Efficiency, Graph, Graph2D, ScatterPlot, Function)


#: The classes a pad holds that are data, and so picture.
DATA: tuple[type, ...] = _data_classes()


def _by_backend(pictures: list[Any], name: str) -> Any:
    """The pad's pictures drawn onto one figure, by the backend ``name`` names.

    Each picture is drawn onto what the last returned, so the pad's data lands on one
    figure; the backend keeps the style and the frame of the first, as ``SAME`` does.
    """
    from ..plot import api as drawing

    figure = None
    for one in pictures:
        figure = drawing.draw_picture(one, figure, name)
    return figure

#: The drawing classes a pad holds that come back as a :class:`Primitive`.
PRIMITIVES = (
    "TFrame",
    "TPave",
    "TPaveText",
    "TPavesText",
    "TPaveLabel",
    "TPaveStats",
    "TDiamond",
    "TPaletteAxis",
    "TLegend",
    "TLegendEntry",
    "TText",
    "TLatex",
    "TLine",
    "TArrow",
    "TBox",
    "TWbox",
    "TEllipse",
    "TArc",
    "TCrown",
    "TMarker",
    "TPolyLine",
    "TCurlyLine",
    "TCurlyArc",
    "TPolyMarker",
    "TGaxis",
    "TColor",
)
#: A bit of ``TObject::fBits`` ROOT's own classes lend to more than one
#: meaning; for text, lines and markers, it says their place is in NDC.
NDC_BIT = 1 << 14
#: ``TCanvas::kIsGrayscale``: the canvas draws every colour as its grey.
GRAYSCALE = 1 << 22


def _flatten(members: dict[str, Any]) -> dict[str, Any]:
    """Every member by name, the nearest base first, as a lookup table.

    The members of a class sit beside the bases it derives from, each of
    those a dictionary of its own; walking them breadth first finds the
    member a class itself declares before one a distant base does.
    """
    found: dict[str, Any] = {}
    layer = [members]
    while layer:
        deeper = []
        for row in layer:
            for name, value in row.items():
                found.setdefault(name, value)
                if isinstance(value, dict) and name[:1] == "T":
                    deeper.append(value)
        layer = deeper
    return found


def lookup(obj: Any, name: str, default: Any = None) -> Any:
    """Member ``name`` of anything this library read, wherever its bases keep it."""
    table = getattr(obj, "_table", None)
    if table is None:
        members = getattr(obj, "members", obj)
        table = _flatten(members) if isinstance(members, dict) else {}
    return table.get(name, default)


class Primitive:
    """One of ROOT's drawing classes: text, a line, a box, a legend, a pave.

    >>> text["fTitle"], text.get("fTextSize")       # doctest: +SKIP
    ('#sqrt{s} = 13 TeV', 0.04)
    """

    __slots__ = ("classname", "members", "_table")

    def __init__(self, classname: str, members: dict[str, Any]) -> None:
        #: The class the file says this is, such as ``TLatex``.
        self.classname = classname
        #: Every member, as it was written.
        self.members = members
        self._table = _flatten(members)

    def get(self, name: str, default: Any = None) -> Any:
        """Member ``name``, from the class or any of its bases, or ``default``."""
        return self._table.get(name, default)

    def __getitem__(self, name: str) -> Any:
        return self._table[name]

    @property
    def name(self) -> str:
        return str(self.get("fName", ""))

    @property
    def ndc(self) -> bool:
        """Whether its place is in the pad's fractions rather than its axes' units."""
        return bool(int(self.get("fBits", 0)) & NDC_BIT)

    def __repr__(self) -> str:
        return f"<{self.classname} {self.name!r}>" if self.name else f"<{self.classname}>"


#: What a colour table holds: colours, and the gradients made among them.
COLOR_CLASSES = frozenset({"TColor", "TLinearGradient", "TRadialGradient"})


def _is_colors(entry: Any) -> bool:
    """Whether a list in a pad is one of the colour tables ROOT saves there - its
    ``ListOfColors`` with an empty slot for each number no colour has."""
    held = [one for one in entry if one is not None] if isinstance(entry, list) else []
    return bool(held) and all(getattr(one, "classname", "") in COLOR_CLASSES for one in held)


class Pad:
    """A ``TPad``: a rectangle of a canvas, and what is drawn in it.

    Its place is a fraction of the pad it is in, and its range is in the
    units of its axes - in powers of ten on an axis drawn logarithmically,
    the way ROOT keeps it.
    """

    __slots__ = ("classname", "members", "_table", "primitives", "colors")

    def __init__(self, classname: str, members: dict[str, Any]) -> None:
        #: The class the file says this is.
        self.classname = classname
        #: Every member, as it was written.
        self.members = members
        self._table = _flatten(members)
        held = members.get("fPrimitives") or []
        options = getattr(held, "options", [""] * len(held))
        #: The colour tables the pad was saved with - ROOT's, then its palette.
        self.colors: list[list[Any]] = [entry for entry in held if _is_colors(entry)]
        #: What the pad draws, in order, each with the option it was drawn with.
        self.primitives: list[tuple[Any, str]] = [
            (entry, str(option))
            for entry, option in zip(held, options, strict=False)
            if not _is_colors(entry)
        ]

    def get(self, name: str, default: Any = None) -> Any:
        """Member ``name``, from the pad or any of its bases, or ``default``."""
        return self._table.get(name, default)

    @property
    def name(self) -> str:
        return str(self.get("fName", ""))

    @property
    def title(self) -> str:
        return str(self.get("fTitle", ""))

    @property
    def pads(self) -> list[Pad]:
        """The pads drawn in this one, in the order they were drawn."""
        return [entry for entry, _option in self.primitives if isinstance(entry, Pad)]

    def walk(self) -> Iterator[Pad]:
        """This pad, then every pad inside it, depth first."""
        yield self
        for pad in self.pads:
            yield from pad.walk()

    @property
    def place(self) -> tuple[float, float, float, float]:
        """Where it is in the pad it is in, as fractions: left, bottom, width, height."""
        return (
            float(self.get("fXlowNDC", 0.0)),
            float(self.get("fYlowNDC", 0.0)),
            float(self.get("fWNDC", 1.0)),
            float(self.get("fHNDC", 1.0)),
        )

    @property
    def margins(self) -> tuple[float, float, float, float]:
        """The margins round its frame, as fractions of it: left, right, bottom, top."""
        return (
            float(self.get("fLeftMargin", 0.1)),
            float(self.get("fRightMargin", 0.1)),
            float(self.get("fBottomMargin", 0.1)),
            float(self.get("fTopMargin", 0.1)),
        )

    @property
    def range(self) -> tuple[float, float, float, float]:
        """Its whole extent in the units of its axes: ``x1, y1, x2, y2``."""
        return tuple(float(self.get(name, 0.0)) for name in ("fX1", "fY1", "fX2", "fY2"))  # type: ignore[return-value]

    @property
    def frame(self) -> tuple[float, float, float, float]:
        """The extent of its frame, as its axes were last drawn: ``xmin, ymin, xmax, ymax``.

        ROOT keeps a logarithmic axis's ends as powers of ten; these are the
        ends themselves.
        """
        ends = [float(self.get(name, 0.0)) for name in ("fUxmin", "fUymin", "fUxmax", "fUymax")]
        if self.logx:
            ends[0], ends[2] = 10 ** ends[0], 10 ** ends[2]
        if self.logy:
            ends[1], ends[3] = 10 ** ends[1], 10 ** ends[3]
        return ends[0], ends[1], ends[2], ends[3]

    @property
    def logx(self) -> bool:
        return bool(self.get("fLogx", 0))

    @property
    def logy(self) -> bool:
        return bool(self.get("fLogy", 0))

    @property
    def logz(self) -> bool:
        return bool(self.get("fLogz", 0))

    @property
    def grid(self) -> tuple[bool, bool]:
        """Whether a grid is drawn along x, and along y."""
        return bool(self.get("fGridx", False)), bool(self.get("fGridy", False))

    @property
    def ticks(self) -> tuple[int, int]:
        """``fTickx`` and ``fTicky``: ticks on the top and right sides as well."""
        return int(self.get("fTickx", 0)), int(self.get("fTicky", 0))

    @property
    def painted(self) -> bool:
        """Whether the pad was drawn before it was saved, and so knows its frame.

        A pad that was drawn holds the ``TFrame`` its axes were drawn in; one
        saved without being drawn has only the range it was made with.
        """
        return any(getattr(entry, "classname", "") == "TFrame" for entry, _ in self.primitives)

    def plot(self, figure: Any = None, backend: Any = None) -> Any:
        """Draw onto a figure: the pad alone, filling a canvas of ROOT's default size.

        With no ``backend`` the pad is drawn as it always was - by matplotlib, pixel for
        pixel, which is what the byte-comparison suite judges. With a backend named it is
        the pad's data, picture by :meth:`picture`, drawn by that backend onto one
        figure: plotly turns a pad over, bokeh zooms it, text writes it as art. The
        chrome a canvas puts round the data - the stats box, a ``COLZ`` scale, the
        frame's own axes - is the default drawing's, and stays with it.
        """
        if backend is not None:
            return _by_backend(self.picture(), str(backend))
        whole = dict(self.members, fXlowNDC=0.0, fYlowNDC=0.0, fWNDC=1.0, fHNDC=1.0)
        return Canvas("TCanvas", {"TPad": whole}).plot(figure)

    def picture(self) -> list[Any]:
        """The pad's data as pictures, in the order the pad holds it.

        Each is :func:`xrdroot.plot.picture` of the object and the option it was drawn
        with - the same conversion whichever backend later draws it. What a pad holds
        that is not data, its text and lines and paves, is not pictured: the default
        drawing paints it, and a backend that cannot is told so by the picture's own
        refusal rather than a wrong layer.
        """
        from ..plot import picture as of

        return [of(entry, option) for entry, option in self.primitives if isinstance(entry, DATA)]

    def save(self, path: Any, **options: Any) -> Any:
        """Draw, and save as whatever the suffix says: ``.png``, ``.pdf``, ``.svg``...

        ``options`` are :meth:`matplotlib.figure.Figure.savefig`'s.
        """
        from matplotlib import rc_context

        from .styles import DRAWING

        figure = self.plot()
        with rc_context(DRAWING):  # the text is drawn now, and unhinted only by this
            figure.savefig(path, **options)
        return path

    def save_as(self, path: Any, **options: Any) -> Any:
        """``TPad::SaveAs``: the same as :meth:`save`."""
        return self.save(path, **options)

    def __repr__(self) -> str:
        return f"<{self.classname} {self.name!r} of {len(self.primitives)} primitives>"


class Canvas(Pad):
    """A ``TCanvas``: the pad a window was, with its size in pixels.

        >>> c = f["c1"]                                 # doctest: +SKIP
        >>> c.width, c.height, [p.name for p in c.pads]
        (700, 500, ['c1_1', 'c1_2'])
        >>> c.save("c1.png")

    :meth:`plot` draws it with matplotlib, one axes per pad, each drawing
    what its pad does with the option it was drawn with.
    """

    __slots__ = ("canvas",)

    def __init__(self, classname: str, members: dict[str, Any]) -> None:
        super().__init__("TPad", members["TPad"])
        self.classname = classname
        #: The members the canvas adds to its pad: sizes, window and flags.
        self.canvas = members

    @property
    def width(self) -> int:
        """``fCw``: how wide the canvas was, in pixels."""
        return int(self.canvas.get("fCw", 0)) or 700

    @property
    def height(self) -> int:
        """``fCh``: how tall the canvas was, in pixels."""
        return int(self.canvas.get("fCh", 0)) or 500

    def palette(self) -> Colors:
        """The colours this canvas draws with: ROOT's, and any it saved."""
        colors = Colors()
        colors.gray = bool(int(lookup(self.canvas.get("TPad", {}), "fBits", 0) or 0) & GRAYSCALE)
        saved = [table for pad in self.walk() for table in pad.colors]
        if saved:
            colors.adopt(saved[0])
        if len(saved) > 1:
            colors.palette = [int(color.get("fNumber", 1)) for color in saved[1]]
        return colors

    def plot(self, figure: Any = None, backend: Any = None) -> Any:
        """Draw onto a figure, made the canvas's size unless one is given.

        Each pad is an axes at its place in the canvas, framed by its
        margins; each thing it holds is drawn with the option it was drawn
        with in ROOT. Anything this does not know how to draw is left out
        with a warning naming it. A ``backend`` named draws the canvas's data
        instead, :meth:`picture` by picture, on that backend's one figure -
        which turns the pads' histograms over, or writes them as art.
        """
        if backend is not None:
            return _by_backend(self.picture(), str(backend))
        from .paint import paint

        return paint(self, figure)

    def __repr__(self) -> str:
        return f"<TCanvas {self.name!r} {self.width}x{self.height} of {len(self.pads)} pads>"
