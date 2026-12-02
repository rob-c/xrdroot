"""``PlotWidget``: the workbench's plot, painted natively with ``QPainter``.

The workbench decides what is on the plot - the bars of a histogram, the curve a study fitted,
the window it looked in - and hands it over as the plain data of
:mod:`xrdroot.gui.bench.plotdata`. This widget decides only how that is painted, and turns
three gestures back into data: a drag across the frame is a range, a click is a position, a
double click is *show it all again*. The numbers behind all three are
:mod:`xrdroot.gui.bench.axes`, so what the picture shows and what a drag says agree by
construction.

Painting is parsed out into the small functions below, one element each - a band, the bars,
their error bars, a curve, the heat map, the axes, the corner's notes - because a single
``paintEvent`` that drew everything would be the one function in the package nobody could
change. Qt is imported where a widget is made rather than at import, so a headless machine
can import the workbench and never touch Qt at all.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

import numpy as np

from ..bench import axes
from ..bench.plotdata import Bars, Cells, Curve, PlotData
from ..window import qt_modules

__all__ = ["PALETTE", "SEQUENTIAL", "Box", "PlotWidget", "bin_sentence", "frame_box", "ink",
           "scales_for", "x_range"]  # fmt: skip

#: The colour each thing the plot draws is given. A reader learns four hues once - blue is the
#: histogram being explored, grey what it looked like before the selection, orange what a study
#: subtracted, red a function drawn over the bars - and the bands reuse the first and the last.
#: Text, frames and the background are *not* here: they come from the window's own palette, so
#: a dark theme is as readable as a light one.
PALETTE: dict[str, str] = {
    "data": "#3b7dd8",
    "before": "#a9b1b9",
    "subtracted": "#dd8b1a",
    "curve": "#c93a2e",
    "selection": "#3b7dd8",
    "window": "#2f9e44",
    "sideband": "#d9a520",
}

#: How see-through a shaded range is: enough to mark it, little enough that the bars under it
#: still read as bars rather than as a wash of colour.
BAND_ALPHA = 0.22

#: How see-through the corner's notes box is: it sits over the bars, and what is behind it
#: must still be guessed at rather than hidden.
NOTE_ALPHA = 0.85

#: A perceptual sequential palette for a heat map: viridis' own stops, dark violet through teal
#: to yellow, written out so that a cell gets a colour with no dependency and no colour science.
#: Sequential and perceptually even is what makes a heat map readable - a rainbow invents
#: boundaries that are not in the data.
SEQUENTIAL: tuple[str, ...] = (
    "#440154", "#46327e", "#365c8d", "#277f8e", "#1fa187", "#4ac16d", "#a0da39", "#fde725",
)

#: The room the frame leaves around itself: the y tick labels and the y axis name on the left,
#: the title above, the x tick labels and the x axis name below, a small margin on the right.
MARGIN_LEFT, MARGIN_RIGHT, MARGIN_TOP, MARGIN_BOTTOM = 62.0, 18.0, 30.0, 48.0

#: The strip a heat map's colour bar takes on the right of the frame, the gap before it, and
#: the room its two end labels need after it.
COLOURBAR_WIDTH, COLOURBAR_GAP, COLOURBAR_LABELS = 14.0, 14.0, 34.0

#: A frame never shrinks past this, however small the widget is: a drag still means something
#: in a window too short to draw a whole plot in.
MINIMUM_FRAME = 24.0

#: A drag shorter than this many pixels is a click - a hand shakes by a pixel or two, and a
#: range that narrow is not what anybody meant.
CLICK_PIXELS = 3.0

#: The size the plot asks for in a layout, and the smallest it will accept one.
PREFERRED, MINIMUM = (640, 420), (320, 200)

#: The label size in pixels, the length of a tick mark, the half-width of a label's box and its
#: height, the half-width of an error bar's cap, and the room a name is set back from its axis.
TEXT_PIXELS, NAME_PIXELS, TICK_PIXELS = 11, 12, 4.0
LABEL_HALF, LABEL_HEIGHT, CAP_PIXELS = 90.0, 16.0, 3.0
TITLE_GAP, AXIS_NAME_GAP, YNAME_GAP = -24.0, 22.0, 44.0

#: The padding inside the corner's notes box, in pixels.
NOTE_PADDING = 6.0

#: What a ``QPainter`` is as far as this module is concerned: Qt is imported lazily and no stub
#: says what one is, so what is painted with is held as the widest type there is.
Painter = Any


def _qt() -> Tools:
    """Qt's two modules the painting reaches, asked for once per element drawn.

    Points, sizes and rectangles are QtCore's and the paint itself is QtGui's, and the pair is
    named rather than unpacked so that a helper using only one of them still reads plainly.
    """
    core, gui, _widgets = qt_modules()
    return Tools(core=core, gui=gui)


class Tools(NamedTuple):
    """The two modules a painter reaches: QtCore for geometry and enums, QtGui for the paint."""

    core: Any
    gui: Any


class Box(NamedTuple):
    """The plotting area in pixels - the frame the data is drawn inside, y down."""

    left: float
    top: float
    right: float
    bottom: float

    def width(self) -> float:
        """How wide the frame is."""
        return self.right - self.left

    def height(self) -> float:
        """How tall the frame is."""
        return self.bottom - self.top

    def contains(self, x: float, y: float) -> bool:
        """Whether a point in widget coordinates is inside the frame."""
        return self.left <= x <= self.right and self.top <= y <= self.bottom


def frame_box(plot: PlotData, width: float, height: float) -> Box:
    """Where the frame goes in a widget (or an image) of this size.

    The margins are the room the labels take, and a heat map needs a colour bar on the right,
    so the frame is what is left. It never shrinks past a minimum: a widget dragged small must
    still show a frame to drag in rather than a negative rectangle.
    """
    bar = COLOURBAR_WIDTH + COLOURBAR_GAP + COLOURBAR_LABELS if plot.cells is not None else 0.0
    right = MARGIN_RIGHT + bar
    return Box(MARGIN_LEFT, MARGIN_TOP, max(float(width) - right, MARGIN_LEFT + MINIMUM_FRAME),
               max(float(height) - MARGIN_BOTTOM, MARGIN_TOP + MINIMUM_FRAME))  # fmt: skip


def x_range(plot: PlotData) -> tuple[float, float]:
    """The horizontal span of what is drawn: the bars' edges, else a heat map's, else a curve's."""
    if plot.bars:
        return float(np.min(plot.bars[0].edges)), float(np.max(plot.bars[0].edges))
    if plot.cells is not None:
        return float(np.min(plot.cells.x_edges)), float(np.max(plot.cells.x_edges))
    if plot.curves:
        return float(np.min(plot.curves[0].x)), float(np.max(plot.curves[0].x))
    return 0.0, 1.0


def scales_for(plot: PlotData, box: Box) -> tuple[axes.Scale, axes.Scale]:
    """The two data-to-pixel maps of ``plot`` across ``box``: x left to right, y bottom up."""
    cells = plot.cells
    drawn = (float(np.min(cells.y_edges)), float(np.max(cells.y_edges))) if cells is not None else (
        axes.y_range(plot))  # fmt: skip
    low, high = x_range(plot)
    return (axes.Scale(low, high, box.left, box.right),
            axes.Scale(drawn[0], drawn[1], box.bottom, box.top, log=plot.log_y))  # fmt: skip


def _primary(plot: PlotData) -> Bars:
    """The bars a hover reads: the ones being explored, else the first there are.

    A plot with no bars at all is never asked - :attr:`PlotData.empty` is what a hover checks
    first - so the fallback only has to choose between styles.
    """
    explored = _explored(plot)
    return explored[0] if explored else plot.bars[0]


def _index(edges: Any, value: float) -> int:
    """The bin of ``edges`` that ``value`` falls in, held inside the histogram's own bins."""
    found = int(np.searchsorted(edges, value, side="right")) - 1
    return min(max(found, 0), len(edges) - 2)


def _number(value: float) -> str:
    """A number as short as it can be said: 412, 4.95, 20.3, 1e+06."""
    return f"{value:g}"


def _short(value: float) -> str:
    """A number to three figures, for a colour scale's ends, where the last digit is noise."""
    return f"{value:.3g}"


def bin_sentence(plot: PlotData, box: Box, x: float, y: float) -> str:
    """What the plot says about the spot under the mouse, and nothing outside the frame.

    A reader hovering a histogram wants the bin's number, its edges and its contents with the
    error; a heat map has two dimensions to name instead of one. The sentence is the same one
    a tooltip shows and a status bar echoes, so it is built here rather than in either.
    """
    if plot.empty or not box.contains(x, y):
        return ""
    xs, ys = scales_for(plot, box)
    cells = plot.cells
    if cells is not None:
        return _cell_sentence(cells, xs, ys, x, y)
    return _bar_sentence(_primary(plot), xs, x)


def _bar_sentence(bars: Bars, xs: axes.Scale, x: float) -> str:
    """The sentence for the bin of ``bars`` that holds this pixel."""
    index = _index(bars.edges, xs.to_data(x))
    low, high = float(bars.edges[index]), float(bars.edges[index + 1])
    count, error = float(bars.values[index]), float(bars.errors[index])
    return (f"bin {index + 1}: {_number(low)} to {_number(high)}, "
            f"{_number(count)} entries ± {_number(error)}")  # fmt: skip


def _cell_sentence(cells: Cells, xs: axes.Scale, ys: axes.Scale, x: float, y: float) -> str:
    """The sentence for the heat map's cell under this pixel: both edges and the value."""
    column = _index(cells.x_edges, xs.to_data(x))
    row = _index(cells.y_edges, ys.to_data(y))
    x_low, x_high = float(cells.x_edges[column]), float(cells.x_edges[column + 1])
    y_low, y_high = float(cells.y_edges[row]), float(cells.y_edges[row + 1])
    count = float(cells.values[column, row])
    return (f"x {_number(x_low)} to {_number(x_high)}, y {_number(y_low)} to {_number(y_high)}: "
            f"{_number(count)} entries")  # fmt: skip


# -- the colours ---------------------------------------------------------------------------


def ink(widget: Any) -> dict[str, str]:
    """The picture's colours: the hues the styles mean, plus the window's own ink and paper.

    Taking the text, the frame and the background from the widget's palette is what makes the
    plot legible in a dark theme without a second set of colours to keep in step.
    """
    qt = _qt()
    palette = widget.palette()
    text = palette.color(qt.gui.QPalette.ColorRole.WindowText).name()
    return {**PALETTE, "text": text, "frame": text,
            "background": palette.color(qt.gui.QPalette.ColorRole.Base).name()}  # fmt: skip


def _colour(name: str, alpha: float | None = None) -> Any:
    """One of the plot's colours as Qt knows it, made see-through when an alpha is given."""
    qt = _qt()
    made = qt.gui.QColor(name)
    if alpha is not None:
        made.setAlphaF(alpha)
    return made


def _pen(colour: Any, width: float = 1.0) -> Any:
    """A pen of one colour, ``width`` pixels wide, drawn the same at any zoom."""
    qt = _qt()
    pen = qt.gui.QPen(colour)
    pen.setWidthF(width)
    pen.setCosmetic(True)
    return pen


def _font(painter: Painter, pixels: int, bold: bool = False) -> None:
    """Set the label size on ``painter``: the tick labels are many, so the text stays small."""
    qt = _qt()
    font = qt.gui.QFont(painter.font())
    font.setPixelSize(pixels)
    font.setBold(bold)
    painter.setFont(font)


def _sequential(portion: float) -> Any:
    """The colour a cell this far up a heat map's scale is given, interpolated between stops."""
    qt = _qt()
    place = min(max(portion, 0.0), 1.0) * (len(SEQUENTIAL) - 1)
    stop = min(int(place), len(SEQUENTIAL) - 2)
    start, end = qt.gui.QColor(SEQUENTIAL[stop]), qt.gui.QColor(SEQUENTIAL[stop + 1])
    mix = place - stop
    return qt.gui.QColor(
        round(start.red() + (end.red() - start.red()) * mix),
        round(start.green() + (end.green() - start.green()) * mix),
        round(start.blue() + (end.blue() - start.blue()) * mix),
    )


# -- the picture ---------------------------------------------------------------------------


def _paint_plot(painter: Painter, plot: PlotData, width: float, height: float,
                colours: dict[str, str], band: tuple[float, float] | None) -> None:  # fmt: skip
    """The whole picture, drawn into ``painter``: what the widget shows and what it copies."""
    qt = _qt()
    painter.fillRect(qt.core.QRectF(0.0, 0.0, float(width), float(height)),
                     _colour(colours["background"]))  # fmt: skip
    box = frame_box(plot, width, height)
    if plot.empty:
        _paint_message(painter, plot, box, colours)
        return
    xs, ys = scales_for(plot, box)
    _paint_content(painter, plot, box, xs, ys, colours)
    if band is not None:
        _shade(painter, band[0], band[1], box, colours["selection"])
    _paint_axes(painter, plot, box, xs, ys, colours)
    _paint_notes(painter, plot, box, colours)


def _paint_message(painter: Painter, plot: PlotData, box: Box, colours: dict[str, str]) -> None:
    """The words an empty plot shows instead of a picture, centred in the frame."""
    qt = _qt()
    _font(painter, NAME_PIXELS)
    painter.setPen(_pen(_colour(colours["text"])))
    flags = int(qt.core.Qt.AlignmentFlag.AlignCenter) | int(qt.core.Qt.TextFlag.TextWordWrap)
    painter.drawText(qt.core.QRectF(box.left, box.top, box.width(), box.height()), flags,
                     plot.message or "nothing to plot yet")  # fmt: skip


def _paint_content(painter: Painter, plot: PlotData, box: Box, xs: axes.Scale, ys: axes.Scale,
                   colours: dict[str, str]) -> None:  # fmt: skip
    """Everything that is data, clipped to the frame so a bar taller than the axis stays inside.

    Bands go under the bars because they mark a range of the axis rather than a height, and
    what was there before the selection goes under the selection for the same reason: the
    picture is a stack, and the thing being explored is on top of it.
    """
    qt = _qt()
    painter.save()
    painter.setClipRect(qt.core.QRectF(box.left, box.top, box.width(), box.height()))
    _paint_under(painter, plot, box, xs, ys, colours)
    painter.restore()
    _colourbar_of(painter, plot, box, colours)


def _colourbar_of(painter: Painter, plot: PlotData, box: Box,
                  colours: dict[str, str]) -> None:  # fmt: skip
    """A heat map's colour bar, drawn outside the clip: it is the key to the data, not data."""
    cells = plot.cells
    if cells is not None:
        _paint_colourbar(painter, cells, box, colours)


def _paint_under(painter: Painter, plot: PlotData, box: Box, xs: axes.Scale, ys: axes.Scale,
                 colours: dict[str, str]) -> None:  # fmt: skip
    """The bands, then the heat map or the bars, drawn inside the frame's clip."""
    for band in plot.bands:
        _shade(painter, xs.to_pixel(band.low), xs.to_pixel(band.high), box, colours[band.style])
    cells = plot.cells
    if cells is not None:
        _paint_cells(painter, cells, xs, ys)
        return
    _paint_layers(painter, plot, box, xs, ys, colours)


def _paint_layers(painter: Painter, plot: PlotData, box: Box, xs: axes.Scale, ys: axes.Scale,
                  colours: dict[str, str]) -> None:  # fmt: skip
    """The bars in the order they are stacked, the error bars of the data, then the curves."""
    for bars in _stacked(plot):
        _paint_bars(painter, bars, box, xs, ys, colours)
    for bars in _explored(plot):
        _paint_errors(painter, bars, xs, ys, colours)
    for curve in plot.curves:
        _paint_curve(painter, curve, xs, ys, colours)


def _explored(plot: PlotData) -> list[Bars]:
    """The sets of bars being explored: the ones that carry the error bars."""
    return [bars for bars in plot.bars if bars.style == "data"]


def _stacked(plot: PlotData) -> list[Bars]:
    """The sets of bars in the order they are painted: what was there before, then the data."""
    return [bars for bars in plot.bars if bars.style != "data"] + _explored(plot)


def _shade(painter: Painter, x_low: float, x_high: float, box: Box, colour: str) -> None:
    """Fill the frame between two x pixels with a see-through colour: a band, or the drag."""
    qt = _qt()
    painter.fillRect(qt.core.QRectF(min(x_low, x_high), box.top, abs(x_high - x_low), box.height()),
                     _colour(colour, BAND_ALPHA))  # fmt: skip


def _outline(bars: Bars, box: Box, xs: axes.Scale, ys: axes.Scale) -> list[Any]:
    """The bars as the step outline of a histogram, closed on the axis floor."""
    qt = _qt()
    values = np.nan_to_num(bars.values, nan=0.0, posinf=0.0, neginf=0.0)
    points = [qt.core.QPointF(xs.to_pixel(float(bars.edges[0])), box.bottom)]
    for index in range(len(values)):
        top = ys.to_pixel(float(values[index]))
        left, right = xs.to_pixel(float(bars.edges[index])), xs.to_pixel(
            float(bars.edges[index + 1]))  # fmt: skip
        points.extend((qt.core.QPointF(left, top), qt.core.QPointF(right, top)))
    points.append(qt.core.QPointF(xs.to_pixel(float(bars.edges[-1])), box.bottom))
    return points


def _paint_bars(painter: Painter, bars: Bars, box: Box, xs: axes.Scale, ys: axes.Scale,
                colours: dict[str, str]) -> None:  # fmt: skip
    """One binned distribution: filled with its own colour, outlined a shade stronger."""
    qt = _qt()
    colour = _colour(colours[bars.style])
    painter.setBrush(qt.gui.QBrush(colour))
    painter.setPen(_pen(colour.darker(140), 1.2))
    painter.drawPolygon(qt.gui.QPolygonF(_outline(bars, box, xs, ys)))


def _paint_errors(painter: Painter, bars: Bars, xs: axes.Scale, ys: axes.Scale,
                  colours: dict[str, str]) -> None:  # fmt: skip
    """A line through each bin's top, with the caps that say how far it could be.

    The error bars are drawn in the window's ink rather than the fill's colour: a histogram
    filled solid hides its own colour, and an uncertainty has to be seen against it.
    """
    qt = _qt()
    values = np.nan_to_num(bars.values, nan=0.0, posinf=0.0, neginf=0.0)
    errors = np.nan_to_num(bars.errors, nan=0.0, posinf=0.0, neginf=0.0)
    painter.setPen(_pen(_colour(colours["text"]), 1.0))
    for index in range(len(values)):
        centre = (xs.to_pixel(float(bars.edges[index]))
                  + xs.to_pixel(float(bars.edges[index + 1]))) / 2.0  # fmt: skip
        over, under = ys.to_pixel(float(values[index] + errors[index])), ys.to_pixel(
            float(values[index] - errors[index]))  # fmt: skip
        painter.drawLine(qt.core.QPointF(centre, over), qt.core.QPointF(centre, under))
        painter.drawLine(qt.core.QPointF(centre - CAP_PIXELS, over),
                         qt.core.QPointF(centre + CAP_PIXELS, over))  # fmt: skip


def _paint_curve(painter: Painter, curve: Curve, xs: axes.Scale, ys: axes.Scale,
                 colours: dict[str, str]) -> None:  # fmt: skip
    """A function over the bars as one polyline: dense enough that it reads as smooth."""
    qt = _qt()
    heights = np.nan_to_num(curve.y, nan=0.0, posinf=0.0, neginf=0.0)
    points = [qt.core.QPointF(xs.to_pixel(float(x)), ys.to_pixel(float(y)))
              for x, y in zip(curve.x, heights, strict=False)]  # fmt: skip
    painter.setPen(_pen(_colour(colours["curve"]), 2.0))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    if len(points) > 1:
        painter.drawPolyline(points)


def _cells_ends(cells: Cells) -> tuple[float, float]:
    """The lowest and highest value a heat map holds: the two ends of its colour scale."""
    values = np.nan_to_num(cells.values, nan=0.0, posinf=0.0, neginf=0.0)
    return float(np.min(values)), float(np.max(values))


def _paint_cells(painter: Painter, cells: Cells, xs: axes.Scale, ys: axes.Scale) -> None:
    """A two-dimensional histogram as coloured squares, each in the bin it belongs to.

    The cells are painted without antialiasing and snapped to whole pixels, so that two
    neighbours share one edge: a half-covered edge pixel drawn twice is a seam of a lighter
    colour between every cell, which reads as structure in data that has none.
    """
    qt = _qt()
    low, high = _cells_ends(cells)
    painter.save()
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, False)
    for column in range(len(cells.x_edges) - 1):
        for row in range(len(cells.y_edges) - 1):
            _paint_cell(painter, cells, (column, row), xs, ys, low, (high - low or 1.0))
    painter.restore()


def _paint_cell(painter: Painter, cells: Cells, which: tuple[int, int], xs: axes.Scale,
                ys: axes.Scale, low: float, span: float) -> None:  # fmt: skip
    """One cell: the square between its four edges, coloured by where its value sits.

    Both edges are rounded to the pixel grid rather than the size being rounded, because the
    rounding has to agree with the neighbouring cell's: a shared edge is then one number, so
    there is no pixel between the two cells to be painted twice.
    """
    qt = _qt()
    column, row = which
    left, right = (round(xs.to_pixel(float(cells.x_edges[column]))),
                   round(xs.to_pixel(float(cells.x_edges[column + 1]))))  # fmt: skip
    bottom, top = (round(ys.to_pixel(float(cells.y_edges[row]))),
                   round(ys.to_pixel(float(cells.y_edges[row + 1]))))  # fmt: skip
    value = float(cells.values[column, row])
    painter.fillRect(qt.core.QRectF(left, top, right - left, bottom - top),
                     _sequential((value - low) / span))  # fmt: skip


def _paint_colourbar(painter: Painter, cells: Cells, box: Box,
                     colours: dict[str, str]) -> None:  # fmt: skip
    """The strip right of a heat map that says what a colour means, its ends named.

    It is drawn outside the frame's clip: it is not data, it is the key to the data, and it
    sits beside the frame rather than inside it.
    """
    qt = _qt()
    ends = _cells_ends(cells)
    left = box.right + COLOURBAR_GAP
    gradient = qt.gui.QLinearGradient(left, box.bottom, left, box.top)
    for index, stop in enumerate(SEQUENTIAL):
        gradient.setColorAt(index / (len(SEQUENTIAL) - 1), _colour(stop))
    painter.fillRect(qt.core.QRectF(left, box.top, COLOURBAR_WIDTH, box.height()),
                     qt.gui.QBrush(gradient))  # fmt: skip
    painter.setPen(_pen(_colour(colours["text"])))
    _font(painter, TEXT_PIXELS)
    for value, at in ((ends[1], box.top), (ends[0], box.bottom)):
        _left_aligned(painter, left + COLOURBAR_WIDTH + 2.0, at, _short(value))


def _paint_axes(painter: Painter, plot: PlotData, box: Box, xs: axes.Scale, ys: axes.Scale,
                colours: dict[str, str]) -> None:  # fmt: skip
    """The frame, the ticks and their labels, and the three names a plot has."""
    _paint_frame(painter, box, colours)
    _paint_x_ticks(painter, box, xs, colours)
    _paint_y_ticks(painter, box, ys, plot.log_y, colours)
    _paint_names(painter, plot, box, colours)


def _paint_frame(painter: Painter, box: Box, colours: dict[str, str]) -> None:
    """The box the data is drawn inside: a hairline in the window's own ink."""
    qt = _qt()
    painter.setPen(_pen(_colour(colours["frame"])))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawRect(qt.core.QRectF(box.left, box.top, box.width(), box.height()))


def _paint_x_ticks(painter: Painter, box: Box, xs: axes.Scale, colours: dict[str, str]) -> None:
    """A tick under the frame's edge and a label centred on it for every round value."""
    qt = _qt()
    _font(painter, TEXT_PIXELS)
    painter.setPen(_pen(_colour(colours["frame"])))
    step = axes.tick_step(xs.data_low, xs.data_high)
    for tick in axes.nice_ticks(xs.data_low, xs.data_high):
        at = xs.to_pixel(tick)
        painter.drawLine(qt.core.QPointF(at, box.bottom),
                         qt.core.QPointF(at, box.bottom + TICK_PIXELS))  # fmt: skip
        _centred(painter, at, box.bottom + TICK_PIXELS + 2.0, axes.label(tick, step))


def _paint_y_ticks(painter: Painter, box: Box, ys: axes.Scale, log: bool,
                   colours: dict[str, str]) -> None:  # fmt: skip
    """A tick left of the frame and a label right-aligned against it, decades on a log axis."""
    qt = _qt()
    _font(painter, TEXT_PIXELS)
    painter.setPen(_pen(_colour(colours["frame"])))
    ticks = axes.log_ticks(ys.data_low, ys.data_high) if log else axes.nice_ticks(
        ys.data_low, ys.data_high)  # fmt: skip
    step = axes.tick_step(ys.data_low, ys.data_high)
    for tick in ticks:
        at = ys.to_pixel(tick)
        painter.drawLine(qt.core.QPointF(box.left - TICK_PIXELS, at), qt.core.QPointF(box.left, at))
        text = axes.label(tick, abs(tick)) if log else axes.label(tick, step)
        _right_aligned(painter, box.left - TICK_PIXELS - 2.0, at, text)


def _paint_names(painter: Painter, plot: PlotData, box: Box, colours: dict[str, str]) -> None:
    """The title above the frame and the two axis names beside it, the y's turned upright."""
    painter.setPen(_pen(_colour(colours["text"])))
    middle = (box.left + box.right) / 2.0
    if plot.title:
        _font(painter, NAME_PIXELS, bold=True)
        _centred(painter, middle, box.top + TITLE_GAP, plot.title)
    _font(painter, TEXT_PIXELS)
    _centred(painter, middle, box.bottom + AXIS_NAME_GAP, plot.x_label)
    painter.save()
    painter.translate(box.left - YNAME_GAP, (box.top + box.bottom) / 2.0)
    painter.rotate(-90.0)
    _centred(painter, 0.0, -LABEL_HEIGHT / 2.0, plot.y_label)
    painter.restore()


def _centred(painter: Painter, x: float, top: float, text: str) -> None:
    """``text`` centred on the x pixel ``x``, its top at ``top``."""
    qt = _qt()
    _at(painter, qt.core.QRectF(x - LABEL_HALF, top, 2 * LABEL_HALF, LABEL_HEIGHT),
        qt.core.Qt.AlignmentFlag.AlignHCenter, text)  # fmt: skip


def _right_aligned(painter: Painter, right: float, centre: float, text: str) -> None:
    """``text`` with its right edge at ``right``, level with the y pixel ``centre``."""
    qt = _qt()
    _at(painter, qt.core.QRectF(right - 2 * LABEL_HALF, centre - LABEL_HEIGHT / 2,
                                2 * LABEL_HALF, LABEL_HEIGHT),
        qt.core.Qt.AlignmentFlag.AlignRight, text)  # fmt: skip


def _left_aligned(painter: Painter, left: float, centre: float, text: str) -> None:
    """``text`` with its left edge at ``left``, level with the y pixel ``centre``."""
    qt = _qt()
    _at(painter, qt.core.QRectF(left, centre - LABEL_HEIGHT / 2, 2 * LABEL_HALF, LABEL_HEIGHT),
        qt.core.Qt.AlignmentFlag.AlignLeft, text)  # fmt: skip


def _at(painter: Painter, rect: Any, across: Any, text: str) -> None:
    """Draw ``text`` in ``rect``, aligned ``across`` and vertically centred."""
    qt = _qt()
    painter.drawText(rect, int(across | qt.core.Qt.AlignmentFlag.AlignVCenter), text)


def _note_lines(plot: PlotData) -> list[str]:
    """What the corner box says: how many entries the selection kept, then each note."""
    counted = [f"{plot.entries} entries"] if plot.entries else []
    return counted + [f"{name}: {value}" for name, value in plot.notes]


def _paint_notes(painter: Painter, plot: PlotData, box: Box, colours: dict[str, str]) -> None:
    """The entry count and the study's notes, in a small box in the frame's top-right corner."""
    qt = _qt()
    lines = _note_lines(plot)
    if not lines:
        return
    _font(painter, TEXT_PIXELS)
    metrics = painter.fontMetrics()
    width = max(metrics.horizontalAdvance(line) for line in lines) + 2 * NOTE_PADDING
    height = metrics.height() * len(lines) + 2 * NOTE_PADDING
    left, top = box.right - width - NOTE_PADDING, box.top + NOTE_PADDING
    painter.setPen(_pen(_colour(colours["frame"])))
    painter.setBrush(_brush(qt.gui.QColor(colours["background"]), NOTE_ALPHA))
    painter.drawRoundedRect(qt.core.QRectF(left, top, width, height), 4.0, 4.0)
    painter.setPen(_pen(_colour(colours["text"])))
    for index, line in enumerate(lines):
        bottom = top + NOTE_PADDING + metrics.ascent() + index * metrics.height()
        painter.drawText(qt.core.QPointF(left + NOTE_PADDING, bottom), line)


def _brush(colour: Any, alpha: float) -> Any:
    """A brush of ``colour``, ``alpha`` of the way solid."""
    qt = _qt()
    made = qt.gui.QColor(colour)
    made.setAlphaF(alpha)
    return qt.gui.QBrush(made)


# -- the widget ----------------------------------------------------------------------------

#: The one widget class, made when the first plot is and kept: a class cannot be made without
#: Qt, and Qt must not be imported by a module a headless process may load.
_CLASS: list[Any] = []


def PlotWidget(parent: Any = None) -> Any:
    """The workbench's plot: a ``QWidget`` that paints a :class:`PlotData` and reads gestures.

    It is made rather than subclassed here because the class needs Qt, which this module does
    not import: the class is built on the first call and every later plot is an instance of it,
    so ``isinstance`` works and a widget handed to a layout behaves as any other.
    """
    return _plot_class()(parent)


def _plot_class() -> Any:
    """The ``QWidget`` subclass behind :func:`PlotWidget`, built once, when Qt is first asked."""
    if _CLASS:
        return _CLASS[0]
    core, gui, widgets = qt_modules()

    class _Plot(widgets.QWidget):  # type: ignore[misc, name-defined]
        """A histogram with its axis, its selection and its hover: see :func:`PlotWidget`.

        The widget holds the data and the four gesture callbacks and does nothing else with
        them; every pixel is drawn by the functions above, which paint into a widget's painter
        and into an image's alike, so "copy picture" writes exactly what is on the screen.
        """

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._data = PlotData()
            #: ``(low, high)`` of the range a drag selected, then the callbacks above it.
            self.on_select: list[Callable[[float, float], None]] = []
            #: The x value a click without a drag landed on.
            self.on_click: list[Callable[[float], None]] = []
            #: Escape, which a window binds to *clear the selection*.
            self.on_escape: list[Callable[[], None]] = []
            #: A double click, which means *show it all again*.
            self.on_reset: list[Callable[[], None]] = []
            #: What the plot says about the bin under the mouse, called as it moves.
            self.on_hover: list[Callable[[str], None]] = []
            self._from: float | None = None
            self._to: float | None = None
            self.setMouseTracking(True)
            self.setFocusPolicy(core.Qt.FocusPolicy.StrongFocus)
            self.setMinimumSize(*MINIMUM)
            self.setSizePolicy(widgets.QSizePolicy.Policy.Expanding,
                               widgets.QSizePolicy.Policy.Expanding)  # fmt: skip

        def sizeHint(self) -> Any:
            """The size the plot is worth of a layout."""
            return core.QSize(*PREFERRED)

        def minimumSizeHint(self) -> Any:
            """The size below which the plot stops being a plot."""
            return core.QSize(*MINIMUM)

        def _read_data(self) -> PlotData:
            """What the plot shows."""
            return self._data

        def _write_data(self, plot: PlotData) -> None:
            """Show another plot, painted at once: the workbench's one way in."""
            self._data = plot
            self.update()

        #: What the plot shows, as an attribute: setting it repaints.
        data = property(_read_data, _write_data)

        def set_data(self, plot: PlotData) -> None:
            """Show ``plot`` at once - the workbench's one way of changing the picture."""
            self.data = plot

        def _box(self) -> Box:
            """Where the frame is at the widget's present size."""
            return frame_box(self._data, self.width(), self.height())

        def _clamped(self, x: float) -> float:
            """``x`` held inside the frame: a drag past the edge still means the edge."""
            box = self._box()
            return min(max(x, box.left), box.right)

        def _band(self) -> tuple[float, float] | None:
            """The rubber band's two edges while the button is down, nothing while it is up."""
            if self._from is None or self._to is None:
                return None
            return (self._from, self._to)

        def paintEvent(self, _event: Any) -> None:
            """Draw the plot: the widget's own pixels, the way :meth:`render_image` draws them."""
            painter = gui.QPainter(self)
            painter.setRenderHint(gui.QPainter.RenderHint.Antialiasing, True)
            _paint_plot(painter, self._data, self.width(), self.height(), ink(self), self._band())
            painter.end()

        def render_image(self, width: int, height: int) -> Any:
            """The plot painted into a ``QImage`` of this size, for a test or a copy picture."""
            image = gui.QImage(int(width), int(height), gui.QImage.Format.Format_ARGB32)
            painter = gui.QPainter(image)
            painter.setRenderHint(gui.QPainter.RenderHint.Antialiasing, True)
            _paint_plot(painter, self._data, width, height, ink(self), self._band())
            painter.end()
            return image

        def save(self, path: Any) -> str:
            """The plot written as a PNG, at the size it is on screen, and where it went."""
            self.render_image(self.width() or PREFERRED[0],
                              self.height() or PREFERRED[1]).save(str(path), "PNG")  # fmt: skip
            return str(path)

        def mousePressEvent(self, event: Any) -> None:
            """Start a drag inside the frame; anything else is the window's to handle."""
            spot = event.position()
            if event.button() != core.Qt.MouseButton.LeftButton or not self._box().contains(
                    spot.x(), spot.y()):  # fmt: skip
                super().mousePressEvent(event)
                return
            self._from = self._to = self._clamped(spot.x())
            self.update()

        def mouseMoveEvent(self, event: Any) -> None:
            """Stretch the rubber band while dragging, and read out the bin under the mouse."""
            spot = event.position()
            if self._from is not None:
                self._to = self._clamped(spot.x())
                self.update()
            self._report(spot)

        def _report(self, spot: Any) -> None:
            """Say what is under the mouse to the tooltip and to whoever is listening."""
            sentence = bin_sentence(self._data, self._box(), spot.x(), spot.y())
            self.setToolTip(sentence)
            for callback in self.on_hover:
                callback(sentence)

        def mouseReleaseEvent(self, event: Any) -> None:
            """Finish a drag: a range if it went anywhere, a click if it did not."""
            start = self._from
            if event.button() != core.Qt.MouseButton.LeftButton or start is None:
                super().mouseReleaseEvent(event)
                return
            end = self._clamped(event.position().x())
            self._from = self._to = None
            self.update()
            self._released(start, end)

        def _released(self, start: float, end: float) -> None:
            """What a finished drag means: a range, or - under a few pixels - a click on a bin."""
            xs, _ys = scales_for(self._data, self._box())
            if abs(end - start) < CLICK_PIXELS:
                for clicked in self.on_click:
                    clicked(xs.to_data(end))
                return
            low, high = sorted((xs.to_data(start), xs.to_data(end)))
            for selected in self.on_select:
                selected(low, high)

        def mouseDoubleClickEvent(self, event: Any) -> None:
            """A double click means *show it all again*: the window decides what that redraws."""
            if event.button() != core.Qt.MouseButton.LeftButton:
                super().mouseDoubleClickEvent(event)
                return
            for callback in self.on_reset:
                callback()

        def keyPressEvent(self, event: Any) -> None:
            """Escape drops a drag in flight and tells the window the selection is done with."""
            if event.key() != core.Qt.Key.Key_Escape:
                super().keyPressEvent(event)
                return
            self._from = self._to = None
            self.update()
            for callback in self.on_escape:
                callback()

    _CLASS.append(_Plot)
    return _Plot
