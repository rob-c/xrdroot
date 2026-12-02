"""The parts every way of drawing shares: the paper, its frame, ticks, titles, and the regions.

A ROOT pad is mostly furniture - a white page, a black frame, ticks inside it, a title above, the
statistics box in a corner with its shadow - and every way of drawing stands on that same
furniture. Painting it once here, as small functions with one element each, is what keeps ten
pictures consistent and what keeps any one of them short enough to change: the painter of a heat
map paints cells and nothing else.

The geometry is here too - the frame's box, the two scales, the regions a plot holds - because
the widget's mouse has to agree with the painter to the pixel: a drag that selects a range and
the line drawn at that range must come from one map between data and paper, or the picture
argues with the gesture.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, NamedTuple

import numpy as np

from ..bench import axes
from ..bench.plotdata import Band, Bars, Cells, PlotData, Profile
from ..bench.theme import PAPER, kbird
from ..bench.view3d import DEFAULT, View
from ..window import qt_modules

__all__ = ["ONE_D", "PALETTE_STOPS", "TURNED", "Box", "Look", "RegionLabel", "Tools",
           "bin_sentence", "blend", "cell_ends", "face_font", "frame_box", "frame_for",
           "merge_regions", "morphable", "mount", "paint_bands", "paint_box_selection",
           "paint_chart", "paint_frame", "paint_grid", "paint_hint", "paint_message",
           "paint_note", "paint_palette", "paint_paper", "paint_region_edges",
           "paint_region_fills", "paint_region_labels", "paint_stats", "paint_titles",
           "paint_x_axis", "paint_y_axis", "pen_of", "region_bands", "region_labels",
           "regions_of", "scales_for", "short", "stats_rows", "stroke", "text_at",
           "tick_marks", "tick_values", "tint", "tint_of_kbird", "tools", "x_range",
           "y_range"]  # fmt: skip

#: The room the frame leaves around itself: the y tick labels and the y axis title on the left,
#: the title above, the x tick labels and the x axis title below, and a small margin right. The
#: two side margins are the window's own, so that a drag over the same data marks the same range
#: as it did before the pad was rebuilt: a study is quoted from these pixels.
MARGIN_LEFT, MARGIN_RIGHT, MARGIN_TOP, MARGIN_BOTTOM = 62.0, 18.0, 56.0, 52.0

#: The strip a heat map's palette axis takes right of the frame, the gap before it, and the room
#: its value labels need after it: 22 px wide, as ROOT draws it.
PALETTE_WIDTH, PALETTE_GAP, PALETTE_LABELS = 22.0, 12.0, 56.0

#: How many colours a gradient is laid between: the nine stops kBird itself is published at.
PALETTE_STOPS = 9

#: How far inside the pad a turned picture's box may reach: a lego uses nearly the whole page.
TURNED_MARGIN = 12.0

#: A frame never shrinks past this, however small the widget is: a drag still means something
#: in a window too short to draw a whole plot in.
MINIMUM_FRAME = 24.0

#: A thumbnail's margin, and the room a region's label takes above the frame.
THUMB_MARGIN = 3.0

#: Tick lengths, and how many minor ticks stand between two majors: ROOT's four, its fifths.
MAJOR_TICK, MINOR_TICK, MINOR_PER_MAJOR = 9.0, 4.0, 5

#: The label sizes on the pad, in pixels, and the face it is written in - ROOT's font 42, with
#: the three families every system has one of, so the text is Helvetica wherever it is drawn.
TICK_PIXELS, NAME_PIXELS, TITLE_PIXELS, HINT_PIXELS = 12, 13, 15, 11
FACE = ("Helvetica Neue", "Helvetica", "Arial")

#: The half-width of a label's box, its height, and where a name sits from its axis.
LABEL_HALF, LABEL_HEIGHT = 90.0, 16.0
TITLE_GAP, AXIS_NAME_GAP, YNAME_GAP = 20.0, 24.0, 52.0

#: The statistics box: its width narrow and wide, the height of a row, the room its title takes,
#: how far in from the corner it sits, and how far its shadow is offset.
STATS_WIDTH, STATS_WIDE, STATS_ROW, STATS_HEADING = 156.0, 216.0, 16.0, 22.0
STATS_INSET, STATS_SHADOW, SHADOW_ALPHA = 8.0, 3.0, 0.59

#: ROOT's pale yellow, which a note about the bin under the mouse is written on.
NOTE_FILL = "#FFFFE1"
NOTE_HEIGHT, NOTE_INSET = 20.0, 14.0

#: A region's label: its height, the room its cross takes, and the size of its text.
REGION_LABEL_HEIGHT, REGION_CLOSE = 18.0, 16.0
REGION_PIXELS = 11

#: How a range is written on the pad, and the character that removes a region. Written as
#: escapes so that the text and the expression that reads an edited label back agree, and so that
#: a spelling checker does not have to guess at a punctuation mark.
RANGE_DASH, CROSS = "\u2013", "\u00d7"

#: How see-through a shaded range is: enough to mark it, little enough that the bars under it
#: still read as bars. A chosen region is a little stronger, which is all "chosen" means here.
BAND_ALPHA, CHOSEN_ALPHA = 0.12, 0.20

#: The colour each kind of shaded band is drawn in, by the note's own assignment: a selection in
#: the accent, a study's window in the colour of a cut that parses, a side band in the region's.
BAND_TOKENS = {"selection": "accent", "window": "good", "sideband": "region", "region": "region"}

#: The two ways of drawing that are one expression, and the four that are turned in a box.
ONE_D = frozenset({"HIST", "E1"})
TURNED = frozenset({"LEGO2", "SURF1", "P", "PCOL"})

#: Where a value counts as inside a range: a tick at the very end of an axis is on it.
SLACK = 1e-6


class Tools(NamedTuple):
    """The two modules a painter reaches: QtCore for geometry and enums, QtGui for the paint."""

    core: Any
    gui: Any


#: The two Qt modules, asked for once: a painter reaches for them thousands of times a frame,
#: and a repeated ``from PySide6 import ...`` is a sys.modules lookup apiece.
_TOOLS: list[Tools] = []


def tools() -> Tools:
    """Qt's two modules, asked for where they are used and kept for the next element drawn."""
    if not _TOOLS:
        core, gui, _widgets = qt_modules()
        _TOOLS.append(Tools(core=core, gui=gui))
    return _TOOLS[0]


def tint(token: str, alpha: float | None = None) -> Any:
    """One of the paper's colours as Qt knows it, made see-through when an alpha is given."""
    made = tools().gui.QColor(PAPER[token])
    if alpha is not None:
        made.setAlphaF(alpha)
    return made


def stroke(token: str, width: float = 1.0, dashed: bool = False,
           alpha: float | None = None) -> Any:  # fmt: skip
    """A pen of one of the paper's colours: cosmetic, so a width is that many pixels at any zoom."""
    return pen_of(tint(token, alpha), width, dashed)


def pen_of(colour: Any, width: float = 1.0, dashed: bool = False) -> Any:
    """A cosmetic pen of any colour: a colour a value gives - kBird's - has no name here."""
    qt = tools()
    pen = qt.gui.QPen(colour)
    pen.setWidthF(width)
    pen.setCosmetic(True)
    if dashed:
        pen.setStyle(qt.core.Qt.PenStyle.DashLine)
    return pen


def face_font(pixels: int, bold: bool = False) -> Any:
    """The pad's face at a size, as a font that a painter and its metrics both take."""
    font = tools().gui.QFont()
    font.setFamilies(list(FACE))
    font.setPixelSize(pixels)
    font.setBold(bold)
    return font


def mount(painter: Any, pixels: int, bold: bool = False) -> None:
    """Set the pad's face on ``painter``: the tick labels are many, so the text stays small."""
    painter.setFont(face_font(pixels, bold))


def text_at(painter: Any, rect: Any, across: Any, text: str) -> None:
    """Draw ``text`` in ``rect``, aligned ``across`` and centred down the box."""
    qt = tools()
    painter.drawText(rect, int(across | qt.core.Qt.AlignmentFlag.AlignVCenter), text)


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

    def rect(self) -> Any:
        """The frame as a ``QRectF``, which is what a painter clips and fills."""
        return tools().core.QRectF(self.left, self.top, self.width(), self.height())


@dataclass(frozen=True)
class Look:
    """What the pad knows besides the data: its size, its switches, and what the mouse is doing.

    One frozen value, because every painter needs some of it and none of them may change any of
    it: a picture is a function of the data and of this, which is what lets
    :meth:`PlotWidget.render_image` and :func:`thumbnail` draw exactly what the widget shows.
    """

    width: float
    height: float
    grid: bool = False
    stats: bool = True
    view: View = DEFAULT
    #: How far the contents are through their journey from the old picture to the new, 0 to 1.
    morph: float = 1.0
    #: Which region is chosen, by its index in :func:`regions_of`.
    chosen: int | None = None
    #: The region being dragged right now, in data units: the pad draws it itself.
    dragging: tuple[float, float] | None = None
    #: A rectangle dragged on a heat map, a scatter or boxes: ``(low x, low y, high x, high y)``.
    box: tuple[float, float, float, float] | None = None
    #: Where the mouse is, for the note about the bin under it.
    hover: tuple[float, float] | None = None
    #: A thumbnail: no scales, no titles, no statistics box, no labels, and a 3 px margin.
    mini: bool = False
    #: Fewer bins, for a frame drawn while the button is down: turning must keep up with the
    #: hand, and a face that cannot is drawn coarser rather than late.
    coarse: bool = False


def frame_box(plot: PlotData, width: float, height: float) -> Box:
    """Where the frame goes in a widget (or an image) of this size.

    The margins are the room the labels and the titles take, and a heat map needs its palette
    axis on the right, so the frame is what is left. It never shrinks past a minimum: a widget
    dragged small must still show a frame to drag in rather than a negative rectangle.
    """
    if plot.chart in TURNED:
        sides = (TURNED_MARGIN,) * 4
    else:
        with_palette = PALETTE_WIDTH + PALETTE_GAP + PALETTE_LABELS
        sides = (MARGIN_LEFT, MARGIN_TOP,
                 MARGIN_RIGHT + (with_palette if plot.chart == "COLZ" else 0.0),
                 MARGIN_BOTTOM)  # fmt: skip
    return _inset(width, height, *sides)


def _inset(width: float, height: float, left: float, top: float, right: float,
           bottom: float) -> Box:  # fmt: skip
    """The frame a margin leaves, held off its own minimum on all four edges."""
    return Box(left, top, max(float(width) - right, left + MINIMUM_FRAME),
               max(float(height) - bottom, top + MINIMUM_FRAME))  # fmt: skip


def frame_for(plot: PlotData, look: Look) -> Box:
    """The frame this look draws in: the whole page less 3 px when the picture is a thumbnail."""
    if look.mini:
        return Box(THUMB_MARGIN, THUMB_MARGIN, look.width - THUMB_MARGIN,
                   look.height - THUMB_MARGIN)  # fmt: skip
    return frame_box(plot, look.width, look.height)


def x_range(plot: PlotData) -> tuple[float, float]:
    """The horizontal span of what is drawn: the bars' edges, else a picture's own edges."""
    if plot.bars:
        return float(np.min(plot.bars[0].edges)), float(np.max(plot.bars[0].edges))
    if plot.cells is not None:
        return float(np.min(plot.cells.x_edges)), float(np.max(plot.cells.x_edges))
    if plot.points is not None and len(plot.points.ranges) > 0:
        return float(plot.points.ranges[0][0]), float(plot.points.ranges[0][1])
    if plot.profile is not None and len(plot.profile.x):
        return _profile_x(plot.profile)
    if plot.curves:
        return float(np.min(plot.curves[0].x)), float(np.max(plot.curves[0].x))
    return 0.0, 1.0


def _profile_x(profile: Profile) -> tuple[float, float]:
    """The span a profile is drawn over: its bin centres, half a bin wider at each end.

    A profile gives only the centre of each bin, and a picture of them drawn from the first
    centre to the last would cut both end bins in half and label the axis with its own
    centres; half a bin either side puts the axis where the binning was.
    """
    centres = np.asarray(profile.x, dtype=float)
    step = float(np.median(np.diff(centres))) if len(centres) > 1 else 1.0
    return float(centres[0]) - step / 2.0, float(centres[-1]) + step / 2.0


def y_range(plot: PlotData) -> tuple[float, float]:
    """The vertical span of what is drawn: a heat map's rows, a sample's, else the bars' heights."""
    if plot.cells is not None:
        return float(np.min(plot.cells.y_edges)), float(np.max(plot.cells.y_edges))
    if plot.profile is not None and len(plot.profile.mean):
        return _profile_range(plot.profile)
    if plot.points is not None and len(plot.points.ranges) > 1:
        return float(plot.points.ranges[1][0]), float(plot.points.ranges[1][1])
    return axes.y_range(plot)


def _profile_range(profile: Profile) -> tuple[float, float]:
    """The span a profile is drawn in: what its means and their errors cover, with a margin."""
    low = float(np.min(np.asarray(profile.mean) - np.asarray(profile.error)))
    high = float(np.max(np.asarray(profile.mean) + np.asarray(profile.error)))
    margin = (high - low) * 0.1 or 1.0
    return low - margin, high + margin


def scales_for(plot: PlotData, box: Box) -> tuple[axes.Scale, axes.Scale]:
    """The two data-to-pixel maps of ``plot`` across ``box``: x left to right, y bottom up."""
    low, high = x_range(plot)
    drawn = y_range(plot)
    return (axes.Scale(low, high, box.left, box.right),
            axes.Scale(drawn[0], drawn[1], box.bottom, box.top, log=plot.log_y))  # fmt: skip


def cell_ends(cells: Cells) -> tuple[float, float]:
    """The least and greatest content a binned picture holds: the two ends of its colour scale."""
    values = np.nan_to_num(cells.values, nan=0.0, posinf=0.0, neginf=0.0)
    return float(np.min(values)), float(np.max(values))


# -- numbers as the pad writes them ---------------------------------------------------------


def short(value: float) -> str:
    """A number as short as it can be said: 412, 4.95, 20.3, and 54,755 counted in thousands."""
    number = float(value)
    return f"{number:,.0f}" if abs(number) >= 1e4 else f"{number:.4g}"


def measured(error: float) -> str:
    """An uncertainty to the decimals its own size is worth: 82, 0.038, 200."""
    if not math.isfinite(error) or error <= 0.0:
        return ""
    places = int(min(max(1 - math.floor(math.log10(error)), 0), 6))
    return f"{error:,.{places}f}"


# -- the regions a plot holds ---------------------------------------------------------------


def region_bands(plot: PlotData) -> list[tuple[float, float]]:
    """The ranges the reader has marked, in the order the plot carries them."""
    return [(float(band.low), float(band.high)) for band in plot.bands if band.style == "region"]


def merge_regions(ranges: Sequence[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """The ranges the right way round, sorted, and joined where they touch or overlap.

    One dragged over another is one region, not two: two labels over the same band would be two
    answers to one question, and the cut they make keeps the union either way.
    """
    merged: list[tuple[float, float]] = []
    for low, high in sorted((min(a, b), max(a, b)) for a, b in ranges):
        if merged and low <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], high))
        else:
            merged.append((low, high))
    return tuple(merged)


def regions_of(plot: PlotData) -> tuple[tuple[float, float], ...]:
    """The plot's regions as the pad works with them: sorted, merged, and indexable."""
    return merge_regions(region_bands(plot))


class RegionLabel(NamedTuple):
    """One region's label above the frame: the box it fills, and which region it names."""

    region: int
    low: float
    high: float
    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        """The label's right edge."""
        return self.left + self.width

    def contains(self, x: float, y: float) -> bool:
        """Whether a point is anywhere on the label."""
        return self.left <= x <= self.right and self.top <= y <= self.top + self.height

    def closing(self, x: float, y: float) -> bool:
        """Whether a point is on the cross that removes the region."""
        return self.contains(x, y) and x >= self.right - REGION_CLOSE


def region_labels(plot: PlotData, box: Box) -> tuple[RegionLabel, ...]:
    """The label each region gets, centred over its band and standing above the frame."""
    metrics = tools().gui.QFontMetricsF(face_font(REGION_PIXELS))
    xs, _ys = scales_for(plot, box)
    labels = []
    for place, (low, high) in enumerate(regions_of(plot)):
        text = f"{short(low)} {RANGE_DASH} {short(high)}"
        width = metrics.horizontalAdvance(text) + REGION_CLOSE + 12.0
        middle = (xs.to_pixel(low) + xs.to_pixel(high)) / 2.0
        labels.append(RegionLabel(place, low, high, middle - width / 2.0,
                                  box.top - REGION_LABEL_HEIGHT - 2.0, width,
                                  REGION_LABEL_HEIGHT))  # fmt: skip
    return tuple(labels)


# -- what the plot says about the spot under the mouse --------------------------------------


def _index(edges: Any, value: float) -> int:
    """The bin of ``edges`` that ``value`` falls in, held inside the picture's own bins."""
    found = int(np.searchsorted(edges, value, side="right")) - 1
    return min(max(found, 0), len(edges) - 2)


def _primary(plot: PlotData) -> Bars:
    """The bars a hover reads: the ones being explored, else the first there are."""
    explored = [bars for bars in plot.bars if bars.style == "data"]
    return explored[0] if explored else plot.bars[0]


def bin_sentence(plot: PlotData, box: Box, x: float, y: float) -> str:
    """What the plot says about the spot under the mouse, and nothing outside the frame.

    A reader hovering a histogram wants the bin's edges and its contents with the error, in
    ROOT's own words; a heat map has two dimensions to name instead of one. The sentence is
    what the yellow note says and what a status bar echoes, so it is built once here.
    """
    if plot.empty or not box.contains(x, y):
        return ""
    if plot.cells is not None:
        return _cell_sentence(plot.cells, scales_for(plot, box), x, y)
    if not plot.bars:
        return ""  # a scatter or a cloud has no bin under the mouse to name
    return _bar_sentence(_primary(plot), scales_for(plot, box)[0], x)


def _bar_sentence(bars: Bars, xs: axes.Scale, x: float) -> str:
    """The sentence for the bin of ``bars`` that holds this pixel."""
    index = _index(bars.edges, xs.to_data(x))
    low, high = float(bars.edges[index]), float(bars.edges[index + 1])
    count, error = float(bars.values[index]), measured(float(bars.errors[index]))
    written = f"{short(count)} ± {error}" if error else short(count)
    return f"{short(low)} {RANGE_DASH} {short(high)}:  {written}"


def _cell_sentence(cells: Cells, scales: tuple[axes.Scale, axes.Scale], x: float,
                   y: float) -> str:  # fmt: skip
    """The sentence for the heat map's cell under this pixel: both edges and the content."""
    xs, ys = scales
    column = _index(cells.x_edges, xs.to_data(x))
    row = _index(cells.y_edges, ys.to_data(y))
    x_low, x_high = float(cells.x_edges[column]), float(cells.x_edges[column + 1])
    y_low, y_high = float(cells.y_edges[row]), float(cells.y_edges[row + 1])
    return (f"x {short(x_low)} {RANGE_DASH} {short(x_high)}, "
            f"y {short(y_low)} {RANGE_DASH} {short(y_high)}:  "
            f"{short(float(cells.values[column, row]))}")  # fmt: skip


# -- morphing ------------------------------------------------------------------------------


def morphable(old: PlotData, new: PlotData) -> bool:
    """Whether one picture can travel to the other: the same drawing over the same bins.

    Anything else - another kind, another binning, an empty page - is drawn at once, because a
    bar cannot be seen to move to a height that means something else.
    """
    if old.empty or new.empty or old.chart != new.chart:
        return False
    if old.cells is not None and new.cells is not None:
        return bool(np.shape(old.cells.values) == np.shape(new.cells.values))
    counts = len(old.bars) == len(new.bars)
    lengths = all(len(was.values) == len(now.values)
                  for was, now in zip(old.bars, new.bars, strict=False))  # fmt: skip
    return counts and bool(lengths)


def blend(old: PlotData, new: PlotData, portion: float) -> PlotData:
    """``old`` part of the way to ``new``: the contents travel, everything else is the new one's.

    Only heights move. Edges, labels, the statistics box and the curves belong to the new
    picture from the first frame, so what the eye follows is the one thing that changed.
    """
    if new.cells is not None and old.cells is not None:
        values = old.cells.values + (new.cells.values - old.cells.values) * portion
        return replace(new, cells=replace(new.cells, values=values))
    bars = tuple(replace(now, values=was.values + (now.values - was.values) * portion)
                 for now, was in zip(new.bars, old.bars, strict=False))  # fmt: skip
    return replace(new, bars=bars)


# -- the page and its furniture ------------------------------------------------------------


def paint_paper(painter: Any, look: Look) -> None:
    """White paper, with the one-pixel grey edge that says where the pad ends."""
    qt = tools()
    painter.fillRect(qt.core.QRectF(0.0, 0.0, look.width, look.height), tint("canvas"))
    _hairline(painter, qt.core.QRectF(0.0, 0.0, look.width - 1.0, look.height - 1.0), "line")


def _hairline(painter: Any, rect: Any, token: str) -> None:
    """A one-pixel rectangle drawn *without* antialiasing: a frame of half-covered pixels is a
    grey frame, and a pad's edges are one colour or they are a compromise."""
    qt = tools()
    painter.save()
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, False)
    painter.setPen(stroke(token))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawRect(rect)
    painter.restore()


def paint_message(painter: Any, plot: PlotData, box: Box) -> None:
    """The words an empty plot shows instead of a picture, centred in the frame."""
    qt = tools()
    mount(painter, NAME_PIXELS)
    painter.setPen(stroke("mute"))
    flags = int(qt.core.Qt.AlignmentFlag.AlignCenter) | int(qt.core.Qt.TextFlag.TextWordWrap)
    painter.drawText(box.rect(), flags, plot.message or "nothing to plot yet")


def paint_frame(painter: Any, box: Box) -> None:
    """The box the data is drawn inside: a hairline in ink, square-cornered like ROOT's."""
    _hairline(painter, box.rect(), "ink")


def paint_bands(painter: Any, plot: PlotData, box: Box) -> None:
    """The shaded ranges that are not regions: a selection, a study's window, a side band.

    They carry no label, because a band that is a study's is named by the study's own line and
    a selection is named by what the reader just did.
    """
    xs, _ys = scales_for(plot, box)
    for band in plot.bands:
        if band.style != "region":
            _shade(painter, xs, band, box, BAND_ALPHA)


def _shade(painter: Any, xs: axes.Scale, band: Band, box: Box, alpha: float) -> None:
    """Fill the frame between a band's two values, in the colour its style means."""
    qt = tools()
    low, high = sorted((xs.to_pixel(band.low), xs.to_pixel(band.high)))
    painter.fillRect(qt.core.QRectF(low, box.top, high - low, box.height()),
                     tint(BAND_TOKENS[band.style], alpha))  # fmt: skip


def paint_region_fills(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The regions' bands and the one being dragged right now, under the data."""
    qt = tools()
    xs, _ys = scales_for(plot, box)
    for index, (low, high) in enumerate(regions_of(plot)):
        painter.fillRect(qt.core.QRectF(xs.to_pixel(low), box.top,
                                        xs.to_pixel(high) - xs.to_pixel(low), box.height()),
                         tint("region", CHOSEN_ALPHA if index == look.chosen
                              else BAND_ALPHA))  # fmt: skip
    if look.dragging is not None:
        _dragged(painter, xs, look.dragging, box)


def _dragged(painter: Any, xs: axes.Scale, span: tuple[float, float], box: Box) -> None:
    """The band of a drag in flight: the pad draws it, and it is not a region yet."""
    qt = tools()
    low, high = sorted((xs.to_pixel(span[0]), xs.to_pixel(span[1])))
    painter.fillRect(qt.core.QRectF(low, box.top, high - low, box.height()),
                     tint("region", CHOSEN_ALPHA))  # fmt: skip


def paint_region_edges(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """Two vertical lines per region, heavier on the chosen one, drawn over the data."""
    qt = tools()
    xs, _ys = scales_for(plot, box)
    spans = list(regions_of(plot)) + ([look.dragging] if look.dragging is not None else [])
    for index, (low, high) in enumerate(spans):
        painter.setPen(stroke("region", 2.0 if index == look.chosen else 1.2))
        for value in (low, high):
            at = xs.to_pixel(value)
            painter.drawLine(qt.core.QPointF(at, box.top), qt.core.QPointF(at, box.bottom))


def paint_region_labels(painter: Any, plot: PlotData, box: Box) -> None:
    """A white label above the frame per region: its two ends, and the cross that removes it."""
    qt = tools()
    mount(painter, REGION_PIXELS)
    for label in region_labels(plot, box):
        _region_label(painter, label, qt)


def _region_label(painter: Any, label: RegionLabel, qt: Tools) -> None:
    """One region's label: its box, its two ends, then the cross against its right edge."""
    painter.setPen(stroke("region"))
    painter.setBrush(tint("canvas"))
    painter.drawRect(qt.core.QRectF(label.left, label.top, label.width, label.height))
    painter.setPen(stroke("ink"))
    text_at(painter, qt.core.QRectF(label.left + 6.0, label.top,
                                    label.width - REGION_CLOSE - 6.0, label.height),
            qt.core.Qt.AlignmentFlag.AlignLeft,
            f"{short(label.low)} {RANGE_DASH} {short(label.high)}")  # fmt: skip
    painter.setPen(stroke("mute"))
    text_at(painter, qt.core.QRectF(label.right - REGION_CLOSE, label.top,
                                    REGION_CLOSE - 4.0, label.height),
            qt.core.Qt.AlignmentFlag.AlignRight, CROSS)  # fmt: skip


def paint_box_selection(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The rectangle a drag selected on a heat map, a scatter or boxes, in the accent colour."""
    qt = tools()
    if look.box is None:
        return
    xs, ys = scales_for(plot, box)
    low_x, low_y, high_x, high_y = look.box
    left, right = xs.to_pixel(low_x), xs.to_pixel(high_x)
    top, bottom = ys.to_pixel(high_y), ys.to_pixel(low_y)
    painter.fillRect(qt.core.QRectF(left, top, right - left, bottom - top),
                     tint("accent", BAND_ALPHA))  # fmt: skip
    painter.setPen(stroke("accent"))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawRect(qt.core.QRectF(left, top, right - left, bottom - top))


# -- ticks and titles ----------------------------------------------------------------------


def _slack(low: float, high: float) -> float:
    """How far outside the axis a value may sit and still be on it: a float rounding's worth."""
    return SLACK * max(abs(low), abs(high), 1.0)


def tick_values(low: float, high: float, target: int = 7) -> tuple[list[float], float]:
    """The round values a linear axis is ticked at, and the step between two of them."""
    return axes.nice_ticks(low, high, target), axes.tick_step(low, high, target)


def tick_marks(low: float, high: float, step: float) -> list[tuple[float, bool]]:
    """Every tick of a linear axis, with whether it is a major one: the fifths of a step.

    Four minor ticks stand between two majors, as ROOT draws them, so a reader can see a fifth
    of the distance between two labelled values without measuring the gap by eye.
    """
    slack = abs(step) * SLACK + _slack(low, high)
    marks = []
    for index in range(math.floor(low / step + SLACK), math.ceil(high / step - SLACK) + 1):
        for part in range(MINOR_PER_MAJOR):
            value = (index + part / MINOR_PER_MAJOR) * step
            if low - slack <= value <= high + slack:
                marks.append((value, part == 0))
    return marks


def log_marks(low: float, high: float) -> list[tuple[float, bool]]:
    """Every tick of a logarithmic axis: the decades, and the eight numbers between two of them.

    A decade is labelled and 2 to 9 are not, because eight labels between two decades would be a
    crowd of digits exactly where a reader is estimating a factor.
    """
    start, end = max(float(low), 1e-300), max(float(high), 1e-300)
    marks = []
    for power in range(math.floor(math.log10(start)), math.ceil(math.log10(end)) + 1):
        for mantissa in range(1, 10):
            value = mantissa * 10.0 ** power
            if start - _slack(start, end) <= value <= end + _slack(start, end):
                marks.append((value, mantissa == 1))
    return marks


def paint_grid(painter: Any, plot: PlotData, box: Box) -> None:
    """Dotted lines at the major ticks, when the Grid switch is on: a reader's aid, not data."""
    qt = tools()
    xs, ys = scales_for(plot, box)
    painter.setPen(stroke("faint", 1.0, dashed=True))
    for value, major in tick_marks(*x_range(plot), tick_values(*x_range(plot))[1]):
        _grid_line(painter, major, value, xs, box, qt, across=True)
    for value, major in _y_marks(plot):
        _grid_line(painter, major, value, ys, box, qt, across=False)


def _grid_line(painter: Any, major: bool, value: float, scale: axes.Scale, box: Box,
               qt: Tools, across: bool) -> None:  # fmt: skip
    """One dotted line, at a major tick and nowhere else: a minor one would be a fence."""
    if not major:
        return
    at = scale.to_pixel(value)
    ends = ((qt.core.QPointF(at, box.top), qt.core.QPointF(at, box.bottom)) if across
            else (qt.core.QPointF(box.left, at), qt.core.QPointF(box.right, at)))  # fmt: skip
    painter.drawLine(*ends)


def paint_x_axis(painter: Any, plot: PlotData, box: Box) -> None:
    """A tick inside the frame's bottom for every mark, labelled under it on a major one."""
    qt = tools()
    xs, _ys = scales_for(plot, box)
    mount(painter, TICK_PIXELS)
    _lows, step = tick_values(*x_range(plot))
    for value, major in tick_marks(*x_range(plot), step):
        at = xs.to_pixel(value)
        painter.setPen(stroke("ink"))
        painter.drawLine(qt.core.QPointF(at, box.bottom),
                         qt.core.QPointF(at, box.bottom - (MAJOR_TICK if major else MINOR_TICK)))
        if major:
            _centred(painter, at, box.bottom + 4.0, axes.label(value, step))


def paint_y_axis(painter: Any, plot: PlotData, box: Box) -> None:
    """A tick inside the frame's left for every mark, labelled left of it on a major one.

    A logarithmic axis is its own set of marks - decades labelled, 2 to 9 between them - and a
    linear one has the fifths of its step, as ROOT draws both.
    """
    qt = tools()
    _xs, ys = scales_for(plot, box)
    mount(painter, TICK_PIXELS)
    for value, major in _y_marks(plot):
        at = ys.to_pixel(value)
        painter.setPen(stroke("ink"))
        painter.drawLine(qt.core.QPointF(box.left, at),
                         qt.core.QPointF(box.left + (MAJOR_TICK if major else MINOR_TICK), at))
        if major:
            _right_aligned(painter, box.left - 4.0, at, _y_label(plot, value))


def _y_marks(plot: PlotData) -> list[tuple[float, bool]]:
    """The marks of the vertical axis: a log axis's decades and 2 to 9, else the fifths.

    The values come from the span the picture is *drawn* in - a heat map's rows, a profile's
    means, else the bars' heights - because that is the span :func:`scales_for` maps them
    with: an axis ticked from the bars' heights on a heat map would label its whole scale
    inside the bottom few pixels of the frame.
    """
    low, high = y_range(plot)
    if plot.log_y:
        return log_marks(low, high)
    return tick_marks(low, high, tick_values(low, high, 6)[1])


def _y_label(plot: PlotData, value: float) -> str:
    """A vertical tick's text: a plain number on a log axis, the step's decimals elsewhere."""
    low, high = y_range(plot)
    if plot.log_y:
        return f"{value:g}"
    return axes.label(value, tick_values(low, high, 6)[1])


def _centred(painter: Any, x: float, top: float, text: str) -> None:
    """``text`` centred on the x pixel ``x``, its top at ``top``."""
    qt = tools()
    text_at(painter, qt.core.QRectF(x - LABEL_HALF, top, 2 * LABEL_HALF, LABEL_HEIGHT),
            qt.core.Qt.AlignmentFlag.AlignHCenter, text)  # fmt: skip


def _right_aligned(painter: Any, right: float, centre: float, text: str) -> None:
    """``text`` with its right edge at ``right``, level with the y pixel ``centre``."""
    qt = tools()
    text_at(painter, qt.core.QRectF(right - 2 * LABEL_HALF, centre - LABEL_HEIGHT / 2,
                                    2 * LABEL_HALF, LABEL_HEIGHT),
            qt.core.Qt.AlignmentFlag.AlignRight, text)  # fmt: skip


def paint_titles(painter: Any, plot: PlotData, box: Box) -> None:
    """The title centred above the frame, then the two axis names where ROOT puts them.

    ROOT sets the horizontal axis's title under the *right-hand end* of its axis and the
    vertical one's turned at the *top* end, and a reader who has used ROOT finds them there:
    centring both, as a modern plot does, is the one cue that says a picture is not a pad.
    """
    painter.setPen(stroke("ink"))
    if plot.title:
        mount(painter, TITLE_PIXELS)
        _centred(painter, (box.left + box.right) / 2.0, box.top - TITLE_GAP - TITLE_PIXELS,
                 plot.title)  # fmt: skip
    mount(painter, NAME_PIXELS)
    _right_at(painter, box.right, box.bottom + AXIS_NAME_GAP - 4.0, plot.x_label)
    painter.save()
    painter.translate(box.left - YNAME_GAP, box.top)
    painter.rotate(-90.0)
    _right_at(painter, 0.0, 0.0, _y_title(plot))
    painter.restore()


def _y_title(plot: PlotData) -> str:
    """The vertical axis's name: a profile plots the *mean* of its second expression."""
    return f"mean of {plot.y_label}" if plot.chart == "PROF" else plot.y_label


def _right_at(painter: Any, right: float, top: float, text: str) -> None:
    """``text`` ending at the x pixel ``right``, its top at ``top``."""
    qt = tools()
    text_at(painter, qt.core.QRectF(right - 4 * LABEL_HALF, top, 4 * LABEL_HALF, LABEL_HEIGHT),
            qt.core.Qt.AlignmentFlag.AlignRight, text)  # fmt: skip


def paint_hint(painter: Any, text: str, look: Look) -> None:
    """The line of grey along the pad's bottom edge that says what the mouse does here."""
    qt = tools()
    mount(painter, HINT_PIXELS)
    painter.setPen(stroke("faint"))
    text_at(painter, qt.core.QRectF(10.0, look.height - 6.0 - LABEL_HEIGHT,
                                    look.width - 20.0, LABEL_HEIGHT),
            qt.core.Qt.AlignmentFlag.AlignLeft, text)  # fmt: skip


# -- the statistics box, the palette axis and the note -------------------------------------


def stats_rows(plot: PlotData) -> list[tuple[str, str, bool]]:
    """What the statistics box says, and which rows are a fit's: ``(name, value, fitted)``.

    A plot whose statistics are not known yet still says how many entries it holds, which is
    the one number a reader wants before anything else is computed.
    """
    rows = [(name, value, False) for name, value in plot.stats]
    if not rows and plot.entries > 0:
        rows = [("Entries", f"{plot.entries:,}", False)]
    return rows + [(name, value, True) for name, value in plot.notes]


def paint_stats(painter: Any, plot: PlotData, box: Box) -> None:
    """The statistics box in the frame's top right corner, with the shadow ROOT gives it.

    The expression is the box's heading, ruled off from the rows; a fit's rows follow in red,
    which is what ``gStyle->SetOptFit`` does and what makes a chi-square readable without a
    second panel to look in.
    """
    qt = tools()
    rows = stats_rows(plot)
    if not rows:
        return
    width = STATS_WIDE if plot.notes else STATS_WIDTH
    height = _stats_heading(plot) + STATS_ROW * len(rows) + 4.0
    left, top = box.right - width - STATS_INSET, box.top + STATS_INSET
    painter.fillRect(qt.core.QRectF(left + STATS_SHADOW, top + STATS_SHADOW, width, height),
                     tint("ink", SHADOW_ALPHA))  # fmt: skip
    painter.setPen(stroke("ink"))
    painter.setBrush(tint("canvas"))
    painter.drawRect(qt.core.QRectF(left, top, width, height))
    _stats_heading_text(painter, plot, left, top, width)
    for index, row in enumerate(rows):
        _stats_row(painter, row, left, width, top + _stats_heading(plot) + STATS_ROW * index + 2.0)


def _stats_heading(plot: PlotData) -> float:
    """How much of the box the title and its rule take: none at all without a title."""
    return STATS_HEADING if plot.title else 0.0


def _stats_heading_text(painter: Any, plot: PlotData, left: float, top: float,
                        width: float) -> None:  # fmt: skip
    """The expression across the top of the box, with ROOT's rule beneath it."""
    qt = tools()
    if not plot.title:
        return
    mount(painter, TICK_PIXELS)
    painter.setPen(stroke("ink"))
    text_at(painter, qt.core.QRectF(left, top + 2.0, width, STATS_ROW),
            qt.core.Qt.AlignmentFlag.AlignHCenter, plot.title)  # fmt: skip
    painter.drawLine(qt.core.QPointF(left, top + STATS_HEADING - 1.0),
                     qt.core.QPointF(left + width, top + STATS_HEADING - 1.0))  # fmt: skip


def _stats_row(painter: Any, row: tuple[str, str, bool], left: float, width: float,
               y: float) -> None:  # fmt: skip
    """One row of the box: its name on the left, its value against the right-hand edge."""
    qt = tools()
    name, value, fitted = row
    painter.setPen(stroke("fit" if fitted else "ink"))
    text_at(painter, qt.core.QRectF(left + 7.0, y, width, STATS_ROW),
            qt.core.Qt.AlignmentFlag.AlignLeft, name)  # fmt: skip
    text_at(painter, qt.core.QRectF(left, y, width - 7.0, STATS_ROW),
            qt.core.Qt.AlignmentFlag.AlignRight, value)  # fmt: skip


def paint_palette(painter: Any, plot: PlotData, box: Box) -> None:
    """The strip right of a heat map that says what a colour means, framed and ticked.

    It is drawn beside the frame and outside the frame's clip: it is not data, it is the key to
    the data, and squeezing it inside would cost the picture a fifth of its width.
    """
    qt = tools()
    cells = plot.cells
    if cells is None:
        return
    low, high = cell_ends(cells)
    left = box.right + PALETTE_GAP
    gradient = qt.gui.QLinearGradient(left, box.bottom, left, box.top)
    for index in range(PALETTE_STOPS):
        portion = index / (PALETTE_STOPS - 1.0)
        gradient.setColorAt(portion, tint_of_kbird(portion))
    painter.fillRect(qt.core.QRectF(left, box.top, PALETTE_WIDTH, box.height()),
                     qt.gui.QBrush(gradient))  # fmt: skip
    painter.setPen(stroke("ink"))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawRect(qt.core.QRectF(left, box.top, PALETTE_WIDTH, box.height()))
    _palette_ticks(painter, low, high, box, left)


def tint_of_kbird(portion: float) -> Any:
    """kBird at a portion, as a Qt colour the gradient and the cells can both be built from."""
    return tools().gui.QColor(*kbird(portion))


def _palette_ticks(painter: Any, low: float, high: float, box: Box, left: float) -> None:
    """A tick against the strip for every round value of the content, its number beside it."""
    qt = tools()
    mount(painter, TICK_PIXELS)
    step = tick_values(low, high, 6)[1] or 1.0
    for value in axes.nice_ticks(low, high, 6):
        at = box.bottom - (value - low) / (high - low or 1.0) * box.height()
        painter.setPen(stroke("ink"))
        painter.drawLine(qt.core.QPointF(left, at), qt.core.QPointF(left + 5.0, at))
        _left_at(painter, left + PALETTE_WIDTH + 4.0, at, axes.label(value, step))


def _left_at(painter: Any, left: float, centre: float, text: str) -> None:
    """``text`` starting at the x pixel ``left``, level with the y pixel ``centre``."""
    qt = tools()
    text_at(painter, qt.core.QRectF(left, centre - LABEL_HEIGHT / 2, 2 * LABEL_HALF,
                                    LABEL_HEIGHT),
            qt.core.Qt.AlignmentFlag.AlignLeft, text)  # fmt: skip


def paint_note(painter: Any, text: str, at: tuple[float, float], box: Box) -> None:
    """The yellow note that follows the mouse over a histogram, saying the bin it is over."""
    qt = tools()
    metrics = qt.gui.QFontMetricsF(face_font(REGION_PIXELS))
    width = metrics.horizontalAdvance(text) + NOTE_INSET
    left = min(at[0] + 12.0, box.right - width - 4.0)
    top = max(at[1] - 28.0, box.top + 30.0)
    painter.setPen(stroke("ink"))
    painter.setBrush(qt.gui.QColor(NOTE_FILL))
    painter.drawRect(qt.core.QRectF(left, top, width, NOTE_HEIGHT))
    mount(painter, REGION_PIXELS)
    painter.setPen(stroke("ink"))
    text_at(painter, qt.core.QRectF(left, top, width, NOTE_HEIGHT),
            qt.core.Qt.AlignmentFlag.AlignHCenter, text)  # fmt: skip


def paint_chart(painter: Any, plot: PlotData, box: Box, look: Look,
                family: Callable[[Any, PlotData, Box, Look], None]) -> None:  # fmt: skip
    """Everything that is data, clipped to the frame, drawn by whichever family owns the kind."""
    painter.save()
    painter.setClipRect(box.rect())
    family(painter, plot, box, look)
    painter.restore()
