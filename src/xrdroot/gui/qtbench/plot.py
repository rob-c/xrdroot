"""``PlotWidget``: the workbench's plot - a ROOT pad on paper, painted with ``QPainter``.

The workbench decides what is on the plot - the bars of a histogram, the curve a fit kept, the
regions a reader dragged - and hands it over as the plain data of
:mod:`xrdroot.gui.bench.plotdata`. This widget decides only how that is painted and turns the
mouse into workbench data: a drag marks a region, a second drag another, an edge resizes one, a
click on the data asks to fit, a rectangle asks for both axes, a drag on a lego turns it. It
*reports* and never owns: ``on_regions`` says what the reader did and the caller answers with new
data, so the macro, the undo stack and the session see one set of regions and not two.

On a picture of two expressions the same mouse marks *shapes*: a drag is a rectangle, Alt-drag
the ellipse inside it, Shift-clicks a polygon, and a drag along either scale a band of that axis.
Those are reported the same way, through ``on_shapes`` and ``on_bands``, and never kept.

Qt is imported where a widget is made rather than at import, so a headless process can import the
workbench and never touch a toolkit; the painting itself is :mod:`plotparts` and the three
families beside it, one function per element, so that no single function in the package is the
one nobody dares change.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any, Literal, NamedTuple

import numpy as np

from ..bench.plotdata import Band, PlotData, Shape, ShapeKind
from ..bench.view3d import DEFAULT, View
from ..window import qt_modules
from . import plot1d, plot2d, plot3d, plotparts, plotshapes
from .plotparts import (
    ONE_D,
    SEPARATORS,
    TURNED,
    Box,
    Look,
    Pads,
    bin_sentence,
    blend,
    frame_box,
    frame_for,
    label_rows,
    merge_regions,
    morphable,
    named_regions,
    named_stripes,
    pads_for,
    paint_bands,
    paint_box_selection,
    paint_chart,
    paint_frame,
    paint_grid,
    paint_hint,
    paint_margins,
    paint_message,
    paint_note,
    paint_palette,
    paint_paper,
    paint_pulls,
    paint_region_edges,
    paint_region_fills,
    paint_region_labels,
    paint_stats,
    paint_stripe_labels,
    paint_titles,
    paint_x_axis,
    paint_y_axis,  # fmt: skip
    region_labels,
    regions_of,
    scales_for,
    stripe_labels,
    tools,
    x_range,
    y_regions,
)

__all__ = ["CLICK_PIXELS", "PlotWidget", "bin_sentence", "frame_box", "merge_regions",
           "parse_region", "parse_region_named", "regions_of", "scales_for", "thumbnail",
           "x_range"]  # fmt: skip

#: The size the plot asks for in a layout, and the smallest it will accept one.
PREFERRED, MINIMUM = (640, 420), (320, 200)

#: A drag shorter than this many pixels is a click - a hand shakes by a pixel or two, and a
#: region that narrow is not what anybody meant. An edge is grabbed from this far away, and a
#: click this far above a bin's top still counts as on the bar, as ROOT's own picking does.
CLICK_PIXELS, EDGE_PIXELS, DATA_PIXELS = 3.0, 5.0, 6.0

#: How long the contents take to travel to their new heights, on an ease-out cubic: long enough
#: to be seen, short enough that a reader typing a cut is not waiting for the picture.
MORPH_MS = 240

#: What the pad's grey line says the mouse does, by the kind of picture under it.
#: What the pad's grey line says the mouse does, by the kind of picture under it. The flat
#: picture's line is the longest of the three, and is written to be read whole at the width a pane
#: has: a gesture the line does not finish is one the reader has to find by trying it.
HINTS = {
    "one": "drag to mark a region (as many as you like)  ·  click the data to fit it",
    "two": ("drag for a rectangle  ·  Alt-drag for an ellipse  ·  Shift-click a polygon, "
            "double-click to close it  ·  drag a scale for a band of that axis"),
    "turned": "drag to turn  ·  θ {theta:.0f}°  φ {phi:.0f}°  ·  double-click to reset",
}

#: Which axis a drag along a scale marks a band of, by the strip of paper the drag starts in.
SCALES = {0: "x", 1: "y"}

#: What a hit on a shape is called, by the part of it the mouse is on - and back again, so
#: that a press on a corner begins the drag of that corner without asking the shapes twice.
SHAPE_KINDS = {"inside": "shape-inside", "edge": "shape-edge", "corner": "shape-corner"}
SHAPE_PARTS = {called: part for part, called in SHAPE_KINDS.items()}


class Hit(NamedTuple):
    """What the mouse is on: a region's cross, label, edge or body, a shape's, a margin, nothing.

    ``region`` is which region - or, for a shape, which shape - it is, and ``end`` is which end
    of a region or which corner or side of a shape: together all a drag needs to begin. They
    are also read as ``place`` and ``part``, which say what they are whichever thing is hit.
    """

    kind: str
    region: int
    end: int

    @property
    def place(self) -> int:
        """Which region or shape this is, by its index in the plot's own."""
        return self.region

    @property
    def part(self) -> int:
        """Which end of a region, or which corner or side of a shape, the mouse took hold of."""
        return self.end


def parse_region(text: str) -> tuple[float, float] | None:
    """The two ends a label's text names, or ``None`` where it does not name two numbers."""
    parts = [part for part in SEPARATORS.split(text.strip()) if part]
    if len(parts) != 2:
        return None
    try:
        first, second = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    return (min(first, second), max(first, second))


def parse_region_named(text: str) -> tuple[str, float, float] | None:
    """The name and the two ends a region's label names, or ``None`` where it names no ends.

    A label is ``band 1  5203 \u2013 5318``: the name is whatever stands before the last two
    numbers, so that a reader can rename a region and move its ends in the one place it is.
    """
    parts = [part for part in SEPARATORS.split(text.strip()) if part]
    if len(parts) < 2:
        return None
    try:
        low, high = float(parts[-2]), float(parts[-1])
    except ValueError:
        return None
    return (" ".join(parts[:-2]), min(low, high), max(low, high))


def chosen_after(merged: tuple[tuple[float, float], ...],
                 span: tuple[float, float]) -> int | None:  # fmt: skip
    """Which region a drag left chosen: the merged one that swallowed the span it marked."""
    for index, (low, high) in enumerate(merged):
        if low <= span[0] and span[1] <= high:
            return index
    return None


def family(kind: str) -> Callable[[Any, PlotData, Box, Look], None]:
    """Which painter draws this way of drawing: one expression, a turned box, or a flat map."""
    if kind in ONE_D:
        return plot1d.paint
    if kind in TURNED:
        return plot3d.paint
    return plot2d.paint


# -- the picture ---------------------------------------------------------------------------


def paint_plot(painter: Any, plot: PlotData, look: Look) -> None:
    """The whole picture: the page, what is drawn on it, then the pad's furniture over that."""
    pads = pads_for(plot, look)
    paint_paper(painter, look)
    if plot.empty:
        _paint_empty(painter, plot, pads.frame, look)
        return
    _paint_under(painter, plot, pads.frame, look)
    paint_chart(painter, plot, pads.frame, look, family(plot.chart))
    paint_box_selection(painter, plot, pads.frame, look)
    _paint_shapes(painter, plot, pads.frame, look)
    if not look.mini:
        _paint_over(painter, plot, pads, look, label_rows(plot, look))


def _paint_shapes(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The shapes marked on two expressions, over the data and inside the frame's own edges."""
    painter.save()
    painter.setClipRect(box.rect())
    if plot.chart not in ONE_D:
        paint_region_fills(painter, plot, box, look)
    plotshapes.paint(painter, plot, box, look)
    painter.restore()


def _paint_empty(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """An empty plot: its frame, and the words saying why - neither of which a thumbnail has."""
    if look.mini:
        return
    paint_frame(painter, box)
    paint_message(painter, plot, box)


def _paint_under(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """What goes beneath the data: the shaded ranges, the grid, and a region's own band.

    A band is painted under the data on one expression, where the bars leave paper between
    them to be seen through. A picture of two expressions is opaque - a heat map is a wall of
    colour - so there the bands are painted over it, with the shapes, or they are invisible.
    """
    paint_bands(painter, plot, box)
    if look.grid:
        paint_grid(painter, plot, box)
    if plot.chart in ONE_D:
        paint_region_fills(painter, plot, box, look)


def _paint_over(painter: Any, plot: PlotData, pads: Pads, look: Look,
                rows: int = 1) -> None:  # fmt: skip
    """The furniture drawn over the data: this kind's scales and titles, then the box and note.

    ``rows`` is how many rows of region labels the pad gave way for, which is what keeps a
    crowded pad's labels inside it.
    """
    box = pads.frame
    if plot.chart not in TURNED:
        paint_margins(painter, plot, pads)
        paint_frame(painter, box)
        paint_x_axis(painter, plot, pads)
        paint_y_axis(painter, plot, box)
        if plot.chart == "COLZ":
            paint_palette(painter, plot, box)
        paint_region_edges(painter, plot, box, look)
        paint_region_labels(painter, plot, box, look.width, rows)
        paint_stripe_labels(painter, plot, box)
    paint_titles(painter, plot, pads)
    paint_pulls(painter, plot, pads)
    if look.stats:
        paint_stats(painter, plot, box, region_labels(plot, box, look.width, rows))
    if look.hover is not None:
        paint_note(painter, bin_sentence(plot, box, *look.hover), look.hover, box)
    paint_hint(painter, hint_for(plot, look), look)


def hint_for(plot: PlotData, look: Look) -> str:
    """What the mouse does on this picture, in the pad's small grey line along its bottom."""
    if plot.chart in TURNED:
        return HINTS["turned"].format(theta=look.view.theta, phi=look.view.phi)
    return HINTS["one"] if plot.chart in ONE_D else HINTS["two"]


def thumbnail(plot: PlotData, width: int, height: int) -> Any:
    """A small picture of ``plot`` alone: no scales, titles, box, labels or hints.

    A gallery shows a way of drawing before it is chosen, and a picture carrying its own
    furniture at 108 by 66 px is a grey smudge with a title in it. The same painter is asked for
    the data alone, with a 3 px margin and a grey edge to say where the thumbnail ends.
    """
    return _image_of(plot, Look(width=float(width), height=float(height), mini=True))


def _image_of(plot: PlotData, look: Look) -> Any:
    """``plot`` painted into a plain ``ARGB32`` image: the picture a file or a test is handed.

    The paper is opaque, so turning the premultiplied pixels :func:`_painted` makes back into
    plain ones changes none of them.
    """
    return _painted(plot, look).convertToFormat(tools().gui.QImage.Format.Format_ARGB32)


def _painted(plot: PlotData, look: Look, ratio: float = 1.0) -> Any:
    """``plot`` painted into an image of premultiplied pixels, ``ratio`` device pixels to one.

    This is the one place a plot is painted, for the screen and for a file alike. A widget that
    painted itself directly was pixel for pixel the image on macOS and was not on Linux: Qt
    blends text and antialiased edges by a route that depends on the surface it is handed, and
    a widget's surface is the platform's choice. An image of one format is the same surface
    everywhere, so the widget paints this image and then copies it - and what is on the screen
    is what :meth:`PlotWidget.render_image` saves, by construction and not by coincidence.
    """
    qt = tools()
    image = qt.gui.QImage(math.ceil(look.width * ratio), math.ceil(look.height * ratio),
                          qt.gui.QImage.Format.Format_ARGB32_Premultiplied)  # fmt: skip
    image.setDevicePixelRatio(ratio)
    image.fill(0)  # an image's pixels are whatever the memory held until they are painted
    painter = qt.gui.QPainter(image)
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, True)
    paint_plot(painter, plot, look)
    painter.end()
    return image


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
        """The pad: see :func:`PlotWidget`.

        The widget holds the data, the gestures in flight and the callbacks, and does nothing
        else with them; every pixel is drawn by :func:`paint_plot`, which paints into a widget's
        painter and an image's alike, so "copy picture" writes exactly what is on the screen.
        """

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._data = PlotData()
            #: The whole new set of regions across the plot, sorted and merged, after any drag.
            self.on_regions: list[Callable[[tuple[tuple[float, float], ...]], None]] = []
            #: Every region the plot carries, with the axis it lies on and the name it was given:
            #: the whole tuple, reported beside :attr:`on_regions`, which stays the x-only view.
            self.on_bands: list[Callable[[tuple[Band, ...]], None]] = []
            #: The regions as a gesture in flight would leave them, reported as the mouse moves:
            #: what the region line reads while a band is dragged, and never a gesture of its own.
            self.on_bands_dragged: list[Callable[[tuple[Band, ...]], None]] = []
            #: The whole new set of shapes marked on a picture of two expressions, after a drag.
            self.on_shapes: list[Callable[[tuple[Shape, ...]], None]] = []
            #: The shapes as a gesture in flight would leave them, reported as the mouse moves:
            #: what the region line reads while a shape is dragged, and never a gesture of its own.
            self.on_shapes_dragged: list[Callable[[tuple[Shape, ...]], None]] = []
            #: A click on one of the margin strips: "x" for the strip above the frame, else "y".
            self.on_margin: list[Callable[[str], None]] = []
            #: A click on the data: the value under it and where to open a menu.
            self.on_data_click: list[Callable[[float, Any], None]] = []
            #: A rectangle dragged on a heat map, a scatter or boxes, in data coordinates.
            self.on_box: list[Callable[[float, float, float, float], None]] = []
            #: The view a turn left behind.
            self.on_turn: list[Callable[[float, float], None]] = []
            #: The range a drag selected, as the window before the regions understood it.
            self.on_select: list[Callable[[float, float], None]] = []
            #: The x value a click without a drag landed on.
            self.on_click: list[Callable[[float], None]] = []
            #: Escape, which a window binds to *clear the selection*.
            self.on_escape: list[Callable[[], None]] = []
            #: A double click, which means *show it all again*.
            self.on_reset: list[Callable[[], None]] = []
            #: What the plot says about the bin under the mouse, called as it moves.
            self.on_hover: list[Callable[[str], None]] = []
            self._from: tuple[float, float] | None = None
            self._to: tuple[float, float] | None = None
            self._gesture = ""
            self._on_region: int | None = None
            #: Which stripe a press landed inside: the region up the page a click chooses.
            self._on_stripe: int | None = None
            #: What a press on a shape took hold of, and which shape: set for the one gesture
            #: that carries a shape, so that the drag of a corner knows its corner.
            self._shape_take: tuple[int, Any] | None = None
            self._shape_drag: tuple[int, Shape] | None = None
            self._polygon: tuple[tuple[float, float], ...] = ()
            self._edge_region = 0
            self._edge_end = 0
            #: Which stripe up the page is having one of its two edges dragged.
            self._edge_stripe = 0
            self._chosen: int | None = None
            self._chosen_stripe: int | None = None
            self._chosen_shape: int | None = None
            self._dragging: tuple[float, float] | None = None
            self._dragging_axis = "x"
            self._rectangle: tuple[float, float, float, float] | None = None
            self._hover: tuple[float, float] | None = None
            self._view = DEFAULT
            self._turned_from = DEFAULT
            self._old: PlotData | None = None
            self._morph = 1.0
            self._animated = True
            self._grid = False
            self._stats = True
            self._editor: Any = None
            #: The margins a gesture in flight would leave, painted in place of the picture's own
            #: until the next one arrives: a shape's shadow in the strips follows the hand, and
            #: nothing else about the picture changes, which is why this is the margins alone and
            #: not a picture of its own.
            self._margins_in_flight: Any = None
            #: What the label editor's text becomes, set whenever an editor is opened: a
            #: region's ends or a shape's two ranges, whichever label the reader is editing.
            self._keeping: Callable[[str], None] = lambda _text: None
            self._animation = core.QVariantAnimation(self)
            self._animation.setDuration(MORPH_MS)
            self._animation.setStartValue(0.0)
            self._animation.setEndValue(1.0)
            self._animation.setEasingCurve(core.QEasingCurve(core.QEasingCurve.Type.OutCubic))
            self._animation.valueChanged.connect(self._advance)
            self.setMouseTracking(True)
            self.setFocusPolicy(core.Qt.FocusPolicy.StrongFocus)
            self.setMinimumSize(*MINIMUM)
            self.setSizePolicy(widgets.QSizePolicy.Policy.Expanding,
                               widgets.QSizePolicy.Policy.Expanding)  # fmt: skip

        # -- what is shown ---------------------------------------------------------------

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
            """Show another plot, painted at once, morphing into place where it can."""
            self._show(plot)

        #: What the plot shows, as an attribute: setting it repaints.
        data = property(_read_data, _write_data)

        def set_data(self, plot: PlotData) -> None:
            """Show ``plot`` - the workbench's one way of changing the picture."""
            self._show(plot)

        def _show(self, plot: PlotData) -> None:
            """Take a new picture, keeping what was chosen if it still exists, and morph."""
            self._animation.stop()
            self._old = self._data if self._animated and morphable(self._data, plot) else None
            self._data = plot
            self._rectangle = None
            self._dragging = None
            self._shape_drag = None
            self._polygon = ()
            self._chosen = _still_chosen(self._chosen, regions_of(plot))
            self._chosen_stripe = _still_chosen(self._chosen_stripe, y_regions(plot))
            self._chosen_shape = _still_chosen(self._chosen_shape, plot.shapes)
            self._margins_in_flight = None  # a new picture brings its own projections
            if self._old is None:
                self._morph = 1.0
            else:
                self._morph = 0.0
                self._animation.start()
            self.update()

        def set_margins_in_flight(self, margins: Any) -> None:
            """Paint these margins until the next picture arrives: what a drag would leave.

            A shape or a band is not marked until the button is let go, so the strips beside the
            picture cannot be the workbench's own committed projection while the hand is still
            down - the filled part would stand still while the shape it stands for travelled
            across the frame. The pane hands over the projection of the set the drag *would*
            leave, and the next picture - the one the release draws - puts the margins back.
            """
            self._margins_in_flight = margins
            self.update()

        def painted(self) -> PlotData:
            """What the next frame paints: the picture, a morph part way, the hand's own margins.

            A picture is asked for what it *shows* and not for what it was given, because the two
            differ while a gesture is down - and a reader comparing the strips beside a shape
            with the shape is asking the first question.
            """
            return self._shown()

        def set_animated(self, animated: bool) -> None:
            """Whether a picture whose binning is unchanged morphs into the new one."""
            self._animated = bool(animated)

        def set_options(self, grid: bool = False, stats: bool = True) -> None:
            """The Grid and Stats switches above the pad."""
            self._grid, self._stats = bool(grid), bool(stats)
            self.update()

        def _advance(self, value: Any) -> None:
            """One frame of a morph: the contents have travelled this far, so repaint."""
            self._morph = float(value)
            if self._morph >= 1.0:
                self._old = None
            self.update()

        def _shown(self) -> PlotData:
            """What is painted: a morph in flight is the old picture part way to the new one, and
            a gesture in flight has the margins the hand would leave."""
            if self._old is None or self._morph >= 1.0:
                shown = self._data
            else:
                shown = blend(self._old, self._data, self._morph)
            if self._margins_in_flight is None:
                return shown
            return replace(shown, margins=self._margins_in_flight)

        def _look(self, width: float, height: float, mini: bool = False) -> Look:
            """Everything the painters need besides the data."""
            return Look(width=float(width), height=float(height), grid=self._grid,
                        stats=self._stats, view=self._view, morph=self._morph,
                        chosen=self._chosen, chosen_stripe=self._chosen_stripe,
                        chosen_shape=self._chosen_shape, dragging=self._dragging,
                        dragging_axis=self._dragging_axis, shape_drag=self._shape_drag,
                        polygon=self._polygon, box=self._rectangle, hover=self._hover,
                        mini=mini, coarse=self._turning())  # fmt: skip

        def _turning(self) -> bool:
            """Whether a turned picture is being turned right now: it is drawn with fewer bins.

            A frame measured at more than the 30 frames a second a turn has to hold is drawn
            coarser rather than late, and nothing else about the picture changes.
            """
            return self._data.chart in TURNED and self._from is not None

        def _frame(self) -> Box:
            """Where the frame is at the widget's present size."""
            return frame_for(self._data, self._look(self.width(), self.height()))

        def _label_rows(self) -> int:
            """How many rows of region labels the pad is giving way for at this size.

            The mouse has to read the labels where the painter wrote them, and a crowded pad's
            labels are on as many rows as the frame gave way for: both come from here.
            """
            return label_rows(self._data, self._look(self.width(), self.height()))

        def _pads(self) -> Pads:
            """The frame and every strip outside it: what a press has to tell apart."""
            return pads_for(self._data, self._look(self.width(), self.height()))

        # -- the pads of a window --------------------------------------------------------

        @property
        def view(self) -> View:
            """Where the eye is on a turned picture."""
            return self._view

        def set_view(self, theta: float, phi: float) -> None:
            """Look at a turned picture from this elevation and azimuth."""
            self._view = View(theta=float(theta), phi=float(phi))
            self.update()

        @property
        def chosen_region(self) -> int | None:
            """Which of the plot's regions is chosen, or ``None``."""
            return self._chosen

        @chosen_region.setter
        def chosen_region(self, index: int | None) -> None:
            """Choose a region by its index among the plot's regions."""
            self._chosen = index
            self.update()

        @property
        def chosen_stripe(self) -> int | None:
            """Which of the regions marked *up* the plot is chosen, or ``None``."""
            return self._chosen_stripe

        @chosen_stripe.setter
        def chosen_stripe(self, index: int | None) -> None:
            """Choose a stripe by its index among the plot's regions up the page."""
            self._chosen_stripe = index
            self.update()

        @property
        def chosen_shape(self) -> int | None:
            """Which of the shapes marked on two expressions is chosen, or ``None``."""
            return self._chosen_shape

        @chosen_shape.setter
        def chosen_shape(self, index: int | None) -> None:
            """Choose a shape by its index among the plot's own shapes."""
            self._chosen_shape = index
            self.update()

        # -- painting --------------------------------------------------------------------

        def paintEvent(self, _event: Any) -> None:
            """Draw the plot: the widget's own pixels, the way :meth:`render_image` draws them."""
            look = self._look(self.width(), self.height())
            painter = gui.QPainter(self)
            painter.drawImage(0, 0, _painted(self._shown(), look, self.devicePixelRatioF()))
            painter.end()

        def render_image(self, width: int, height: int) -> Any:
            """The plot painted into a ``QImage`` of this size: always the finished picture."""
            return _image_of(self._data, self._look(width, height))

        def save(self, path: Any) -> str:
            """The plot written as a PNG, at the size it is on screen, and where it went."""
            self.render_image(self.width() or PREFERRED[0],
                              self.height() or PREFERRED[1]).save(str(path), "PNG")  # fmt: skip
            return str(path)

        # -- the mouse -------------------------------------------------------------------

        def mousePressEvent(self, event: Any) -> None:
            """Begin whatever the press is over: an edge, a label, a region, a shape, a turn."""
            spot = (event.position().x(), event.position().y())
            if event.button() != core.Qt.MouseButton.LeftButton:
                super().mousePressEvent(event)
                return
            self.setFocus()
            if self._shifted(event) and self._shapeable() and self._frame().contains(*spot):
                self._polygon = (*self._polygon, spot)
                self.update()
                return
            hit = self._hit(spot)
            if self._pressed_a_thing(hit):
                return
            pads = self._pads()
            if not pads.frame.contains(*spot):
                self._scale_pressed(pads, spot, event)
                return
            self._begin(spot, hit, self._alted(event))

        def _pressed_a_thing(self, hit: Hit) -> bool:
            """Answer a press that landed on something the pad draws, or say it did not."""
            if hit.kind == "close":
                self._announce(self._regions_without(hit.place))
                return True
            if hit.kind == "stripe-close":
                self._announce(self._stripes_without(hit.place))
                return True
            if hit.kind == "shape-close":
                shapes = list(self._data.shapes)
                self._announce_shapes(shapes[:hit.place] + shapes[hit.place + 1:], None)
                return True
            if hit.kind == "margin":
                for told in self.on_margin:
                    told(SCALES[hit.place])
                return True
            if hit.kind in ("label", "shape-label", "stripe-label"):
                self._choose(hit)
                return True
            return False

        def _choose(self, hit: Hit) -> None:
            """Choose the region or the shape a press landed on, and leave the rest unchosen.

            A region has two faces - a band across the picture and a stripe up it - and each of
            them is chosen on its own axis, because a reader who presses a stripe's label means
            that stripe and not the band of the other scale drawn across it.
            """
            self._chosen = hit.place if hit.kind == "label" else None
            self._chosen_stripe = hit.place if hit.kind == "stripe-label" else None
            self._chosen_shape = hit.place if hit.kind == "shape-label" else None
            self.update()

        def _scale_pressed(self, pads: Pads, spot: tuple[float, float], event: Any) -> None:
            """A press beside the frame is on a scale - which marks a band - or on the window."""
            which = _scale_at(pads, spot)
            if which is None:
                super().mousePressEvent(event)
                return
            self._from = self._to = spot
            self._gesture = f"band-{which}"
            self._dragging_axis = which
            self._on_region = None
            self._shape_take = None
            self.update()

        def _begin(self, spot: tuple[float, float], hit: Hit, alt: bool) -> None:
            """Start the gesture this kind of picture and this spot begin."""
            self._from = self._to = spot
            self._gesture = self._gesture_for(hit, alt)
            self._on_region = hit.place if hit.kind == "inside" else None
            self._on_stripe = hit.place if hit.kind == "stripe-inside" else None
            self._shape_take = None
            if self._gesture == "shape":
                took = plotshapes.ShapeHit(hit.place, SHAPE_PARTS[hit.kind], hit.part)
                self._shape_take = (hit.place, took)
            self._edge_region, self._edge_end = hit.place, hit.part
            self._edge_stripe = hit.place
            self._turned_from = self._view
            self.update()

        def _gesture_for(self, hit: Hit, alt: bool) -> str:
            """Which gesture a press inside the frame begins, from the chart and the hit."""
            if self._data.chart in TURNED:
                return "turn"
            if hit.kind.startswith("shape-"):
                return "shape"
            if hit.kind.startswith("stripe-"):
                return "stripe-edge" if hit.kind == "stripe-edge" else "stripe"
            if self._data.chart not in ONE_D:
                return "ellipse" if alt else "rectangle"
            return "edge" if hit.kind == "edge" else "region"

        def _hit(self, spot: tuple[float, float]) -> Hit:
            """What the mouse is on: a cross, a label, a shape, a region, a margin, or nothing."""
            pads = self._pads()
            box = pads.frame
            found = _on_labels(self._data, box, spot, self.width(), self._label_rows())
            if found is not None:
                return found
            margin = _margin_at(pads, spot)
            if margin is not None:
                return Hit("margin", margin, 0)
            if not box.contains(*spot):
                return Hit("", 0, 0)
            shape = plotshapes.hit(self._data.shapes, *scales_for(self._data, box), spot)
            if shape is not None:
                return Hit(SHAPE_KINDS[shape.part], shape.shape, shape.corner)
            return _on_regions(self._data, box, spot)

        @staticmethod
        def _shifted(event: Any) -> bool:
            """Whether Shift is held, which is what makes a click a corner of a polygon."""
            return bool(event.modifiers() & core.Qt.KeyboardModifier.ShiftModifier)

        @staticmethod
        def _alted(event: Any) -> bool:
            """Whether Alt is held, which is what turns a dragged rectangle into its ellipse."""
            return bool(event.modifiers() & core.Qt.KeyboardModifier.AltModifier)

        def _shapeable(self) -> bool:
            """Whether this picture takes shapes: two expressions laid flat, and nothing turned."""
            chart = self._data.chart
            return not self._data.empty and chart not in ONE_D and chart not in TURNED

        def mouseMoveEvent(self, event: Any) -> None:
            """Carry on the gesture in flight, and read out what is under the mouse."""
            spot = (event.position().x(), event.position().y())
            if self._from is not None:
                self._moving(spot)
            self._read(spot)

        def _moving(self, spot: tuple[float, float]) -> None:
            """Carry on whichever gesture is in flight, and paint what it has made so far."""
            start = self._from or spot
            if self._gesture == "turn":
                self._turned_by(start, spot)
                return
            self._to = spot
            self._carried(start, spot)
            self._would_be()
            self.update()

        def _turned_by(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """Turn the view by how far the hand has gone since the turn began."""
            self._view = self._turned_from.turned(spot[0] - start[0], spot[1] - start[1])
            self.update()

        def _carried(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """Carry the shape, stretch the region, or mark out the rectangle the drag means.

            Which of the three it is was decided when the press was read, and this is where
            that decision shows: a shape follows the hand by the part it took hold of, a region
            stretches to the hand, and the frame draws the box a drag across it marks.
            """
            if self._shape_take is not None:
                self._shape_moved(start, spot)
            elif self._stretching():
                self._stretched(start, spot)
            elif self._far(start, spot):
                self._rectangle = self._rect(start, spot)

        def _stretching(self) -> bool:
            """Whether the drag has hold of a region - of an edge, or of the band it is on."""
            return (self._gesture in ("edge", "stripe-edge", "region")
                    or self._gesture.startswith("band-"))  # fmt: skip

        def _stretched(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """The two ends the dragged region now runs between, as far as the hand has gone.

            A region across stretches to the hand's place across the frame and one up the page
            to its place up it, so the axis the band is of is set as well as its ends; a band
            marked by hand is marked again from where the drag began. What is left when it is
            none of those is the region a drag across the frame marks, which asks nothing of
            an edge.
            """
            if self._gesture == "edge":
                self._dragging_axis = "x"
                self._dragging = self._edge_span(spot[0])
            elif self._gesture == "stripe-edge":
                self._dragging_axis = "y"
                self._dragging = self._stripe_edge_span(spot[1])
            elif self._gesture.startswith("band-"):
                which = self._dragging_axis
                self._dragging = (self._scale_span(start, spot, which)
                                  if self._apart(start, spot) else None)  # fmt: skip
            else:
                far = self._far(start, spot)
                self._dragging = self._span(start[0], spot[0]) if far else None

        def _shape_moved(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """Carry the part of a shape the mouse took hold of, so that it follows the hand."""
            index, took = self._shape_take or (0, plotshapes.ShapeHit(0, "inside", 0))
            xs, ys = scales_for(self._data, self._frame())
            self._shape_drag = (index, plotshapes.moved(self._data.shapes[index], xs, ys,
                                                        start, spot, took))  # fmt: skip

        def _read(self, spot: tuple[float, float]) -> None:
            """Say what is under the mouse to the tooltip and to whoever is listening.

            The cursor says what the mouse would do here before it is done: a region's edge is
            a resize, its cross removes it, and the frame is somewhere a drag means something.
            """
            qt = plotparts.tools()
            hit = self._hit(spot)
            self._hover = spot if hit.kind != "" else None
            cursors = {"edge": qt.core.Qt.CursorShape.SizeHorCursor,
                       "stripe-edge": qt.core.Qt.CursorShape.SizeVerCursor,
                       "close": qt.core.Qt.CursorShape.PointingHandCursor,
                       "label": qt.core.Qt.CursorShape.PointingHandCursor,
                       "stripe-close": qt.core.Qt.CursorShape.PointingHandCursor,
                       "stripe-label": qt.core.Qt.CursorShape.PointingHandCursor,
                       "shape-close": qt.core.Qt.CursorShape.PointingHandCursor,
                       "shape-label": qt.core.Qt.CursorShape.PointingHandCursor,
                       "shape-corner": qt.core.Qt.CursorShape.SizeFDiagCursor,
                       "shape-edge": qt.core.Qt.CursorShape.SizeAllCursor,
                       "shape-inside": qt.core.Qt.CursorShape.SizeAllCursor,
                       "margin": qt.core.Qt.CursorShape.PointingHandCursor}  # fmt: skip
            resting = (qt.core.Qt.CursorShape.CrossCursor if hit.kind
                       else qt.core.Qt.CursorShape.ArrowCursor)  # fmt: skip
            self.setCursor(cursors.get(hit.kind, resting))
            self._noted(bin_sentence(self._data, self._frame(), *spot))
            self.update()

        def _noted(self, sentence: str) -> None:
            """The note about a bin under the mouse, or the empty sentence that takes it away."""
            self.setToolTip(sentence)
            for heard in self.on_hover:
                heard(sentence)

        def _forgot(self) -> None:
            """Take the note about a bin away: the mouse has left, or a menu has taken the pad.

            A note left behind says a bin is under a mouse that is somewhere else at best, and
            over a menu at worst - so it goes whether the mouse left the pad or the pad's own
            gesture opened something over it.
            """
            self._hover = None
            self._noted("")
            self.update()

        def leaveEvent(self, event: Any) -> None:
            """The mouse has left: the note about a bin goes with it, and so does the tooltip."""
            self._forgot()
            super().leaveEvent(event)

        def mouseReleaseEvent(self, event: Any) -> None:
            """Finish a gesture: a region, a shape, a band, a rectangle, a click or a turn."""
            if event.button() != core.Qt.MouseButton.LeftButton or self._from is None:
                super().mouseReleaseEvent(event)
                return
            spot = (event.position().x(), event.position().y())
            gesture, start = self._gesture, self._from
            self._from = self._to = None
            self._dragging = None
            self._gesture = ""
            self._finished(gesture, start, spot, event.globalPosition().toPoint())
            self._shape_drag = None
            self._shape_take = None
            self.update()

        def _finished(self, gesture: str, start: tuple[float, float], spot: tuple[float, float],
                      where: Any) -> None:  # fmt: skip
            """What a finished gesture means, in the order the window expects to hear it."""
            if gesture == "turn":
                self._turned()
            elif gesture == "shape":
                self._shape_ended(spot, where)
            elif gesture == "edge":
                self._resized(spot[0])
            elif gesture == "stripe-edge":
                self._resized_stripe(spot[1])
            elif gesture.startswith("band-"):
                self._band_ended(gesture, start, spot, where)
            elif not self._far(start, spot):
                self._clicked(spot, where)
            elif gesture == "region":
                self._regioned(start, spot)
            elif gesture == "ellipse":
                self._ellipsed(start, spot)
            else:
                self._rectangled(start, spot)

        def _band_ended(self, gesture: str, start: tuple[float, float], spot: tuple[float, float],
                        where: Any) -> None:  # fmt: skip
            """A drag along a scale marks a band of that axis; a click there is still a click."""
            if not self._apart(start, spot):
                self._clicked(spot, where)
                return
            axis: Literal["x", "y"] = "x" if gesture == "band-x" else "y"
            low, high = self._scale_span(start, spot, axis)
            self._announce([*self._region_bands(), Band(low, high, "region", "", axis)],
                           (low, high))  # fmt: skip

        def _turned(self) -> None:
            """The turn is done: the window records where the eye ended up."""
            for told in self.on_turn:
                told(self._view.theta, self._view.phi)

        def _resized(self, x: float) -> None:
            """A region's edge moved to where the button let go, and the whole set is reported."""
            span = self._edge_span(x)
            self._announce(self._edge_bands(*span), span)

        def _resized_stripe(self, y: float) -> None:
            """A stripe's edge moved to where the button let go: the whole set of regions is
            reported, because a moved edge may have grown the stripe into the one beside it."""
            span = self._stripe_edge_span(y)
            self._announce(self._stripe_edge_bands(*span), span)

        def _across_bands(self) -> list[Band]:
            """Every region across the plot, as bands carrying the names they were given."""
            return [Band(low, high, "region", name)
                    for low, high, name in named_regions(self._data)]  # fmt: skip

        def _edge_bands(self, low: float, high: float) -> list[Band]:
            """Every region the plot carries, with the one across whose edge is held at these ends.

            The same set is read twice in one drag: as it stands while the mouse moves - which
            the region line shows - and as the gesture it becomes when the button is let go.
            """
            across = self._across_bands()
            across[self._edge_region] = Band(min(low, high), max(low, high), "region",
                                            across[self._edge_region].label)  # fmt: skip
            return [*across, *self._stripe_bands()]

        def _stripe_edge_bands(self, low: float, high: float) -> list[Band]:
            """Every region the plot carries, with the stripe whose edge is held at these ends."""
            stripes = self._stripe_bands()
            stripes[self._edge_stripe] = Band(min(low, high), max(low, high), "region",
                                             stripes[self._edge_stripe].label, "y")  # fmt: skip
            return [*self._across_bands(), *stripes]

        def _would_be(self) -> None:
            """Tell whoever listens what the regions would be if the button were let go now.

            A gesture is reported once, when it ends, because a drag is one step of the macro
            and one entry on the undo stack. But the reader watching an edge or a corner move is
            watching the numbers it stands for, so the whole set a drag in flight would leave is
            reported on every movement of the mouse as well - and it is only *reported*: nothing
            is marked, recorded or replayed until the button is released. A shape and a band are
            reported through their own lists, because a shape's report is a whole set of shapes
            and a band's a whole set of bands.
            """
            if self._shape_drag is not None:
                index, dragged = self._shape_drag
                shapes = list(self._data.shapes)
                shapes[index] = dragged
                for heard_shape in self.on_shapes_dragged:
                    heard_shape(tuple(shapes))
                return
            bands = self._maybe_bands()
            if bands is None:
                return
            for heard_band in self.on_bands_dragged:
                heard_band(tuple(bands))

        def _maybe_bands(self) -> list[Band] | None:
            """The set of bands the drag in flight would leave, or none where it leaves none.

            Only a drag that shapes a range sets what is being dragged, so the four gestures
            below are all of them: a new region across the picture, an edge of one that is
            being held, a band dragged along a scale, and the same on a stripe up the page.
            """
            if self._dragging is None:
                return None
            low, high = self._dragging
            if self._gesture == "region":
                return [*self._region_bands(), Band(low, high, "region")]
            if self._gesture.startswith("band-"):
                axis: Literal["x", "y"] = "x" if self._gesture == "band-x" else "y"
                return [*self._region_bands(), Band(low, high, "region", "", axis)]
            if self._gesture == "stripe-edge":
                return self._stripe_edge_bands(low, high)
            return self._edge_bands(low, high)

        def _regioned(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """A drag across the frame marks a region, and the window hears both forms of it."""
            low, high = self._span(start[0], spot[0])
            for selected in self.on_select:
                selected(low, high)
            self._announce([*self._region_bands(), Band(low, high, "region")], (low, high))

        def _rectangled(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """A rectangle is kept until the next picture, reported on both axes and as a shape."""
            self._rectangle = self._rect(start, spot)
            low, high = self._span(start[0], spot[0])
            for selected in self.on_select:
                selected(low, high)
            for told in self.on_box:
                told(*self._rectangle)
            self._added_shape("rectangle", start, spot)

        def _ellipsed(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """Alt turns the same drag into the ellipse inside it: the shape a Gaussian cut is."""
            low, high = self._span(start[0], spot[0])
            for selected in self.on_select:
                selected(low, high)
            self._added_shape("ellipse", start, spot)

        def _added_shape(self, kind: ShapeKind, start: tuple[float, float],
                         spot: tuple[float, float]) -> None:  # fmt: skip
            """A new shape from the box the drag covered, reported as the whole new set."""
            low_x, low_y, high_x, high_y = self._rect(start, spot)
            shape = Shape(kind, np.array([low_x, high_x]), np.array([low_y, high_y]))
            self._announce_shapes([*self._data.shapes, shape], len(self._data.shapes))

        def _shape_ended(self, spot: tuple[float, float], where: Any) -> None:
            """A shape dragged to a new place is reported as the whole new set of shapes."""
            if self._shape_drag is None:
                self._clicked(spot, where)
                return
            index, dragged = self._shape_drag
            shapes = list(self._data.shapes)
            shapes[index] = dragged
            self._announce_shapes(shapes, index)

        def _clicked(self, spot: tuple[float, float], where: Any) -> None:
            """A press and release in one place: choose a region or shape, read, or click."""
            if (self._on_region, self._on_stripe, self._shape_take) != (None, None, None):
                self._chosen = self._on_region
                self._chosen_stripe = self._on_stripe
                self._chosen_shape = self._shape_take[0] if self._shape_take else None
                self.update()
                return
            value = self._value(spot[0])
            if self._on_data(spot, value, where):
                return
            for clicked in self.on_click:
                clicked(value)

        def _on_data(self, spot: tuple[float, float], value: float, where: Any) -> bool:
            """Whether the click landed on or just under the bars, and tell whoever asked."""
            inside = self._frame().contains(*spot)
            if not self._data.bars or not inside or not self._near_bars(spot):
                return False
            self._forgot()  # the menu takes the pad's place, and the note with it
            for told in self.on_data_click:
                told(value, where)
            return True

        def _near_bars(self, spot: tuple[float, float]) -> bool:
            """Whether a pixel is on the histogram's line or within a few pixels above it."""
            _xs, ys = scales_for(self._data, self._frame())
            bars = _primary(self._data)
            index = min(max(int(np.searchsorted(bars.edges, self._value(spot[0]),
                                                side="right")) - 1, 0),
                        len(bars.values) - 1)  # fmt: skip
            return spot[1] >= ys.to_pixel(float(bars.values[index])) - DATA_PIXELS

        def mouseDoubleClickEvent(self, event: Any) -> None:
            """A double click on a label edits it in place, on a polygon closes it, else resets."""
            if event.button() != core.Qt.MouseButton.LeftButton:
                super().mouseDoubleClickEvent(event)
                return
            spot = (event.position().x(), event.position().y())
            if self._shifted(event) and self._polygon:
                self._closed_polygon()
            elif not self._edited(spot):
                self._back_to_the_start()

        def _edited(self, spot: tuple[float, float]) -> bool:
            """Open the editor of whatever label is under the point, and say whether one was.

            A region's label, a shape's and a stripe's each edit their own kind of thing, so each
            is asked in turn and the first that answers opens an editor. A polygon's label is
            passed over: a polygon's numbers are the corners it was clicked at, not the two ranges
            a label carries between them.
            """
            label = self._label_at(spot)
            if label is not None:
                return self._opened_on(label, self._kept_region(label.region))
            shape = self._shape_label_at(spot)
            if shape is not None and self._data.shapes[shape.shape].kind != "polygon":
                return self._opened_on(shape, self._kept_shape(shape.shape))
            stripe = self._stripe_label_at(spot)
            if stripe is not None:
                return self._opened_on(stripe, self._kept_stripe(stripe.region))
            return False

        def _opened_on(self, label: Any, keep: Callable[[str], None]) -> bool:
            """Open a label's editor over the label itself, saying so that no other is asked."""
            self._edit(label.text, (label.left, label.top, label.width, label.height), keep)
            return True

        def _back_to_the_start(self) -> None:
            """Back to the view the picture opened with, and tell whoever is listening."""
            self._view = DEFAULT
            for reset in self.on_reset:
                reset()
            self.update()

        def _label_at(self, spot: tuple[float, float]) -> Any:
            """The region label a point is on, or ``None``."""
            for label in region_labels(self._data, self._frame(), self.width(),
                                       self._label_rows()):  # fmt: skip
                if label.contains(*spot):
                    return label
            return None

        def _stripe_label_at(self, spot: tuple[float, float]) -> Any:
            """The label of a stripe a point is on, or ``None``.

            A stripe's label stands inside the frame rather than above it, so it is asked for
            separately from the labels of the bands across: what a double click opens is the
            editor of the stripe it names, and its two ends are the ends of the column up the
            page.
            """
            for label in stripe_labels(self._data, self._frame()):
                if label.contains(*spot):
                    return label
            return None

        def _shape_label_at(self, spot: tuple[float, float]) -> Any:
            """The label of a shape a point is on, or ``None``."""
            for label in plotshapes.shape_labels(self._data, self._frame()):
                if label.contains(*spot):
                    return label
            return None

        def _closed_polygon(self) -> None:
            """A double click closes the polygon the Shift-clicks marked, and reports it whole."""
            points, self._polygon = self._polygon, ()
            if len(points) < 3:
                self.update()
                return
            xs, ys = scales_for(self._data, self._frame())
            shape = Shape("polygon", np.array([xs.to_data(x) for x, _y in points]),
                          np.array([ys.to_data(y) for _x, y in points]))  # fmt: skip
            self._announce_shapes([*self._data.shapes, shape], len(self._data.shapes))

        # -- the keys --------------------------------------------------------------------

        def keyPressEvent(self, event: Any) -> None:
            """Backspace removes what a click chose; Escape clears them all and ends a drag."""
            if event.key() in (core.Qt.Key.Key_Backspace, core.Qt.Key.Key_Delete):
                self._removed_chosen()
                return
            if event.key() != core.Qt.Key.Key_Escape:
                super().keyPressEvent(event)
                return
            self._escaped()

        def _removed_chosen(self) -> None:
            """Remove what a click chose - a shape, a stripe or a region - and leave the rest."""
            if self._chosen_shape is not None:
                shapes = list(self._data.shapes)
                if self._chosen_shape >= len(shapes):
                    return
                del shapes[self._chosen_shape]
                self._announce_shapes(shapes, None)
            elif self._chosen_stripe is not None:
                self._dropped("y", self._chosen_stripe)
            elif self._chosen is not None:
                self._dropped("x", self._chosen)

        def _dropped(self, axis: str, index: int) -> None:
            """Every region the plot carries, less one of the index-th of one of its axes."""
            across = [band for band in self._region_bands() if band.axis == "x"]
            along = [band for band in self._region_bands() if band.axis == "y"]
            target = across if axis == "x" else along
            if index >= len(target):
                return
            del target[index]
            self._announce([*across, *along])

        def _escaped(self) -> None:
            """Drop a drag in flight, clear every region and shape, and tell the window.

            The window hears first and the pad second: *clear them all* is one gesture of the
            workbench and one entry on the undo stack, so it is taken before the reports - a
            report per region would be a step per region, and Escape would have to be pressed
            as many times as there are regions to get back where the reader was.
            """
            self._from = self._to = None
            self._dragging = None
            self._gesture = ""
            self._polygon = ()
            self._chosen = None
            self._chosen_stripe = None
            self._chosen_shape = None
            for escaped in self.on_escape:
                escaped()
            if regions_of(self._data) or y_regions(self._data):
                self._announce([])
            if self._data.shapes:
                self._announce_shapes([], None)
            self.update()

        # -- the label's editor ----------------------------------------------------------

        def _edit(self, text: str, where: tuple[float, ...],
                  keep: Callable[[str], None]) -> None:  # fmt: skip
            """Open a one-line editor over a label: its own text in place, Return to keep it."""
            self._keeping = keep
            self._editor = widgets.QLineEdit(self)
            self._editor.setText(text)
            self._editor.setGeometry(int(where[0]), int(where[1]), int(max(where[2], 90.0)),
                                     int(where[3]))  # fmt: skip
            self._editor.selectAll()
            self._editor.returnPressed.connect(self._applied)
            self._editor.installEventFilter(self)
            self._editor.show()
            self._editor.setFocus()

        def eventFilter(self, watched: Any, event: Any) -> bool:
            """Escape in the label editor abandons the edit, as it does everywhere else."""
            escaped = (watched is self._editor and event.type() == core.QEvent.Type.KeyPress
                       and event.key() == core.Qt.Key.Key_Escape)  # fmt: skip
            if escaped:
                self._closed()
                return True
            return bool(super().eventFilter(watched, event))

        def _applied(self) -> None:
            """The text typed into a label: what its own kind of label makes of it, if it parses."""
            self._keeping(self._editor.text())
            self._closed()

        def _kept_region(self, index: int) -> Callable[[str], None]:
            """What a region's label makes of the text typed into it: its ends and its name."""
            return lambda text: self._applied_region(index, text)

        def _kept_shape(self, index: int) -> Callable[[str], None]:
            """What a shape's label makes of the text typed into it: its two ranges."""
            return lambda text: self._applied_shape(index, text)

        def _kept_stripe(self, index: int) -> Callable[[str], None]:
            """What a stripe's label makes of the text typed into it: its name and its two ends."""
            return lambda text: self._applied_stripe(index, text)

        def _applied_region(self, index: int, text: str) -> None:
            """A region's ends, and its name, as a reader typed them into its label."""
            named = parse_region_named(text)
            if named is None:
                return
            name, low, high = named
            across = [band for band in self._region_bands() if band.axis == "x"]
            across[index] = Band(low, high, "region", name or across[index].label)
            self._announce([*across, *self._stripe_bands()], (low, high))

        def _applied_shape(self, index: int, text: str) -> None:
            """A shape's two ranges, and its name, as a reader typed them into its label."""
            named = plotshapes.parse_shape_named(text)
            if named is None:
                return
            name, (low_x, high_x), (low_y, high_y) = named
            shapes = list(self._data.shapes)
            shapes[index] = Shape(shapes[index].kind, np.array([low_x, high_x]),
                                  np.array([low_y, high_y]),
                                  name or shapes[index].label)  # fmt: skip
            self._announce_shapes(shapes, index)

        def _applied_stripe(self, index: int, text: str) -> None:
            """A stripe's name and its two ends, as a reader typed them into its label.

            A stripe's numbers are ends of the expression up the page, so the band that comes out
            of the edit is a band of the y axis: the same text on a band across would move a range
            of the other scale, which is not what the label a reader is looking at stands for.
            """
            named = parse_region_named(text)
            if named is None:
                return
            name, low, high = named
            stripes = self._stripe_bands()
            stripes[index] = Band(low, high, "region", name or stripes[index].label, "y")
            self._announce([*self._across_bands(), *stripes], (low, high))

        def _closed(self) -> None:
            """Take the editor away, whether its text was kept or abandoned.

            Hidden before it is asked to go: ``deleteLater`` is answered at the next turn of the
            event loop, and a line edit still visible until then is a second copy of the label
            painted over the picture - not in a window whose loop turns at once, but in a picture
            grabbed by a test or by *Copy picture* between the two.
            """
            editor, self._editor = self._editor, None
            editor.hide()
            editor.deleteLater()
            self.setFocus()

        # -- the regions, reported -------------------------------------------------------

        def _region_bands(self) -> list[Band]:
            """Every region the plot carries, across it and up it, as bands the pad can report."""
            return [band for band in self._data.bands if band.style == "region"]

        def _stripe_bands(self) -> list[Band]:
            """The regions marked up the plot, which are drawn as stripes across it.

            Each carries the name the workbench gave it, because that name is what its label says,
            what a double click renames and what the cross on that label removes: a stripe drawn
            without its name could be seen and not touched.
            """
            return [Band(low, high, "region", name, "y")
                    for low, high, name in named_stripes(self._data)]  # fmt: skip

        def _regions_without(self, index: int) -> list[Band]:
            """Every region the plot carries, less the index-th one across it - names and all."""
            named = list(named_regions(self._data))
            del named[index]
            across = [Band(low, high, "region", name) for low, high, name in named]
            return [*across, *self._stripe_bands()]

        def _stripes_without(self, index: int) -> list[Band]:
            """Every region the plot carries, less the index-th one up it - names and all."""
            stripes = list(named_stripes(self._data))
            del stripes[index]
            return [*self._across_bands(),
                    *(Band(low, high, "region", name, "y") for low, high, name in stripes)]

        def _announce(self, bands: list[Band],
                      focus: tuple[float, float] | None = None) -> None:  # fmt: skip
            """Report the whole new set of regions: the spans the window knows, and the bands.

            The caller answers with new data and never with a choice of ours: which region is
            chosen is the reader's last gesture, and it is worked out from the span they marked.
            ``on_regions`` carries the spans across the plot, as it always has; ``on_bands``
            carries every band with the axis it lies on and the name it was given.
            """
            across = merge_regions([(band.low, band.high) for band in bands if band.axis == "x"])
            along = merge_regions([(band.low, band.high) for band in bands if band.axis == "y"])
            self._chosen = _chosen_again(across, focus)
            self._chosen_stripe = _chosen_again(along, focus)
            for told in self.on_bands:
                told(tuple(bands))
            for heard in self.on_regions:
                heard(across)
            self.update()

        def _announce_shapes(self, shapes: list[Shape], chosen: int | None) -> None:
            """Report the whole new set of shapes, and which of them the gesture left chosen."""
            self._chosen_shape = chosen if chosen is not None and chosen < len(shapes) else None
            for told in self.on_shapes:
                told(tuple(shapes))
            self.update()

        def _value(self, x: float) -> float:
            """The data value at a pixel of the frame, held inside the frame's own edges."""
            box = self._frame()
            xs, _ys = scales_for(self._data, box)
            return xs.to_data(min(max(x, box.left), box.right))

        def _span(self, x_from: float, x_to: float) -> tuple[float, float]:
            """The range a drag across pixels covers, the right way round."""
            low, high = sorted((self._value(x_from), self._value(x_to)))
            return (low, high)

        def _edge_span(self, x: float) -> tuple[float, float]:
            """One region with the edge being dragged moved to where the mouse is."""
            spans = list(regions_of(self._data))
            low, high = spans[self._edge_region]
            value = self._value(x)
            return (min(value, high), max(value, high)) if self._edge_end == 0 else (
                min(value, low), max(value, low))  # fmt: skip

        def _stripe_edge_span(self, y: float) -> tuple[float, float]:
            """One stripe with the edge being dragged moved to where the mouse is.

            The same drag as an edge of a band across, measured on the other scale: ``y`` is the
            pixel the hand is on, and the value it stands for is held inside the frame before it
            becomes an end, so a stripe dragged past the top of the picture stops at it.
            """
            box = self._frame()
            _xs, ys = scales_for(self._data, box)
            low, high = list(y_regions(self._data))[self._edge_stripe]
            value = ys.to_data(min(max(y, box.top), box.bottom))
            return (min(value, high), max(value, high)) if self._edge_end == 0 else (
                min(value, low), max(value, low))  # fmt: skip

        def _rect(self, start: tuple[float, float],
                  spot: tuple[float, float]) -> tuple[float, float, float, float]:  # fmt: skip
            """The data rectangle two pixels cover, low before high on both axes."""
            xs, ys = scales_for(self._data, self._frame())
            across = sorted((xs.to_data(start[0]), xs.to_data(spot[0])))
            along = sorted((ys.to_data(start[1]), ys.to_data(spot[1])))
            return (across[0], along[0], across[1], along[1])

        def _scale_span(self, start: tuple[float, float], spot: tuple[float, float],
                        which: str) -> tuple[float, float]:  # fmt: skip
            """The range a drag along a scale covers, the right way round, in that axis' values."""
            if which == "x":
                return self._span(start[0], spot[0])
            box = self._frame()
            _xs, ys = scales_for(self._data, box)
            ends = sorted(ys.to_data(min(max(value, box.top), box.bottom))
                          for value in (start[1], spot[1]))
            return (ends[0], ends[1])

        def _far(self, start: tuple[float, float], spot: tuple[float, float]) -> bool:
            """Whether a drag has gone far enough to mean a range rather than a click."""
            return abs(spot[0] - start[0]) >= CLICK_PIXELS

        def _apart(self, start: tuple[float, float], spot: tuple[float, float]) -> bool:
            """Whether a drag has gone far enough on *either* axis to mean a range, not a click."""
            return (self._far(start, spot)
                    or abs(spot[1] - start[1]) >= CLICK_PIXELS)  # fmt: skip

    _CLASS.append(_Plot)
    return _Plot


def _still_chosen(index: int | None, options: Any) -> int | None:
    """An index into what the plot now carries, or ``None`` where it no longer exists."""
    return index if index is not None and index < len(options) else None


def _chosen_again(spans: tuple[tuple[float, float], ...],
                  focus: tuple[float, float] | None) -> int | None:  # fmt: skip
    """Which region a gesture left chosen: the one that swallowed the span it marked."""
    if focus is not None:
        return chosen_after(spans, focus)
    return len(spans) - 1 if spans else None


def _on_labels(plot: PlotData, box: Box, spot: tuple[float, float],
               width: float | None = None, rows: int | None = None) -> Hit | None:  # fmt: skip
    """Which label or cross a point is on: the bands' labels, the stripes', then the shapes'."""
    return (_label_hit(region_labels(plot, box, width, rows), spot, "close", "label")
            or _label_hit(stripe_labels(plot, box), spot, "stripe-close", "stripe-label")
            or _label_hit(plotshapes.shape_labels(plot, box), spot,
                          "shape-close", "shape-label"))  # fmt: skip


def _label_hit(labels: Sequence[Any], spot: tuple[float, float],
               closing: str, naming: str) -> Hit | None:  # fmt: skip
    """The first of one family of labels a point is on, as its cross or as its name.

    A family is one kind of label on the picture - the bands' above the frame, the stripes'
    inside it, the shapes' - and a label is two things to the mouse: the cross that removes what
    it names, and the name that chooses it and opens its editor. The cross is asked first because
    it stands at the label's end, and a click there is meant for it rather than for the name. What
    a hit carries is the label's own number, the first thing a label of any family holds: which
    region, stripe or shape it stands for.
    """
    for label in labels:
        if label.closing(*spot):
            return Hit(closing, label[0], 0)
        if label.contains(*spot):
            return Hit(naming, label[0], 0)
    return None

def _on_regions(plot: PlotData, box: Box, spot: tuple[float, float]) -> Hit:
    """Which region a point is on: its edge - and which end - or its body, across then up.

    A band across the picture and a stripe up it are one region seen from two directions, so the
    point is asked about both: on one of a region's two edges it takes hold of that edge, between
    them it is on the region's body and choosing it, and across is asked first because a band
    across covers a stripe wherever the two overlap.
    """
    xs, ys = scales_for(plot, box)
    return (_region_on("x", regions_of(plot), xs, spot)
            or _region_on("y", y_regions(plot), ys, spot)
            or Hit("frame", 0, 0))  # fmt: skip


def _region_on(axis: str, spans: Sequence[tuple[float, float]], scale: Any,
               spot: tuple[float, float]) -> Hit | None:  # fmt: skip
    """The region of one axis a point is on, or ``None`` where it is on none of them.

    The axis says which of the point's two numbers is measured - across the frame or up it - and
    the scale it is measured against says which way round a region's box runs on the paper, so
    that a stripe's high end is the one above its low end and its body is still the part between.
    """
    at = 0 if axis == "x" else 1
    for index, (low, high) in enumerate(spans):
        near = (scale.to_pixel(low), scale.to_pixel(high))
        if any(abs(spot[at] - one) <= EDGE_PIXELS for one in near):
            return Hit("edge" if axis == "x" else "stripe-edge", index,
                       int(abs(spot[at] - near[1]) <= EDGE_PIXELS))  # fmt: skip
        if min(near) < spot[at] < max(near):
            return Hit("inside" if axis == "x" else "stripe-inside", index, 0)
    return None


def _margin_at(pads: Pads, spot: tuple[float, float]) -> int | None:
    """Which margin strip a point is on: 0 for the projection above the frame, 1 beside it."""
    if pads.top is not None and pads.top.contains(*spot):
        return 0
    if pads.right is not None and pads.right.contains(*spot):
        return 1
    return None


def _scale_at(pads: Pads, spot: tuple[float, float]) -> str | None:
    """Which scale a point beside the frame is on: the numbers below it, or those to its left."""
    box = pads.frame
    if box.left <= spot[0] <= box.right and spot[1] > box.bottom:
        return "x"
    if spot[0] < box.left and box.top <= spot[1] <= box.bottom:
        return "y"
    return None


def _primary(plot: PlotData) -> Any:
    """The bars a click reads: the ones being explored, else the first there are."""
    explored = [bars for bars in plot.bars if bars.style == "data"]
    return explored[0] if explored else plot.bars[0]
