"""The region line: what the regions hold, what can be done with them, and the cut they write.

A drag marks a region and the pad reports it; this strip under the pad is the one place that
says what the regions now are and offers, once, what all of them are for. It replaces the first
window's one-range bar, which could hold a single drag: a side-band study needs a band below the
peak and a band above it, so the gestures that bar had - keep this, cut it out, zoom, clear -
belong to the set of regions and not to one of them.

Regions on two axes are the same thing seen from a flat picture of two expressions - a rectangle,
the ellipse inside it, a polygon of clicked corners, a band of either scale - so they are read
here too, and the line says what they hold in the one sentence it says bands in. What differs is
only what the buttons can mean: *Keep what lies between* is the signal window of two side bands
and nothing at all between a window of ``mass`` and one of ``time``, so it is offered where it is
that and hidden where it is not.

Two things here are deliberately not the widget's own. The count, the cut and the number of
regions are the workbench's - ``marks()``, ``region_cut`` and ``region_entries()`` - so that what
a reader copies out of the line is character for character what *Keep only these* keeps and what
the macro replays; and the pad's report of every region it carries is turned into workbench calls
by :func:`follow` and :func:`follow_shapes`, which are plain functions so that the translation can
be checked without a window.

The pad reports a whole set of regions after each gesture and not a change to one of them: a
drag may have merged two, an edge may have moved one, a label may have been renamed and a cross
may have removed one. Working out which of those happened is this module's job, and it is done
by name for a band and by place for a shape, because a band's name is the one thing a gesture
never changes by accident and a shape has an order the reader made it in.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from ...viewsession import MarkedRegion, MarkedShape
from ..bench import _regions, _shapes
from ..bench.plotdata import Band, Shape
from ..bench.workbench import Marks, Workbench
from ..browser import qt as qtapp
from ..window import qt_modules

__all__ = ["CUT_HINT", "OFFERS", "POLYGON_HINT", "SCALES", "RegionLine", "follow", "follow_shapes",
           "rounded", "sentence", "wanted", "wanted_shapes"]  # fmt: skip

#: How much wider than the regions themselves *Zoom* draws them: a fifteenth either side, so
#: that a band is a band in the picture and not the frame's own edge.
ZOOM_MARGIN = 0.15

#: What the line says under the buttons: the cut is a line of ROOT, and it is the line the line
#: is for - nothing is selected here that cannot be copied into a macro.
CUT_HINT = "the cut these regions stand for · copy it into any ROOT macro"

#: The same, when one of the regions is a polygon: its term is a name, and a line of ROOT that
#: says ``cutg1`` means nothing until the macro has declared the ``TCutG`` of that name.
POLYGON_HINT = ("the cut these regions stand for · the macro declares the TCutG each name is "
                "before it reads the selection")

#: What the line reads before a region is marked. The line is hidden then and the sentence is
#: kept for a caller that asks for it anyway: a strip that says "0 regions" is a control that
#: looks broken.
NOTHING = "no region is marked · drag across the pad to mark one, and again for a second"

#: What the buttons say and what pressing them means. A `how` is handed to
#: ``keep_regions`` and is one of the three cuts it keeps; the rest are the line's own gestures.
OFFERS: tuple[tuple[str, str, str], ...] = (
    ("Keep only these", "only",
     "keep one cut of the entries inside the regions, joined with || · it is the cut written "
     "under them"),
    ("Cut these out", "out",
     "keep the negation of the regions' cut: everything they do not hold"),
    ("Keep what lies between", "between",
     "keep the gaps between two side bands - the signal window two of them stand for"),
    ("Fit the background in them", "background",
     "fit the smooth function last used to the bins inside the side bands only, and read the "
     "gaps between them off it"),
    ("Zoom", "zoom",
     "redraw over the region's own span, with a little margin either side · a double click "
     "shows everything again"),
    ("Clear", "clear", "remove every region, as Escape does"),
)  # fmt: skip

#: The two ways of scaling the entries inside another expression's regions, as the switch beside
#: the line names them: as they are, or to the area of everything shown so that two pictures can
#: be read one against the other.
SCALES: tuple[tuple[str, str, str], ...] = (
    ("entries", "entries",
     "draw the entries inside the regions as they are, binned as this picture is"),
    ("area", "same area",
     "scale them to the area of everything shown, so that two pictures' amber can be compared"),
)  # fmt: skip


def sentence(count: int, entries: int, on: str = "") -> str:
    """What the line says the regions hold: ``2 regions · 18,187 entries in them``.

    The numbers are the workbench's own - how many regions it answers for and ``region_entries()``
    - so that the line and the cut beneath it are always two readings of one state, and the
    singular is written for the one region a cut is a cut of. ``on`` names the expression the
    regions were marked on, and is given when that expression is on no axis: a reader looking at
    the lifetime, told there are two regions and 18,226 entries in them, has to be told that they
    are two windows of the mass.
    """
    if count <= 0:
        return NOTHING
    regions = "1 region" if count == 1 else f"{count:,} regions"
    where = f" on {on}" if on else ""
    return f"{regions}{where} · {entries:,} entries in {'it' if count == 1 else 'them'}"


def rounded(ends: tuple[float, float]) -> tuple[float, float]:
    """A dragged range as six figures either end: what a drag across a pixel can mean.

    A region's ends are the cut it writes, and a cut that reads ``5202.9078947368425 <= mass``
    is a cut nobody can check by eye. Six figures is finer than any bin and coarser than a
    pixel, and it is what the first window's dragged range was rounded to.
    """
    return float(f"{float(ends[0]):.6g}"), float(f"{float(ends[1]):.6g}")


def follow(workbench: Workbench, bands: Sequence[Band]) -> None:
    """Make the workbench's regions the ones the pad just reported.

    The pad reports every region it carries, with the Name it was given and the axis its
    expression lies on, after each gesture, and the workbench keeps the same set under names of
    its own. Reconciling the two by name is what makes one translation cover every gesture: a
    band whose name the workbench still holds and whose ends have moved is a region being
    dragged; a labelled band with no region of that name is a label being typed; a band with no
    label at all is a drag that marked something new - a region of whichever column the scale it
    was dragged along is - and a region the pad no longer reports is one whose cross was pressed.
    A new region that lands on a marked one is joined to it by the workbench itself, so a drag
    that widens a band widens the band and not a second band beside it.

    A picture of two expressions is marked by dragging along either scale, and the two ends of a
    band beside the frame are ends of the column up the page: so a band carries its axis here and
    a new one is marked on that column, which is what makes the same gesture one thing on a
    distribution and on a heat map.
    """
    wanted_ = wanted(workbench, bands)
    kept = {one.name for one in wanted_}
    _dropped(workbench, kept)
    for one in _reported(bands):
        _placed(workbench, one)


def wanted(workbench: Workbench, bands: Sequence[Band]) -> tuple[MarkedRegion, ...]:
    """The regions the pad's report would leave, worked out without touching the workbench.

    This is :func:`follow`'s translation made on a copy of the regions instead of on them, and
    it is what the line under the pad reads while a drag is in flight: the count and the cut a
    reader sees as an edge moves are the ones they will get when they let go, and nothing is
    marked, recorded or replayed until they do.
    """
    reported = _reported(bands)
    held = _without(workbench.regions, {label for _axis, _low, _high, label in reported if label})
    for _axis, low, high, label in reported:
        held = _grew(held, low, high, label)
    return held


def _reported(bands: Sequence[Band]) -> list[tuple[str, float, float, str]]:
    """The bands the pad reports, as the axis, the ends and the name the workbench keeps them by.

    Two ends written to six figures, because a drag lands on a pixel and a cut that reads
    ``5202.9078947368425 <= mass`` is a cut nobody can check by eye; and the axis, because which
    scale a band was dragged along says which column its ends are ends of.
    """
    return [(str(one.axis), *rounded((one.low, one.high)), str(one.label)) for one in bands]


def follow_shapes(workbench: Workbench, shapes: Sequence[Shape]) -> None:
    """Make the workbench's shapes the ones the pad just reported.

    The pad reports every shape it carries after each gesture, in the order the reader made
    them, and the workbench keeps this picture's shapes in the same order: so the two are
    reconciled by place, and each spot says which of the five gestures happened. A shape whose
    label is not the name the workbench has is a label being typed; one whose corners have moved
    is a drag of its edge, its corner or its body; one the pad reports and the workbench does not
    hold is a new ellipse or polygon; and one the workbench holds and the pad no longer reports
    has had its cross pressed. A new *rectangle* is left alone: the same drag arrives through
    the pad's box as well, and the box's own gesture has already marked it - two reports of one
    drag must not be two regions, nor two entries on the undo stack.

    Renaming and moving a shape in one label edit are two calls and so two steps of the undo
    stack, which is what the workbench offers: a name and a place are edited by two verbs.
    """
    held = workbench.shapes
    reported_ = tuple(_six_figured(one) for one in shapes)
    for at, one in enumerate(reported_[: len(held)]):
        _restated(workbench, held[at], one)
    for was in held[len(reported_):]:
        workbench.remove_region(was.name)
    for one in reported_[len(held):]:
        if not one.label and str(one.kind) != _shapes.RECTANGLE:
            workbench.add_shape(str(one.kind), one.x, one.y)


def wanted_shapes(workbench: Workbench, shapes: Sequence[Shape]) -> tuple[MarkedShape, ...]:
    """The shapes the pad's report would leave, worked out without marking anything.

    :func:`follow_shapes`'s translation made on a copy, which is what the line under the pad
    reads while a shape is being dragged: the count and the cut a reader sees while the shape
    follows the hand are the ones the release will leave, and nothing is marked, recorded or
    replayed until it does. A drag in flight moves a shape the workbench already holds, so the
    names are the workbench's own and no name has to be invented here.
    """
    would = tuple(workbench.shapes)
    for at, one in enumerate(tuple(_six_figured(one) for one in shapes)[: len(would)]):
        if _as_it_was(would[at], one):
            continue
        would = _shapes.moved(would, would[at].name, one.x, one.y)
    return would


def _six_figured(one: Shape) -> Shape:
    """A shape's corners to six figures, as a dragged band's two ends are: a pixel is not a number.

    A drag lands on a pixel, and what it stands for is a rectangle whose ends read
    ``5249.85 <= mass && mass < 5350.07`` and an ellipse whose centre and radii are the same kind
    of number. Left as the double a pixel divides out to, the cut a reader keeps says
    ``5249.854651162791`` - a number nobody can check by eye and no ROOT macro is the worse for.
    Six figures is finer than any bin and coarser than a pixel, and it is the rounding a band of
    one axis has always had, so the two kinds of region write their cuts in one voice.
    """
    return Shape(
        one.kind,
        np.asarray([rounded((value, value))[0] for value in one.x], dtype=float),
        np.asarray([rounded((value, value))[0] for value in one.y], dtype=float),
        one.label,
    )


def _restated(workbench: Workbench, held: MarkedShape, one: Shape) -> None:
    """One shape the pad reports where the workbench holds one: renamed, moved, or left alone."""
    name = held.name
    if one.label and str(one.label).strip() and str(one.label).strip() != name:
        name = str(one.label).strip()
        workbench.rename_region(held.name, name)
    if not _as_it_was(held, one):
        workbench.move_shape(name, one.x, one.y)


def _as_it_was(held: MarkedShape, one: Shape) -> bool:
    """Whether a shape the workbench holds is the one the pad reports, in place and of a kind."""
    same_x = tuple(float(value) for value in held.x) == tuple(float(v) for v in one.x)
    same_y = tuple(float(value) for value in held.y) == tuple(float(v) for v in one.y)
    return str(held.kind) == str(one.kind) and same_x and same_y


def _grew(held: Sequence[MarkedRegion], low: float, high: float,
          label: str) -> tuple[MarkedRegion, ...]:  # fmt: skip
    """``held`` with the region ``label`` moved to these ends, or a new one marked there.

    A region whose name the workbench still holds is moved and keeps its name however far it
    grows; a band with no name is something new, and lands on a marked band by joining it.
    """
    found = next((one for one in held if label and one.name == label), None)
    if found is None:
        return _regions.added(held, low, high, label or None)
    if (found.low, found.high) == (low, high):
        return tuple(held)
    return _regions.moved(held, found.name, low, high)


def _without(held: Sequence[MarkedRegion], named: set[str]) -> tuple[MarkedRegion, ...]:
    """``held`` less every region the pad no longer reports, by the name it kept."""
    return tuple(one for one in held if one.name in named)


def _dropped(workbench: Workbench, named: set[str]) -> None:
    """Take off every region the pad no longer reports, by the name it kept."""
    for one in workbench.regions:
        if one.name not in named:
            workbench.remove_region(one.name)


def _placed(workbench: Workbench, band: tuple[str, float, float, str]) -> None:
    """Mark the band the pad reports, or move the one of its name if the workbench holds it."""
    axis, low, high, label = band
    held = next((other for other in workbench.regions if label and other.name == label), None)
    if held is None:
        workbench.add_band(axis, low, high, label or None)
    elif (held.low, held.high) != (low, high):
        workbench.move_region(held.name, low, high)


def _line_class() -> Any:
    """The region line's ``QWidget``, built the first time a pad pane is made."""
    core, _gui, widgets = qt_modules()

    class RegionLine(widgets.QWidget):  # type: ignore[misc, name-defined]
        """The count, the buttons and the cut of every region marked on the plotted expression."""

        def __init__(self, workbench: Workbench) -> None:
            super().__init__()
            self.setObjectName("regionline")
            self.setAttribute(core.Qt.WidgetAttribute.WA_StyledBackground, True)
            self.workbench = workbench
            self._core = core
            #: What *Fit the background in them* means: the function explorer's own gesture, so
            #: that the fit it makes is the one the explorer's tiles make.
            self.on_fit: list[Callable[[], Any]] = []
            self.count = self._label(widgets, "count", "What the regions hold")
            self.cut = self._label(widgets, "cuttext", "The cut these regions stand for")
            self.cut.setToolTip(CUT_HINT)
            #: One button per thing the line offers, by the word the note gives it.
            self.buttons: dict[str, Any] = {}
            #: The two ways of scaling an overlay, by the word each is chosen by.
            self.scales: dict[str, Any] = {}
            self._lay_out(widgets)
            self._connect()
            self.refresh()

        def _label(self, widgets: Any, kind: str, name: str) -> Any:
            """One line of the strip: the count in the window's own face, the cut in the macro's.

            The count keeps the width its text asks for: it is the one number the strip exists to
            say - ``2 regions on mass · 18,226 entries in them`` - and a row of buttons beside it
            will shorten their own words, or take another line, before it shortens that. Which is
            why the count is fixed and the cut is what runs on.
            """
            made = widgets.QLabel()
            made.setObjectName(kind)
            made.setAccessibleName(name)
            made.setWordWrap(kind == "cuttext")  # the count is one line; only the cut runs on
            made.setTextInteractionFlags(core.Qt.TextInteractionFlag.TextSelectableByMouse)
            if kind == "count":
                made.setSizePolicy(widgets.QSizePolicy.Policy.Fixed,
                                   widgets.QSizePolicy.Policy.Preferred)  # fmt: skip
            return made

        def _lay_out(self, widgets: Any) -> None:
            """The count and the switch on one line, the buttons on the next, the cut under them.

            The note draws the line with the count first and the buttons running on beside it - and
            running on to a second row when there are more of them than fit, which is what six of
            them beside a count and a switch are at this window's width. A row of its own is that
            second row: the count keeps every figure of ``18,226``, and no button has to say *Fit
            the background in the* instead of *Fit the background in them*.
            """
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(8, 4, 8, 4)
            down.setSpacing(4)
            across = widgets.QHBoxLayout()
            across.setSpacing(6)
            across.addWidget(self.count)
            across.addStretch(1)
            across.addWidget(self._scale(widgets, across))
            down.addLayout(across)
            offered = widgets.QHBoxLayout()
            offered.setSpacing(6)
            for label, how, tooltip in OFFERS:
                self.buttons[how] = self._button(widgets, offered, label, tooltip, how)
            offered.addStretch(1)
            down.addLayout(offered)
            down.addWidget(self.cut)

        def _scale(self, widgets: Any, across: Any) -> Any:
            """*entries | same area*: how the amber overlay of another expression is scaled.

            A side-band study read from another branch is two histograms over one axis, and two
            shapes can only be compared when they are drawn to the same area - which is what the
            second of the two says. The switch is a way of looking and not a gesture, so it is
            not a step of the macro: it is the workbench's ``set_overlay_scale`` and nothing else.
            """
            row = widgets.QWidget()
            row.setObjectName("regionscale")
            laid = widgets.QHBoxLayout(row)
            laid.setContentsMargins(0, 0, 0, 0)
            laid.setSpacing(4)
            for how, label, tooltip in SCALES:
                made = widgets.QRadioButton(label)
                made.setObjectName(f"scale-{how}")
                made.setAccessibleName(label)
                made.setToolTip(tooltip)
                laid.addWidget(made)
                self.scales[how] = made
            self.scales["entries"].setChecked(True)
            self.scale_row = row
            self.scale_row.setVisible(False)  # a switch over an overlay that is not drawn is noise
            across.addWidget(row)
            return row

        def _button(self, widgets: Any, across: Any, label: str, tooltip: str,
                    how: str) -> Any:  # fmt: skip
            """One button of the strip, named for a test and a screen reader."""
            made = widgets.QPushButton(label)
            made.setObjectName(f"region-{how}")
            made.setAccessibleName(label)
            made.setToolTip(tooltip)
            across.addWidget(made)
            return made

        def _connect(self) -> None:
            """Every button is one workbench call, and the cut is the workbench's own text."""
            for _label, how, _tip in OFFERS:
                self.buttons[how].clicked.connect(lambda *_args, one=how: self.pressed(one))
            for how, _label, _tip in SCALES:
                self.scales[how].toggled.connect(self._scaled)

        def _scaled(self, on: bool) -> None:
            """One of the two scales chosen: the overlay is drawn that way, and the plot redraws.

            The signal is taken by a method of this widget rather than by a closure, so that the
            connection belongs to the radio's receiver and is let go with it: a closure held by a
            radio button outlives the widget at the end of a test, and calling into a Python that
            has gone is a crash at exit and not a warning.
            """
            chosen = self.sender()
            how = next((one for one, held in self.scales.items() if held is chosen), "")
            if on and how and how != self.workbench.overlay_scale:
                self.workbench.set_overlay_scale(how)

        # -- what the line shows ------------------------------------------------------------

        def refresh(self) -> None:
            """Say what the regions hold now, and which of the buttons this set of them is for."""
            self.reading(self.workbench.marks(), self.workbench.marked_elsewhere)

        def preview(self, regions: Sequence[MarkedRegion]) -> None:
            """Read a set of bands that is not marked yet: what a drag in flight would leave.

            The numbers come from the workbench, from the values the picture has already read, so
            they are the ones the reader will see when they let go - and nothing here marks,
            records or replays anything, which keeps a drag one step of the macro and not a
            hundred.
            """
            self.reading(self.workbench.marks(regions=regions),
                         self.workbench.marked_elsewhere, regions)  # fmt: skip

        def preview_shapes(self, shapes: Sequence[MarkedShape]) -> None:
            """Read a set of shapes a drag in flight would leave, with nothing marked yet."""
            self.reading(self.workbench.marks(shapes=shapes), self.workbench.marked_elsewhere)

        def reading(self, marks: Marks, on: Sequence[str] = (),
                    across: Sequence[MarkedRegion] | None = None) -> None:  # fmt: skip
            """Write one reading of the regions into the strip, whichever set it was read from.

            ``on`` names the expressions the regions were marked on when none of them is on an
            axis, because two windows of the mass drawn over a picture of the lifetime are two
            regions of a column the reader cannot see, and the line has to say which. ``across``
            is the set of windows on the axis across the frame - the ones a drag in flight would
            leave, or the marked ones when nobody is dragging - because which buttons mean
            something is a question about those windows and not about the count.
            """
            held = self.workbench.bands_across if across is None else tuple(across)
            self.count.setText(sentence(marks.count, marks.entries, ", ".join(on)))
            self.cut.setText(marks.cut)
            self.cut.setToolTip(POLYGON_HINT if marks.declared else CUT_HINT)
            self.setVisible(marks.count > 0)
            self._offered(held)
            self._scaling(on)

        def _offered(self, across: Sequence[MarkedRegion]) -> None:
            """Show only the buttons that mean something for the regions this picture holds.

            *Keep what lies between* keeps the gaps between two side bands, so it is offered for
            two regions marked on the axis across and hidden elsewhere: a gap between a window of
            ``mass`` and one of ``time`` is nothing at all. *Fit the background in them* reads
            the same gaps off a smooth function fitted inside the bands, so it is offered for two
            windows of *any* one column - including one drawn over this picture in amber, where
            the fit is of the distribution the windows are drawn over. A shape marked on two axes
            is fitted by a function of two variables, which is not these buttons at all. *Zoom* is
            offered for one window to draw over - one band, or the rectangle a drag marked -
            because a zoom is one span and not a set of them.
            """
            workbench = self.workbench
            two_bands = (len(across) >= 2 and not workbench.bands_up and not workbench.shapes)
            self.buttons["between"].setVisible(two_bands)
            self.buttons["background"].setVisible(self._two_windows(across))
            self.buttons["zoom"].setVisible(workbench.box_selection is not None or (
                len(across) == 1 and not workbench.bands_up and not workbench.shapes))  # fmt: skip

        def _two_windows(self, across: Sequence[MarkedRegion]) -> bool:
            """Whether two regions of one column are marked: the windows a background is read in.

            A background is fitted inside two windows and read in the gap between them, and the
            windows are windows of a column - of the one across the frame, of the one up it, or
            of any other this picture is drawing over itself in amber. Two of those are a
            side-band study whether or not that column is one of this picture's axes.
            """
            if self.workbench.shapes:
                return False
            counts = (len(across), len(self.workbench.bands_up),
                      len(self.workbench.bands_elsewhere))  # fmt: skip
            return max(counts) >= 2

        def _scaling(self, on: Sequence[str]) -> None:
            """Offer the two scales only when an overlay is drawn for them to scale."""
            held = bool(on)
            self.scale_row.setVisible(held)
            if not held:
                return
            for how, _label, _tip in SCALES:
                self.scales[how].blockSignals(True)
                self.scales[how].setChecked(how == self.workbench.overlay_scale)
                self.scales[how].blockSignals(False)

        # -- what the buttons do ------------------------------------------------------------

        def pressed(self, how: str) -> Any:
            """One button, by the word the line gives it: a kept cut, a fit, a zoom or a clear."""
            made = {"zoom": self.zoomed, "clear": self.cleared,
                    "background": self.fitted}.get(how)  # fmt: skip
            if made is not None:
                return made()
            with qtapp.busy():
                return self.workbench.keep_regions(how)

        def zoomed(self) -> None:
            """*Zoom*: the region's own span with a little margin either side, redrawn.

            A zoom is the selection and then the workbench's own zoom, because that is what a
            zoom is here: the same gesture the dragged range used to be, over the span the region
            covers rather than over the pixels one drag covered. The rectangle a drag marked is
            already a selection of both axes, so that one is the workbench's own box zoom and no
            second gesture is needed to put it there.
            """
            if self.workbench.box_selection is not None:
                with qtapp.busy():
                    self.workbench.zoom()
                return
            held = self.workbench.regions
            if not held:
                return
            low, high = held[0].low, held[-1].high
            margin = (high - low) * ZOOM_MARGIN
            with qtapp.busy():
                self.workbench.select(low - margin, high + margin)
                self.workbench.zoom()

        def cleared(self) -> None:
            """*Clear*: every region off the expression, as Escape does it."""
            with qtapp.busy():
                self.workbench.clear_regions()

        def fitted(self) -> Any:
            """*Fit the background in them*: the explorer fits a smooth function to the bins
            inside the regions only, which is what a side-band estimate is read off."""
            made: Any = None
            for listener in self.on_fit:
                made = listener()
            return made

    return RegionLine


_LINE: list[Any] = []


def RegionLine(workbench: Workbench) -> Any:
    """The region line over one workbench, its class built on the first call."""
    if not _LINE:
        _LINE.append(_line_class())
    return _LINE[0](workbench)
