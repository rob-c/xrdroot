"""The region line: what the regions hold, what can be done with them, and the cut they write.

A drag marks a region and the pad reports it; this strip under the pad is the one place that
says what the regions now are and offers, once, what all of them are for. It replaces the first
window's one-range bar, which could hold a single drag: a side-band study needs a band below the
peak and a band above it, so the gestures that bar had - keep this, cut it out, zoom, clear -
belong to the set of regions and not to one of them.

Two things here are deliberately not the widget's own. The count and the cut are the
workbench's - ``region_entries()`` and ``region_cut()`` - so that what a reader copies out of
the line is character for character what *Keep only these* keeps and what the macro replays; and
the pad's report of every region it carries is turned into workbench calls by :func:`follow`,
which is a plain function so that the translation can be checked without a window.

The pad reports a whole set of regions after each gesture and not a change to one of them: a
drag may have merged two, an edge may have moved one, a label may have been renamed and a cross
may have removed one. Working out which of those happened is this module's job, and it is done
by name, because a region's name is the one thing a gesture never changes by accident.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from ...viewsession import MarkedRegion
from ..bench import _regions
from ..bench.plotdata import Band
from ..bench.workbench import Workbench
from ..browser import qt as qtapp
from ..window import qt_modules

__all__ = ["CUT_HINT", "OFFERS", "RegionLine", "follow", "rounded", "sentence", "wanted"]

#: How much wider than the regions themselves *Zoom* draws them: a fifteenth either side, so
#: that a band is a band in the picture and not the frame's own edge.
ZOOM_MARGIN = 0.15

#: What the line says under the buttons: the cut is a line of ROOT, and it is the line the line
#: is for - nothing is selected here that cannot be copied into a macro.
CUT_HINT = "the cut these regions stand for · copy it into any ROOT macro"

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
     "keep the gaps between the regions - the signal window two side bands stand for"),
    ("Fit the background in them", "background",
     "fit the smooth function last used to the bins inside the regions only, and read the gaps "
     "off it"),
    ("Zoom", "zoom",
     "redraw over the regions' span, with a little margin either side · a double click shows "
     "everything again"),
    ("Clear", "clear", "remove every region, as Escape does"),
)  # fmt: skip


def sentence(count: int, entries: int) -> str:
    """What the line says the regions hold: ``2 regions · 18,187 entries in them``.

    The numbers are the workbench's own - the regions it holds and ``region_entries()`` - so
    that the line and the cut beneath it are always two readings of one state, and the singular
    is written for the one region a cut is a cut of.
    """
    if count <= 0:
        return NOTHING
    regions = "1 region" if count == 1 else f"{count:,} regions"
    return f"{regions} · {entries:,} entries in {'it' if count == 1 else 'them'}"


def rounded(ends: tuple[float, float]) -> tuple[float, float]:
    """A dragged range as six figures either end: what a drag across a pixel can mean.

    A region's ends are the cut it writes, and a cut that reads ``5202.9078947368425 <= mass``
    is a cut nobody can check by eye. Six figures is finer than any bin and coarser than a
    pixel, and it is what the first window's dragged range was rounded to.
    """
    return float(f"{float(ends[0]):.6g}"), float(f"{float(ends[1]):.6g}")


def follow(workbench: Workbench, bands: Sequence[Band]) -> None:
    """Make the workbench's regions the ones the pad just reported.

    The pad reports every region it carries, with the name it was given, after each gesture, and
    the workbench keeps the same set under names of its own. Reconciling the two by name is what
    makes one translation cover every gesture: a band whose name the workbench still holds and
    whose ends have moved is a region being dragged; a labelled band with no region of that name
    is a label being typed; a band with no label at all is a drag that marked something new; and
    a region the pad no longer reports is one whose cross was pressed. A new region that lands
    on a marked one is joined to it by the workbench itself, so a drag that widens a band widens
    the band and not a second band beside it.

    Only the bands across the picture are regions: a band up it is the same gesture on a picture
    of two expressions, which is a later phase of the note.
    """
    wanted_ = wanted(workbench, bands)
    kept = {one.name for one in wanted_}
    _dropped(workbench, kept)
    for one in wanted_:
        _placed(workbench, one)


def wanted(workbench: Workbench, bands: Sequence[Band]) -> tuple[MarkedRegion, ...]:
    """The regions the pad's report would leave, worked out without touching the workbench.

    This is :func:`follow`'s translation made on a copy of the regions instead of on them, and
    it is what the line under the pad reads while a drag is in flight: the count and the cut a
    reader sees as an edge moves are the ones they will get when they let go, and nothing is
    marked, recorded or replayed until they do.
    """
    reported = _reported(bands)
    held = _without(workbench.regions, {label for _low, _high, label in reported if label})
    for low, high, label in reported:
        held = _grew(held, low, high, label)
    return held


def _reported(bands: Sequence[Band]) -> list[tuple[float, float, str]]:
    """The bands across the picture, as the ends and the name the workbench keeps them under.

    Only the bands across the picture are regions: a band up it is the same gesture on a picture
    of two expressions, which is a later phase of the note.
    """
    return [(*rounded((one.low, one.high)), str(one.label))
            for one in bands if one.axis == "x"]  # fmt: skip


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


def _placed(workbench: Workbench, one: MarkedRegion) -> None:
    """Mark the region ``one``, or move the one of its name if the workbench holds it yet."""
    held = next((other for other in workbench.regions if other.name == one.name), None)
    if held is None:
        workbench.add_region(one.low, one.high, one.name)
    elif (held.low, held.high) != (one.low, one.high):
        workbench.move_region(held.name, one.low, one.high)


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
            self._lay_out(widgets)
            self._connect()
            self.refresh()

        def _label(self, widgets: Any, kind: str, name: str) -> Any:
            """One line of the strip: the count in the window's own face, the cut in the macro's."""
            made = widgets.QLabel()
            made.setObjectName(kind)
            made.setAccessibleName(name)
            made.setWordWrap(True)
            made.setTextInteractionFlags(core.Qt.TextInteractionFlag.TextSelectableByMouse)
            return made

        def _lay_out(self, widgets: Any) -> None:
            """The count and the buttons on one line, the cut the regions write under it."""
            down = widgets.QVBoxLayout(self)
            down.setContentsMargins(8, 4, 8, 4)
            down.setSpacing(4)
            across = widgets.QHBoxLayout()
            across.setSpacing(6)
            across.addWidget(self.count)
            across.addStretch(1)
            for label, how, tooltip in OFFERS:
                self.buttons[how] = self._button(widgets, across, label, tooltip, how)
            down.addLayout(across)
            down.addWidget(self.cut)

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

        # -- what the line shows ------------------------------------------------------------

        def refresh(self) -> None:
            """Say what the regions hold now, and which of the buttons this set of them is for."""
            self.reading(self.workbench.regions, self.workbench.region_entries())

        def preview(self, regions: Sequence[MarkedRegion], entries: int) -> None:
            """Read a set of regions that is not marked yet: what a drag in flight would leave.

            The count comes from the workbench, from the bars already drawn, so it is the number
            the reader will see when they let go - and nothing here marks, records or replays
            anything, which is what keeps a drag one step of the macro instead of a hundred.
            """
            self.reading(regions, entries)

        def reading(self, held: Sequence[MarkedRegion], entries: int) -> None:
            """Write one set of regions and its count into the strip, whichever set it is."""
            self.count.setText(sentence(len(held), entries))
            self.cut.setText(self._cut(held))
            self.setVisible(bool(held))
            self.buttons["between"].setVisible(len(held) >= 2)
            self.buttons["zoom"].setVisible(len(held) == 1)

        def _cut(self, held: Sequence[MarkedRegion]) -> str:
            """The cut a set of regions stands for, character for character as the workbench's.

            The same function makes the workbench's own ``region_cut``, so a cut read under a
            drag and the cut *Keep only these* keeps are one line and not two spellings of it.
            """
            if not held:
                return ""
            return str(_regions.cut_of(self.workbench.expression, held))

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
            """*Zoom*: the regions' span with a little margin either side, redrawn.

            A zoom is the selection and then the workbench's own zoom, because that is what a
            zoom is here: the same gesture the dragged range used to be, over the span the
            regions cover rather than over the pixels one drag covered.
            """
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
