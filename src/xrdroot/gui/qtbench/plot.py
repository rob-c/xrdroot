"""``PlotWidget``: the workbench's plot - a ROOT pad on paper, painted with ``QPainter``.

The workbench decides what is on the plot - the bars of a histogram, the curve a fit kept, the
regions a reader dragged - and hands it over as the plain data of
:mod:`xrdroot.gui.bench.plotdata`. This widget decides only how that is painted and turns the
mouse into workbench data: a drag marks a region, a second drag another, an edge resizes one, a
click on the data asks to fit, a rectangle asks for both axes, a drag on a lego turns it. It
*reports* and never owns: ``on_regions`` says what the reader did and the caller answers with new
data, so the macro, the undo stack and the session see one set of regions and not two.

Qt is imported where a widget is made rather than at import, so a headless process can import the
workbench and never touch a toolkit; the painting itself is :mod:`plotparts` and the three
families beside it, one function per element, so that no single function in the package is the
one nobody dares change.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, NamedTuple

import numpy as np

from ..bench.plotdata import PlotData
from ..bench.view3d import DEFAULT, View
from ..window import qt_modules
from . import plot1d, plot2d, plot3d, plotparts
from .plotparts import (
    ONE_D,
    TURNED,
    Box,
    Look,
    bin_sentence,
    blend,
    frame_box,
    frame_for,
    merge_regions,
    morphable,
    paint_bands,
    paint_box_selection,
    paint_chart,
    paint_frame,
    paint_grid,
    paint_hint,
    paint_message,
    paint_note,
    paint_palette,
    paint_paper,
    paint_region_edges,
    paint_region_fills,
    paint_region_labels,
    paint_stats,
    paint_titles,
    paint_x_axis,
    paint_y_axis,  # fmt: skip
    region_labels,
    regions_of,
    scales_for,
    tools,
    x_range,
)

__all__ = ["CLICK_PIXELS", "PlotWidget", "bin_sentence", "frame_box", "merge_regions",
           "parse_region", "regions_of", "scales_for", "thumbnail", "x_range"]  # fmt: skip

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
HINTS = {
    "one": "drag to mark a region (as many as you like)  ·  click the data to fit it",
    "two": "drag to select a rectangle  ·  double-click to show it all again",
    "turned": "drag to turn  ·  θ {theta:.0f}°  φ {phi:.0f}°  ·  double-click to reset",
}

#: What separates the two numbers of a region's label: the dash it is written with, a space,
#: or the comma a reader who thinks in thousands types instead.
SEPARATORS = re.compile(r"[\u2013\u2014,\s]+")


class Hit(NamedTuple):
    """What the mouse is on: nothing, a region's cross, its label, an edge, or its body."""

    kind: str
    region: int
    end: int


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
    paint_paper(painter, look)
    box = frame_for(plot, look)
    if plot.empty:
        _paint_empty(painter, plot, box, look)
        return
    _paint_under(painter, plot, box, look)
    paint_chart(painter, plot, box, look, family(plot.chart))
    paint_box_selection(painter, plot, box, look)
    if not look.mini:
        _paint_over(painter, plot, box, look)


def _paint_empty(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """An empty plot: its frame, and the words saying why - neither of which a thumbnail has."""
    if look.mini:
        return
    paint_frame(painter, box)
    paint_message(painter, plot, box)


def _paint_under(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """What goes beneath the data: the shaded ranges, the grid, the regions' own bands."""
    paint_bands(painter, plot, box)
    if look.grid:
        paint_grid(painter, plot, box)
    paint_region_fills(painter, plot, box, look)


def _paint_over(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The furniture drawn over the data: this kind's scales and titles, then the box and note."""
    if plot.chart not in TURNED:
        paint_frame(painter, box)
        paint_x_axis(painter, plot, box)
        paint_y_axis(painter, plot, box)
        if plot.chart == "COLZ":
            paint_palette(painter, plot, box)
        paint_region_edges(painter, plot, box, look)
        paint_region_labels(painter, plot, box)
    paint_titles(painter, plot, box)
    if look.stats:
        paint_stats(painter, plot, box)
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
    qt = tools()
    image = qt.gui.QImage(int(width), int(height), qt.gui.QImage.Format.Format_ARGB32)
    painter = qt.gui.QPainter(image)
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, True)
    paint_plot(painter, plot, Look(width=float(width), height=float(height), mini=True))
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
            #: The whole new set of regions, sorted and merged, after any drag or key.
            self.on_regions: list[Callable[[tuple[tuple[float, float], ...]], None]] = []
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
            self._edge_region = 0
            self._edge_end = 0
            self._chosen: int | None = None
            self._dragging: tuple[float, float] | None = None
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
            self._editing: int | None = None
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
            """Take a new picture, keeping the chosen region if it still exists, and morph."""
            self._animation.stop()
            self._old = self._data if self._animated and morphable(self._data, plot) else None
            self._data = plot
            self._rectangle = None
            self._dragging = None
            self._chosen = _still_chosen(self._chosen, plot)
            if self._old is None:
                self._morph = 1.0
            else:
                self._morph = 0.0
                self._animation.start()
            self.update()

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
            """What is painted: a morph in flight is the old picture part way to the new one."""
            if self._old is None or self._morph >= 1.0:
                return self._data
            return blend(self._old, self._data, self._morph)

        def _look(self, width: float, height: float, mini: bool = False) -> Look:
            """Everything the painters need besides the data."""
            return Look(width=float(width), height=float(height), grid=self._grid,
                        stats=self._stats, view=self._view, morph=self._morph,
                        chosen=self._chosen, dragging=self._dragging, box=self._rectangle,
                        hover=self._hover, mini=mini, coarse=self._turning())

        def _turning(self) -> bool:
            """Whether a turned picture is being turned right now: it is drawn with fewer bins.

            A frame measured at more than the 30 frames a second a turn has to hold is drawn
            coarser rather than late, and nothing else about the picture changes.
            """
            return self._data.chart in TURNED and self._from is not None

        def _frame(self) -> Box:
            """Where the frame is at the widget's present size."""
            return frame_for(self._data, self._look(self.width(), self.height()))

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

        # -- painting --------------------------------------------------------------------

        def paintEvent(self, _event: Any) -> None:
            """Draw the plot: the widget's own pixels, the way :meth:`render_image` draws them."""
            painter = gui.QPainter(self)
            painter.setRenderHint(gui.QPainter.RenderHint.Antialiasing, True)
            paint_plot(painter, self._shown(), self._look(self.width(), self.height()))
            painter.end()

        def render_image(self, width: int, height: int) -> Any:
            """The plot painted into a ``QImage`` of this size: always the finished picture."""
            image = gui.QImage(int(width), int(height), gui.QImage.Format.Format_ARGB32)
            painter = gui.QPainter(image)
            painter.setRenderHint(gui.QPainter.RenderHint.Antialiasing, True)
            paint_plot(painter, self._data, self._look(width, height))
            painter.end()
            return image

        def save(self, path: Any) -> str:
            """The plot written as a PNG, at the size it is on screen, and where it went."""
            self.render_image(self.width() or PREFERRED[0],
                              self.height() or PREFERRED[1]).save(str(path), "PNG")  # fmt: skip
            return str(path)

        # -- the mouse -------------------------------------------------------------------

        def mousePressEvent(self, event: Any) -> None:
            """Begin whatever the press is over: an edge, a label, a region, a rectangle, a turn."""
            spot = (event.position().x(), event.position().y())
            if event.button() != core.Qt.MouseButton.LeftButton:
                super().mousePressEvent(event)
                return
            self.setFocus()
            hit = self._hit(spot)
            if hit.kind == "close":
                spans = list(regions_of(self._data))
                self._announce(spans[:hit.region] + spans[hit.region + 1:])
                return
            if hit.kind == "label":
                self._chosen = hit.region
                self.update()
                return
            if not self._frame().contains(*spot):
                super().mousePressEvent(event)
                return
            self._begin(spot, hit)

        def _begin(self, spot: tuple[float, float], hit: Hit) -> None:
            """Start the gesture this kind of picture and this spot begin."""
            self._from = self._to = spot
            self._on_region = hit.region if hit.kind == "inside" else None
            self._gesture = self._gesture_for(hit)
            self._edge_region, self._edge_end = hit.region, hit.end
            self._turned_from = self._view
            self.update()

        def _gesture_for(self, hit: Hit) -> str:
            """Which gesture a press inside the frame begins, from the chart and the hit."""
            if self._data.chart in TURNED:
                return "turn"
            if self._data.chart not in ONE_D:
                return "rectangle"
            return "edge" if hit.kind == "edge" else "region"

        def _hit(self, spot: tuple[float, float]) -> Hit:
            """What the mouse is on: a region's cross, a label, an edge, a body, or nothing."""
            box = self._frame()
            for label in region_labels(self._data, box):
                if label.closing(*spot):
                    return Hit("close", label.region, 0)
                if label.contains(*spot):
                    return Hit("label", label.region, 0)
            if not box.contains(*spot):
                return Hit("", 0, 0)
            xs, _ys = scales_for(self._data, box)
            for index, (low, high) in enumerate(regions_of(self._data)):
                if any(abs(spot[0] - xs.to_pixel(value)) <= EDGE_PIXELS for value in (low, high)):
                    return Hit("edge", index, int(
                        abs(spot[0] - xs.to_pixel(high)) <= EDGE_PIXELS))  # fmt: skip
                if xs.to_pixel(low) < spot[0] < xs.to_pixel(high):
                    return Hit("inside", index, 0)
            return Hit("frame", 0, 0)

        def mouseMoveEvent(self, event: Any) -> None:
            """Carry on the gesture in flight, and read out what is under the mouse."""
            spot = (event.position().x(), event.position().y())
            if self._from is not None:
                self._moving(spot)
            self._read(spot)

        def _moving(self, spot: tuple[float, float]) -> None:
            """Turn the picture, stretch a region's edge, mark a region, or draw a rectangle."""
            start = self._from or spot
            if self._gesture == "turn":
                self._view = self._turned_from.turned(spot[0] - start[0], spot[1] - start[1])
                self.update()
                return
            self._to = spot
            if self._gesture == "edge":
                self._dragging = self._edge_span(spot[0])
            elif self._gesture == "region":
                self._dragging = self._span(start[0], spot[0]) if self._far(start, spot) else None
            elif self._far(start, spot):
                self._rectangle = self._rect(start, spot)
            self.update()

        def _read(self, spot: tuple[float, float]) -> None:
            """Say what is under the mouse to the tooltip and to whoever is listening.

            The cursor says what the mouse would do here before it is done: a region's edge is
            a resize, its cross removes it, and the frame is somewhere a drag means something.
            """
            qt = plotparts.tools()
            hit = self._hit(spot)
            self._hover = spot if hit.kind != "" else None
            cursors = {"edge": qt.core.Qt.CursorShape.SizeHorCursor,
                       "close": qt.core.Qt.CursorShape.PointingHandCursor,
                       "label": qt.core.Qt.CursorShape.PointingHandCursor}  # fmt: skip
            resting = (qt.core.Qt.CursorShape.CrossCursor if hit.kind
                       else qt.core.Qt.CursorShape.ArrowCursor)  # fmt: skip
            self.setCursor(cursors.get(hit.kind, resting))
            sentence = bin_sentence(self._data, self._frame(), *spot)
            self.setToolTip(sentence)
            for heard in self.on_hover:
                heard(sentence)
            self.update()

        def leaveEvent(self, event: Any) -> None:
            """The mouse has left: the note about a bin goes with it."""
            self._hover = None
            self.update()
            super().leaveEvent(event)

        def mouseReleaseEvent(self, event: Any) -> None:
            """Finish a gesture: a region, a rectangle, a click or a turn."""
            if event.button() != core.Qt.MouseButton.LeftButton or self._from is None:
                super().mouseReleaseEvent(event)
                return
            spot = (event.position().x(), event.position().y())
            gesture, start = self._gesture, self._from
            self._from = self._to = None
            self._dragging = None
            self._gesture = ""
            self._finished(gesture, start, spot, event.globalPosition().toPoint())
            self.update()

        def _finished(self, gesture: str, start: tuple[float, float], spot: tuple[float, float],
                      where: Any) -> None:  # fmt: skip
            """What a finished gesture means, in the order the window expects to hear it."""
            if gesture == "turn":
                self._turned()
            elif gesture == "edge":
                self._resized(spot[0])
            elif gesture == "rectangle" and self._far(start, spot):
                self._rectangled(start, spot)
            elif self._far(start, spot):
                self._regioned(start, spot)
            else:
                self._clicked(spot, where)

        def _turned(self) -> None:
            """The turn is done: the window records where the eye ended up."""
            for told in self.on_turn:
                told(self._view.theta, self._view.phi)

        def _resized(self, x: float) -> None:
            """A region's edge moved to where the button let go, and the whole set is reported."""
            spans = list(regions_of(self._data))
            low, high = spans[self._edge_region]
            moved = self._value(x)
            first, other = (moved, high) if self._edge_end == 0 else (low, moved)
            spans[self._edge_region] = (min(first, other), max(first, other))
            self._announce(spans, spans[self._edge_region])

        def _regioned(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """A drag across the frame marks a region, and the window hears both forms of it."""
            low, high = self._span(start[0], spot[0])
            for selected in self.on_select:
                selected(low, high)
            self._announce([*list(regions_of(self._data)), (low, high)], (low, high))

        def _rectangled(self, start: tuple[float, float], spot: tuple[float, float]) -> None:
            """A rectangle is kept until the next picture, and reported on both axes."""
            self._rectangle = self._rect(start, spot)
            low, high = self._span(start[0], spot[0])
            for selected in self.on_select:
                selected(low, high)
            for told in self.on_box:
                told(*self._rectangle)

        def _clicked(self, spot: tuple[float, float], where: Any) -> None:
            """A press and release in one place: choose a region, read the data, or a click."""
            if self._on_region is not None:
                self._chosen = self._on_region
                self.update()
                return
            value = self._value(spot[0])
            if self._on_data(spot, value, where):
                return
            for clicked in self.on_click:
                clicked(value)

        def _on_data(self, spot: tuple[float, float], value: float, where: Any) -> bool:
            """Whether the click landed on or just under the bars, and tell whoever asked."""
            if not self._data.bars or not self._near_bars(spot):
                return False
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
            """Double-clicking a label edits it in place; anywhere else shows it all again."""
            if event.button() != core.Qt.MouseButton.LeftButton:
                super().mouseDoubleClickEvent(event)
                return
            label = self._label_at((event.position().x(), event.position().y()))
            if label is not None:
                self._edit(label.region, label.low, label.high,
                           (label.left, label.top, label.width, label.height))  # fmt: skip
                return
            self._view = DEFAULT
            for reset in self.on_reset:
                reset()
            self.update()

        def _label_at(self, spot: tuple[float, float]) -> Any:
            """The region label a point is on, or ``None``."""
            for label in region_labels(self._data, self._frame()):
                if label.contains(*spot):
                    return label
            return None

        # -- the keys --------------------------------------------------------------------

        def keyPressEvent(self, event: Any) -> None:
            """Backspace removes the chosen region; Escape clears them all and ends a drag."""
            if event.key() in (core.Qt.Key.Key_Backspace, core.Qt.Key.Key_Delete):
                self._removed_chosen()
                return
            if event.key() != core.Qt.Key.Key_Escape:
                super().keyPressEvent(event)
                return
            self._escaped()

        def _removed_chosen(self) -> None:
            """Remove the region a click chose, and leave every other one where it was."""
            spans = list(regions_of(self._data))
            if self._chosen is None or self._chosen >= len(spans):
                return
            del spans[self._chosen]
            self._announce(spans)

        def _escaped(self) -> None:
            """Drop a drag in flight, clear every region, and tell the window the range is done."""
            self._from = self._to = None
            self._dragging = None
            self._gesture = ""
            self._chosen = None
            if regions_of(self._data):
                self._announce([])
            for escaped in self.on_escape:
                escaped()
            self.update()

        # -- the label's editor ----------------------------------------------------------

        def _edit(self, index: int, low: float, high: float, where: tuple[float, ...]) -> None:
            """Open a one-line editor over a label: its two ends in place, Return to keep them."""
            self._editing = index
            self._editor = widgets.QLineEdit(self)
            self._editor.setText(f"{plotparts.short(low)} {plotparts.RANGE_DASH} "
                                 f"{plotparts.short(high)}")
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
            """The numbers typed into a label: the region's new ends, if both of them parse."""
            ends = parse_region(self._editor.text())
            if ends is not None and self._editing is not None:
                spans = list(regions_of(self._data))
                spans[self._editing] = ends
                self._announce(spans)
            self._closed()

        def _closed(self) -> None:
            """Take the editor away, whether its text was kept or abandoned."""
            editor, self._editor = self._editor, None
            self._editing = None
            editor.deleteLater()
            self.setFocus()

        # -- the regions, reported -------------------------------------------------------

        def _announce(self, spans: list[tuple[float, float]],
                     focus: tuple[float, float] | None = None) -> None:  # fmt: skip
            """Report the whole new set of regions: sorted, merged and chosen, as one answer.

            The caller answers with new data and never with a choice of ours: which region is
            chosen is the reader's last gesture, and it is worked out from the span they marked.
            """
            merged = merge_regions(spans)
            self._chosen = (chosen_after(merged, focus) if focus is not None
                            else len(merged) - 1 if merged else None)  # fmt: skip
            for told in self.on_regions:
                told(merged)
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

        def _rect(self, start: tuple[float, float],
                  spot: tuple[float, float]) -> tuple[float, float, float, float]:  # fmt: skip
            """The data rectangle two pixels cover, low before high on both axes."""
            xs, ys = scales_for(self._data, self._frame())
            across = sorted((xs.to_data(start[0]), xs.to_data(spot[0])))
            along = sorted((ys.to_data(start[1]), ys.to_data(spot[1])))
            return (across[0], along[0], across[1], along[1])

        def _far(self, start: tuple[float, float], spot: tuple[float, float]) -> bool:
            """Whether a drag has gone far enough to mean a range rather than a click."""
            return abs(spot[0] - start[0]) >= CLICK_PIXELS

    _CLASS.append(_Plot)
    return _Plot


def _still_chosen(index: int | None, plot: PlotData) -> int | None:
    """The chosen region's index in the new picture, or ``None`` where it no longer exists."""
    return index if index is not None and index < len(regions_of(plot)) else None


def _primary(plot: PlotData) -> Any:
    """The bars a click reads: the ones being explored, else the first there are."""
    explored = [bars for bars in plot.bars if bars.style == "data"]
    return explored[0] if explored else plot.bars[0]
