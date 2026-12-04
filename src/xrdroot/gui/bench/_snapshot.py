"""What a workbench holds, frozen into plain data a face in another process can paint.

A window that shares its workbench with a child cannot read the workbench: what it paints from
has to cross a pipe as picklable values, and it has to be *one* reading of *one* state rather
than a dozen reads of a workbench that is being stepped underneath it between them. So the
state is read once, where no job is running - at the end of a gesture - and what comes back is
this frozen dataclass: the status line, the axes and the expression drawn, the cut flow, the
steps the macro would replay, what undo and redo would do, the messages, the regions and shapes
marked with what they hold, the current tree's columns, the files that are open and which of
them is current, whether the picture is drawn from a read still coming in, what was fitted
last, and the switches that change only how the picture is painted.

A picture is deliberately not here. A picture is
:class:`~xrdroot.gui.bench.plotdata.PlotData`, which is already plain data - it is what a
gesture answers *as* - so a window takes it from the event that carried it and takes the rest
of its panels from a snapshot, and neither is computed twice.

Kept values are deliberately not here either. A snapshot of a nine-million-entry tree is a few
kilobytes because every number in it is a count, a name or a sentence; the arrays it was
counted from stay in the process that read them.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass, replace
from typing import Any

from ...viewsession import MarkedRegion, MarkedShape
from . import functions
from .workbench import CutRow, Workbench

__all__ = ["FileRow", "Snapshot", "Toggles", "carried"]

#: The explorer's stand before a reader has chosen one: the table of functions every tile is a
#: fit of, which is what the panel shows on its first picture.
DEFAULT_STAND = functions.DEFAULT_STAND

#: The three switches over the pad that change only how a picture is painted, and so are held
#: by whichever face is painting rather than by the workbench: the bin grid, the statistics box,
#: and the bars drawn before the cuts. ``log_y`` is not one of them - a log axis is part of the
#: picture the workbench makes, and it is saved with the session.
SWITCHES = ("before", "grid", "stats")

#: The fields of a fitted answer that a face cannot paint with and a pipe cannot carry: the
#: function a tile was fitted with, and the gradient of that function's integral. A spline's is
#: built from a lambda the formula engine holds by name, so it pickles nowhere - and nothing a
#: face draws is made of it: the curve, the numbers and the covariance all cross as they are.
_UNCARRIED = ("function", "gradient")

#: What the undo button's sentence says when there is a gesture to undo, and what redo's says.
#: ``None`` is the sentence for a button with nothing behind it: a face greys it and says why.
WHAT_UNDO = "undo the last gesture · every gesture recorded is kept, newest first"
WHAT_REDO = "redo the gesture last undone · it is put back exactly as it was"


@dataclass
class Toggles:
    """The switches a face holds itself, and the stand its explorer is set to.

    These are a way of *looking* at a picture and not a thing the workbench did: nothing here is
    recorded, undone or saved with the session, which is why they are the face's own state and
    travel to a child as the messages that change them.
    """

    #: Whether the bin edges are drawn as a grid over the picture.
    grid: bool = False
    #: Whether the statistics box is drawn in the top right of the picture.
    stats: bool = True
    #: Whether the bars the cuts leave out are drawn behind the ones they keep, lighter.
    before: bool = True
    #: The explorer's chosen stand: which table of functions its tiles are fitted from.
    stand: str = DEFAULT_STAND

    def toggling(self, name: str, on: bool) -> None:
        """Turn one switch over the pad on or off, refused in a sentence naming the three.

        A name that is not one of :data:`SWITCHES` is a face asking for a switch that does not
        exist - ``log_y`` and the chart are the workbench's own and are asked for by their own
        verbs - so it is refused rather than silently stored and never painted.
        """
        if name not in SWITCHES:
            raise ValueError(
                f"{name!r} is not a switch over the pad · the three are "
                f"{', '.join(SWITCHES)}, and a log axis and the chart kind are the workbench's "
                "own, set by their own verbs"
            )
        setattr(self, name, bool(on))


@dataclass(frozen=True)
class FileRow:
    """One open file as the Files panel lists it, and whether it is the one being shown.

    ``current`` is the file whose tree is on the plot. A file that is open and not current keeps
    every cut and every step it had, which is what makes a comparison between two samples
    possible at all - so the row says which one the panel is about.
    """

    key: str
    name: str
    detail: str
    current: bool


@dataclass(frozen=True)
class Snapshot:
    """The whole of what a window shows that is not a picture, as one frozen reading.

    Every field is a count, a name, a sentence or a tuple of them, so that a snapshot of any
    file is small enough to cross a pipe on every gesture. ``marked`` is the one number that is
    a *reading* rather than a state: the entries the regions marked on the picture pass, which
    is the number the region line promises and what *Keep only these* would leave. It is one
    count for the whole set of regions because that is the number the line shows: a count per
    region would be a second number a reader would have to add up to check the first.
    """

    #: The status bar: file, tree, entries, the share the cuts pass, and the live cut.
    status: str = ""
    #: The expressions the picture is drawn over, one for a distribution and two or three for
    #: a picture of two or three columns.
    axes: tuple[str, ...] = ()
    #: The expression in the box above the plot: what was drawn, or what was typed.
    expression: str = ""
    #: The binning the plot was asked for - bins, low, high - ``None`` where the engine chose.
    binning: tuple[int | None, float | None, float | None] = (None, None, None)
    #: ROOT's draw option the picture is painted with: ``HIST``, ``COLZ``, ``SCAT`` ...
    chart: str = ""
    #: Whether the vertical axis is logarithmic.
    log_y: bool = False
    #: How the entries inside a region are scaled when drawn over another expression:
    #: ``entries`` as they are or ``area`` to the area of everything shown.
    overlay: str = "entries"
    #: The cut flow, each row counted from the masks kept.
    cuts: tuple[CutRow, ...] = ()
    #: One line per recorded step, in the order the macro replays them.
    steps: tuple[str, ...] = ()
    #: What undo would do, or ``None`` when there is nothing to undo; likewise ``redo``.
    undo: str | None = None
    redo: str | None = None
    #: Every sentence Messages holds, oldest first.
    messages: tuple[str, ...] = ()
    #: The bands marked on an axis, and the shapes marked on a picture of two.
    regions: tuple[MarkedRegion, ...] = ()
    shapes: tuple[MarkedShape, ...] = ()
    #: The entries the marked regions pass: the region line's own count.
    marked: int = 0
    #: The current tree's branches, in the order Files lists them.
    columns: tuple[str, ...] = ()
    #: The files that are open, in the order they were opened.
    files: tuple[FileRow, ...] = ()
    #: The key of the tree being shown, ``None`` before one is chosen.
    current: str | None = None
    #: Whether the picture on the plot is drawn from a read that is still coming in.
    partial: bool = False
    #: The title of the study made last - the fit, the side-band estimate - or nothing.
    fit: str = ""
    #: The explorer's stand, and the three switches over the pad.
    stand: str = DEFAULT_STAND
    grid: bool = False
    stats: bool = True
    before: bool = True

    @classmethod
    def of(cls, bench: Workbench, toggles: Toggles | None = None) -> Snapshot:
        """Read one workbench once, with no job stepping it, into the plain data of a snapshot.

        ``toggles`` is the face's own state, which the workbench does not hold: it is copied in
        so that a window painting from a snapshot has the switches as well as the picture, and
        a face that has none of its own gets :class:`Toggles`'s defaults.
        """
        face = Toggles() if toggles is None else toggles
        viewer = bench.viewer
        return cls(
            status=bench.status(),
            axes=tuple(bench.axes),
            expression=bench.expression,
            binning=bench.binning,
            chart=bench.chart,
            log_y=bench.log_y,
            overlay=bench.overlay_scale,
            cuts=tuple(bench.cut_rows()),
            steps=tuple(bench.steps()),
            undo=_saying(bench.can_undo, WHAT_UNDO),
            redo=_saying(bench.can_redo, WHAT_REDO),
            messages=tuple(bench.messages),
            regions=tuple(bench.regions),
            shapes=tuple(bench.shapes),
            marked=_marked(bench),
            columns=_columns(viewer),
            files=tuple(_rows(bench)),
            current=bench.current,
            partial=bench.partial,
            fit=_fitted(bench),
            stand=face.stand,
            grid=face.grid,
            stats=face.stats,
            before=face.before,
        )


def carried(value: Any) -> Any:
    """One of the workbench's own answers, as much of it as a pipe can carry.

    A tile comes back from a fit with the function it was fitted with and the gradient of that
    function's integral, and a study of two variables comes back with the tile of its surface
    fit inside it. None of the three survives pickling, because a spline's function is built
    from a lambda, and none of them is anything a window paints: the curve the tile is drawn
    with, its numbers, its covariance and the surface's fitted values all cross untouched. So
    they are left behind here, once, rather than discovered one crash at a time.
    """
    if isinstance(value, tuple):
        return tuple(carried(one) for one in value)
    return _carried_one(value)


def _carried_one(value: Any) -> Any:
    """One answer, with the fields a pipe cannot carry blanked out of it."""
    if not is_dataclass(value) or isinstance(value, type):
        return value
    return replace(value, **_uncarried(value))


def _uncarried(value: Any) -> dict[str, Any]:
    """The fields to blank: the callables, and any tile a study carries inside it."""
    named = {field.name for field in fields(value)}
    left = {name: None for name in _UNCARRIED if name in named}
    inside = getattr(value, "surface_fit", None)
    if inside is not None:
        left["surface_fit"] = carried(inside)
    return left


def _saying(can: bool, sentence: str) -> str | None:
    """The sentence a history button carries, or ``None`` for a button with nothing behind it."""
    return sentence if can else None


def _marked(bench: Workbench) -> int:
    """The entries the regions marked on the picture pass, and nothing at all before a picture.

    Asked only of a picture that exists: the count is taken from values the picture has already
    read, so it costs two binary searches a region and never a pass over the file - but there is
    nothing to count on a workbench with no tree shown, and asking would make a snapshot of an
    empty window read one.
    """
    if bench.viewer is None or not bench.expression:
        return 0
    return bench.marks().entries


def _columns(viewer: Any) -> tuple[str, ...]:
    """The current tree's branch names, which is what the Files panel lists under it."""
    return () if viewer is None else tuple(str(one.name) for one in viewer.columns())


def _rows(bench: Workbench) -> list[FileRow]:
    """The Files panel's open files, marking the one whose tree is the one on the plot."""
    shown = (bench.current or "").partition(":")[0]
    return [FileRow(key=one.key, name=one.name, detail=one.detail, current=one.key == shown)
            for one in bench.explorer.roots()]  # fmt: skip


def _fitted(bench: Workbench) -> str:
    """What was studied last, by the title the result card carries, or nothing."""
    study = bench.study
    return "" if study is None else study.title
