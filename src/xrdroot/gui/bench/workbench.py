"""The workbench: everything the window does, with no window.

A face (the Qt window, the browser page) owns widgets and nothing else: it turns a gesture into
one call here and redraws what the listeners say changed. Keeping the behaviour here is what
makes the two faces agree, and what lets every rule - what a drag offers, what a cut row says,
what is recorded for the macro - be tested without a display.

Gestures never raise for a user's mistake. A refused formula, an empty range or a fit that
cannot start is a sentence in ``messages`` (topic ``"messages"``) and in the result's own
``message``; anything else is a bug and raises.
"""

from __future__ import annotations

import pathlib
import weakref
from collections.abc import Callable, Generator, Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal, NamedTuple, TypeVar, cast

import numpy as np

from ...errors import ROOTError, UnsupportedFeatureError
from ...formula.functions import TMATH
from ...treeview import TTreeViewer
from ...viewmacro import macro_text
from ...viewsession import (
    MarkedRegion,
    MarkedShape,
    PeakStep,
    Session,
    SplineStep,
    SurfaceStep,
    join,
    refuse_to_write_over,
)
from ..studies import MAX_PANELS
from ..workbench import numeric
from . import _fits, _kept, _regions, _shapes, _splines, _surfaces, functions
from ._columns import Columns, Kept
from ._demo import DEMO_FILE, write_demo
from ._expressions import axes_of, spelling
from ._format import (
    ENTRIES,
    POOR,
    between,
    cell,
    count,
    cut_text,
    estimate,
    number,
    range_of,
    step_line,
)
from ._jobs import (
    PAGE_COLUMNS,
    PENDING,
    Comparing,
    Counting,
    Exploring,
    Frozen,
    Job,
    Making,
    Paging,
    Showing,
    _Stepped,
    reads_nothing,
)
from ._kept import SLICE, Held, Mask, Slices, keepable
from ._picture import (
    bars_of,
    before_of,
    cells_of,
    comparison_plot,
    counted,
    curve_of,
    graph_curve,
    profile_of,
    pulls_of,
    side_bands,
)
from ._reading import Reading
from ._values import (
    AXIS_NAMES,
    SPARKLINE_ENTRIES,
    occupied,
    read,
    robust,
    sampled,
    sparkline_counts,
    stats_rows,
)
from .charts import SAMPLE, bins_of, charts_for, default_chart
from .explorer import MAX_DEPTH, Explorer, Item, Search
from .models import BACKGROUNDS, MODELS
from .plotdata import (
    Band,
    Bars,
    Cells,
    ChartKind,
    Curve,
    PlotData,
    Points,
    Pulls,
    Shape,
    Surface,
)

#: What a listener is told changed. A face redraws the panel of that name: the Files tree,
#: the plot, the cut list, the study panel, the rows, the macro text, the steps, the messages,
#: the status bar - and ``"history"`` when undo or redo became possible or impossible.
Topic = Literal[
    "files", "plot", "cuts", "study", "rows", "macro", "steps", "messages", "status", "history"
]

#: How many undoable gestures are remembered.
HISTORY = 100

#: What the plot says when no file is open: the welcome page's own words, which the face shows
#: instead of an empty picture.
NO_FILE = "no file is open yet · open a ROOT file, or the demo file, then click a branch"

#: What a study says when nothing is drawn: every study reads the plotted expression.
NO_EXPRESSION = "no column is drawn yet · click a branch in Files, or type an expression"

#: What the range gestures say with nothing dragged on the plot: the drag *is* the range.
NO_SELECTION = "no range is on the plot · drag across it to choose one, then press again"

#: What *Keep* says when the cut box holds nothing: there is no scratch to keep.
NOTHING_TO_KEEP = (
    "there is no cut to keep · type one in the cut box, and it is tried as you type"
)

#: What undo and redo say with nothing to do, so that a dead toolbar button explains itself.
NOTHING_UNDONE = "there is nothing to undo · every gesture already undone is in the redo stack"
NOTHING_REDONE = "there is nothing to redo · press undo first, and what it undid can be redone"

#: What the tiles say of a picture of three expressions: a function of two variables is fitted to
#: two axes, and three expressions are a cloud in space rather than a picture.
NO_SURFACE_3D = (
    "a picture of three expressions has no two axes for a function of two variables to be fitted "
    "to · plot two of them as a heat map, or choose the pair to fit"
)

#: What a click on a flat picture says when it brought only one coordinate: a menu opened at a
#: point in a heat map knows both, and a fit of a window found from one of them would be a fit of
#: the whole picture wearing the window's name.
NO_SECOND_AXIS = (
    "a click on a picture of two expressions says where it landed on both of them, and only one "
    "number came with it · give the y of the click as well, or fit the whole picture with *Fit*"
)

#: What a comparison says when the tree has no column a distribution can be made of.
NO_NUMERIC = (
    "a comparison draws every numeric column, and this tree holds none · a column of one "
    "number per entry is what a comparison is made of"
)

#: What zooming says of an expression of two axes: it has two binnings, and a drag of one
#: axis cannot say what the other was.
NO_ZOOM_2D = (
    "a two-dimensional expression has two axes and a drag of one cannot say how far the "
    "other runs · plot one column to zoom along it, or drag a box across the picture to "
    "zoom both"
)

#: What zooming a box says of a picture with no bins in it: a scatter and a cloud in space
#: are the entries themselves, and there is no binning to redraw over the rectangle.
NO_ZOOM_UNBINNED = (
    "a scatter and a cloud in space are the entries themselves and have no bins to zoom to · "
    "draw the two expressions as a heat map, boxes, contours, a lego or a surface, and zoom that"
)

#: What zooming a box says of a profile: it is binned across and its height is a mean per bin,
#: so a rectangle has only one of the two axes to set.
NO_ZOOM_PROFILE = (
    "a profile is a mean in each bin across and nothing is binned up the picture, so a "
    "rectangle has no second range to set · drag across the profile to zoom its one axis, or "
    "draw the same expressions as a heat map to zoom both"
)

#: How many bins a clicked peak's window is drawn afresh at: ROOT's own default for a draw, and
#: fine enough that a window of a few widths at half maximum holds a peak rather than four bins.
CLICK_BINS = 100

#: What *Keep only these* and its two companions say with nothing marked on the plot.
NO_REGION = (
    "no region is marked · drag across the plot to mark one, and the region line says what "
    "the regions hold and what cut they stand for"
)

#: What choosing a chart over a stored histogram or graph says: a file's object is its own
#: binning, and how it was drawn is part of what was stored.
STORED_CHART = (
    "a file's histogram is drawn as it was stored and its binning is not this window's to "
    "choose · click a branch in Files to draw one of the tree's own columns, and choose a "
    "chart there"
)

#: How much of a picture a thumbnail keeps: half the bins across and up, and a fifth of the
#: points, because a card is a hundred pixels wide and a full picture inside it is a smudge.
PREVIEW_BINS = 0.5
PREVIEW_POINTS = 0.2

#: What a user's mistake arrives as: the reader's and the engine's refusals, a formula that
#: does not read or a number that is not one (both are ``ValueError``), a path that is not
#: there, and a key a stale session names. Everything else is a bug in this package and is
#: left to raise, because a face that swallowed it would show an empty panel and no reason.
_MISTAKES = (ROOTError, OSError, ValueError, KeyError)

#: Why the system refused one path, in the words a newcomer can act on. The errno it prints is a
#: mechanism ("ENOENT", "EACCES") and Messages is read by someone who wants the consequence: what
#: went wrong with the file, and which step avoids it.
_REASONS: dict[type[OSError], str] = {
    FileNotFoundError: (
        "there is no file of that name · check the path for a typo, or open the demo file instead"
    ),
    IsADirectoryError: "that is a folder and not a file · choose a file inside it",
    NotADirectoryError: (
        "part of that path is a file and not a folder · check every folder along it"
    ),
    PermissionError: (
        "this account is not allowed to use it · choose a path you may read or write"
    ),
}


#: Everything a job may move besides the session its snapshot keeps: what the plot shows, the
#: study over it, the bars the last paint left, the spline's found count, and the tiles a panel
#: is drawing. A cancelled job puts all of them back, so cancel and never having started are the
#: same window.
_A_JOB_MOVES = ("_shown", "_study", "_overlaid", "_last_fit", "_paint",
                "_spline_count", "_spline_order", "_spline_found", "_tiles")  # fmt: skip

#: A job of any kind, handed back by a verb's twin exactly as it was made.
_Job = TypeVar("_Job", bound=Job)


def _sentence(why: BaseException, doing: str = "opened") -> str:
    """A user's mistake as the sentence Messages shows.

    The reader and this package already refuse in full sentences. The operating system does not:
    ``[Errno 2] No such file or directory: 'demo.root'`` names the errno instead of the problem,
    and a panel of fragments is exactly what a message panel exists to spare a reader - so a
    failed path is turned into a sentence here, and every other mistake is passed through.
    """
    if not isinstance(why, OSError):
        return str(why)
    return f"{why.filename or 'the file'} could not be {doing}: {_reason(why)}"


def _reason(why: OSError) -> str:
    """Why the system refused this path, or its own words when it is a case not named above."""
    for kind, said in _REASONS.items():
        if isinstance(why, kind):
            return said
    return f"the system refused it, saying {why.strerror or why}"


def _tree_news(search: Search) -> list[str]:
    """What a newly opened file has to say about the trees it found: which of several it is
    showing, what the others were, and that a search that stopped stopped.

    A file of one tree says nothing - it is the ordinary case, and the tree is simply there. A
    file of several is a choice the window made for the reader, so the window says which tree it
    chose and names the ones it did not, five of them and then a count: a file of forty trees
    gets a sentence a reader can finish, and the filter finds the rest by name.
    """
    said: list[str] = []
    if len(search.trees) > 1:
        said.append(
            f"This file holds {count(len(search.trees))} trees; showing "
            f"{search.paths()[0]}, the largest. {_named(search.paths()[1:])}"
        )
    if search.stopped:
        said.append(
            f"the search for trees stopped after {count(search.looked)} keys or "
            f"{MAX_DEPTH} folders, so a tree further in was not listed and not "
            "chosen · name the one you want with --tree"
        )
    return said


#: How many of a file's other trees one sentence names before it counts the rest.
_NAMED = 5


def _named(others: list[str]) -> str:
    """The trees a file did not show, as the rest of the sentence: five of them and a count."""
    shown = others[:_NAMED]
    left = len(others) - len(shown)
    said = (f"The other is {shown[0]}" if len(shown) == 1
            else f"The others are {', '.join(shown[:-1])} and {shown[-1]}")
    return f"{said} and {count(left)} more." if left else f"{said}."


def _boxed(bins: Any, low: Any, high: Any) -> tuple[int | None, float | None, float | None]:
    """The binning boxes as a count and two ends, refused in a sentence when a box is not a
    number: an empty box means the engine chooses, which is what the plot already does."""
    return _bins(bins), _number(low), _number(high)


def _bins(bins: Any) -> int | None:
    """A bin count as the engine takes it, refused unless it is a whole number of bins."""
    if bins is None or not str(bins).strip():
        return None
    counted = _number(bins)
    if counted is None or counted < 1 or counted != int(counted):
        raise ValueError(
            f"a histogram is a whole number of bins and {bins!r} is not one · type a count of "
            "one or more, or clear the box to let the engine choose"
        )
    return int(counted)


def _number(box: Any) -> float | None:
    """One box as a number, or ``None`` when it is empty."""
    if box is None or not str(box).strip():
        return None
    try:
        return float(box)
    except (TypeError, ValueError):
        raise ValueError(
            f"a binning box holds a number and {box!r} is not one · clear the box to let the "
            "engine choose the binning, or type a number"
        ) from None


def _pair(low: Any, high: Any) -> tuple[float, float]:
    """The two ends a drag covered, low first: a drag right to left covers the same range."""
    return (float(low), float(high)) if float(low) <= float(high) else (float(high), float(low))


def _no_region(name: Any, taken: Sequence[str]) -> str:
    """What a rename or a removal says of a name no band and no shape is called.

    A region is a band of one axis or a shape of two, and the list a reader reads names them all;
    so the refusal names the ones that are there rather than the ones of one kind of them.
    """
    return (
        f"no region or shape called {name!r} is marked; the ones marked are "
        f"{', '.join(repr(one) for one in taken) or 'none yet'}"
    )


def _alike(one: MarkedShape, corners: tuple[tuple[float, float], tuple[float, float]]) -> bool:
    """Whether a shape is this rectangle: the same kind, the same edges, the same two columns.

    One drag is one rectangle, whichever way round a face reports it: the pad sends the box its
    bar acts on and the shapes it drew, and a rectangle already marked at the box's own edges is
    that rectangle and not a second one laid over it.
    """
    return one.kind == _shapes.RECTANGLE and one.x == corners[0] and one.y == corners[1]


def _covered(regions: tuple[MarkedRegion, ...] | None, low: float,
             high: float) -> MarkedRegion | None:  # fmt: skip
    """The region that now covers a drag, which is the one a face draws chosen."""
    for one in regions or ():
        if one.low <= min(low, high) and max(low, high) <= one.high:
            return one
    return None


def _chart_kind(option: str) -> ChartKind:
    """``option`` as the chart it was checked to be.

    Every chart in this package comes from :data:`~.charts.CHARTS`, whose options are ROOT's
    own words, so an option that has been found there is one of :data:`~.plotdata.ChartKind` -
    which is a run of string literals and nothing a reader can test for at a call site.
    """
    return cast("ChartKind", option)


def _spline_counts(drawn: tuple[Any, Any, Any] | None, order: int,
                   spans: tuple[tuple[float, float], ...]) -> tuple[int, int]:  # fmt: skip
    """The count the bins ask for and how many of them there are, for one drawn picture.

    The fewest knots and no bins at all for a picture that is not drawn, or one drawn in fewer
    bins than a spline has knots: there is nothing to search among, and the fit that follows is
    the refusal its own sentence says.
    """
    if drawn is None:
        return (_splines.LEAST, 0)
    edges, values, occupied = drawn
    centres, counts, _ = _splines.counted_bins(edges, values,
                                              (float(edges[0]), float(edges[-1])),
                                              spans or None, occupied)  # fmt: skip
    if len(counts) < _splines.LEAST:
        return (_splines.LEAST, len(counts))
    return (int(_splines.found(centres, counts, np.sqrt(counts), order, spans or None)),
            len(counts))


def _between(one: _fits.Estimate) -> str:
    """The gap a row is about, named as the result card names it."""
    return between(one.low, one.high)


def _estimated(one: _fits.Estimate) -> str:
    """What that gap holds, what the background says is in it, and what is left, with errors."""
    return estimate(one.observed, one.background, one.background_error, one.signal,
                    one.signal_error)  # fmt: skip


def _curved(tried: _fits.Attempt, span: tuple[float, float],
            spans: tuple[tuple[float, float], ...]) -> Curve:  # fmt: skip
    """The kept curve: the fit over the range it was made in, and a spline's knots marked on it.

    A face draws the knots of a spline as ROOT's ``P`` option draws them - small open circles -
    so that a reader sees how many places the curve was free to bend and where they stand, which
    is what says whether the line through their bins is the gentle one they meant. The stretch of
    axis the curve covers is the tile's own answer (:func:`~. _splines.drawn_span`): a spline's
    outermost knots, and a formula's range.
    """
    made = curve_of(tried.function, _splines.drawn_span(tried, span), tried.formula, spans)
    knots = None if tried.curve is None else tried.curve.knots
    return made if knots is None else replace(made, knots=knots)


def _fit_boxed(tried: _fits.Attempt) -> tuple[tuple[str, str], ...]:
    """The statistics box's rows: the fit's own, and a spline's counts instead of its knots.

    The rows are the result card's own - :meth:`~._fits.Attempt.rows` - because the picture
    and the card have to say the same word for the same number: ``Mean (p1)`` in both, and
    not a box reading ``p1`` under a card reading ``Mean``. The box is ROOT's own - ``gStyle->
    SetOptFit`` adds the figures to it - and a spline's forty knot heights in it would be a
    wall of numbers where three belong, so ``Knots 39`` says how many there are and the card
    under the tiles lists them with their errors.
    """
    if tried.spline:
        return _splines.boxed(tried)
    return tried.rows()


def _headlined(tried: _fits.Attempt,
               summary: dict[str, float]) -> tuple[tuple[str, str], ...]:  # fmt: skip
    """The three numbers a peak study exists to produce, under the result card's names.

    Where the peak stands, how wide it is and how many entries it holds are what a reader looks
    for before anything else, so the statistics box carries them in the colour a fit's rows are
    painted in - and in the card's own words, ``Mean (p1)`` and "Entries in the peak", because a
    second spelling of one number on one picture reads as a second fit. A function that is not a
    peak has no such three numbers and answers with nothing.
    """
    labels = tried.labels()
    keys = [one.name for one in tried.parameters[1:3]] if tried.peak else []
    return tuple((labels.get(one, one), number(summary[one]))
                 for one in (*keys, ENTRIES) if one in summary)  # fmt: skip


def _surface_boxed(tried: _surfaces.Tile) -> tuple[tuple[str, str], ...]:
    """The statistics box's rows for a two-variable fit: its parameters, and the fit's quality.

    The box is ROOT's own - ``gStyle->SetOptFit`` puts the fit's numbers there, which for a
    two-variable fit is the Gaussian's five and the plane's three - and the card under the tiles
    is the same numbers each beside the error the fit put on it, which is what two studies are
    compared by. The figures of merit are read off :func:`_surfaces.summary` exactly as the card
    reads them, so that a reader comparing the box with the card is comparing one number with
    itself: ``chi2/ndf`` is the chi-square over the degrees of freedom on both, as it is on one
    axis, and the two numbers it is made of are the fit's own elsewhere.
    """
    figures = _surfaces.summary(tried)
    return tuple([(one.name, number(one.value)) for one in tried.parameters]
                 + [(name, number(figures[name]))
                    for name in ("chi2/ndf", "prob") if name in figures])  # fmt: skip


def _fit_of(expression: str, edges: Any, values: Any, span: tuple[float, float],
            spans: tuple[tuple[float, float], ...] | None, model: str,
            occupied: tuple[float, float] | None) -> Callable[[], _fits.Attempt]:  # fmt: skip
    """One one-variable tile's fit, as a callable a job may take a step of.

    The bins are handed in rather than drawn by each tile, because nine tiles fitted to nine
    copies of one binning would be the same histogram counted nine times - and a step of a job is
    a fit of bins that exist, never a read of the tree.
    """
    return lambda: _fits.attempt(expression, edges, values, span, spans, model, occupied)


def _surface_of(expression: str, cells: Cells, box: Any, marked: tuple[MarkedShape, ...],
                model: str) -> Callable[[], _surfaces.Tile]:  # fmt: skip
    """One two-variable tile's fit, as a callable a job may take a step of."""
    return lambda: _surfaces.attempt(expression, cells, box, marked, model)


def _tile_called(model: str) -> str:
    """The plain name a tile of ``model`` carries, worked out as the fitter's own name for it.

    A tile still to be fitted needs the name it will have, because the panel shows it while it
    is pending and must not rename it when it arrives: a formula a reader typed is named after
    its first term, as :func:`._fits.attempt` names the tile it fits.
    """
    terms = functions.terms_of(model)
    return terms[0][0].plain if terms else str(model)


def _drawn_box(drawn: Any, axes: int) -> tuple[tuple[str, str], ...]:
    """A picture's statistics box read off the histogram the draw filled, and nothing read again.

    ``GetEntries``, ``GetMean`` and ``GetStdDev`` are where ROOT's own box reads, and the draw has
    already been over every entry: this costs nothing, where reading the columns back costs a copy
    of the tree on a picture whose values the budget would not hold. The rows are named as
    :func:`~._values.stats_rows` names them - ``Mean`` for the one axis of a distribution, and
    ``Mean x``, ``Mean y`` for a picture of two.
    """
    rows = [("Entries", count(int(drawn.entries)))]
    for at in range(axes):
        rows.append((_axis("Mean", at, axes), number(drawn.mean(at))))
    for at in range(axes):
        rows.append((_axis("Std Dev", at, axes), number(drawn.std(at))))
    return tuple(rows)


def _axis(label: str, at: int, axes: int) -> str:
    """One box row's name: the axis is named only when there is more than one of them."""
    return f"{label} {AXIS_NAMES[at]}" if axes > 1 else label


def _kept_drawings(tried: _surfaces.Tile) -> tuple[Surface, Pulls]:
    """The contours and the pull map a kept fit leaves, as the picture of its cells carries them.

    ``pulls`` is where a picture's residuals live - on one axis, the strip under the pad - and a
    two-variable fit's are the same thing one dimension further out: ``value`` is a cell per
    column and per row and ``x`` is the columns' centres, so a face that draws a strip of one
    number per bin draws this one over the picture. A cell the fit was not made to is ``nan``,
    which is how a face leaves it out rather than drawing a pull of nothing.
    """
    surface, found = tried.surface, tried.pulls
    assert surface is not None and found is not None  # an answer with numbers is drawn from
    return (
        replace(surface, preview=False),
        Pulls(x=(found.x_edges[:-1] + found.x_edges[1:]) / 2, value=found.values,
              fitted=np.isfinite(found.values)),
    )  # fmt: skip


def model_of(model: str) -> str:
    """The ROOT formula a menu's plain words stand for, or the text itself when it is one.

    The peak menu says "Gaussian + exponential" and the macro says ``gaus(0)+expo(3)``; the
    side-band menu says "Exponential" for ``expo``. A user who types a formula instead of
    choosing a menu entry gets what they typed, which is how a model the menus do not offer is
    still reachable. The explorer's table is read as well, so that the words above a tile name a
    function a caller may ask *Fit* for as they stand: "Line" is ``pol1`` and "Breit-Wigner" is
    a Breit-Wigner standing on the line a peak stands on unless a reader says otherwise.
    """
    text = str(model).strip()
    known = dict(MODELS) | dict(BACKGROUNDS)
    if text in known:
        return known[text]
    # Only a plain name is looked up in the table: ROOT's own spellings are formulas already,
    # and ``gaus`` is a Gaussian on nothing while the tile beside it is a Gaussian on a line.
    shape = next((one for one in (*functions.FUNCTIONS, functions.SPLINE) if one.plain == text),
                 None)  # fmt: skip
    return text if shape is None else functions.formula(shape)


@dataclass(frozen=True)
class CutCheck:
    """The answer to a cut being tried: whether it reads, and if so what it keeps."""

    ok: bool
    passed: int = 0
    total: int = 0
    message: str = ""

    @property
    def fraction(self) -> float:
        """The share of entries kept, zero of an empty tree."""
        return self.passed / self.total if self.total else 0.0


@dataclass(frozen=True)
class Marks:
    """What the regions marked on a picture come to, in the things a face reads out.

    ``count`` is how many regions the picture answers for - the bands of every marked column and
    the shapes drawn on it or carried over - ``entries`` the exact number of entries their cut
    passes, and ``cut`` the line of ROOT they stand for. Those three are one reading and not
    three, because a line under a pad that said two regions over a count of one would be a line no
    reader could trust: they are computed together, from the values the picture has already read.

    ``declared`` names the polygons among them, because a polygon's term is a name and a line of
    ROOT that says ``cutg1`` means nothing until something has declared the ``TCutG`` of that name -
    which the macro this window writes does, and the line has to be able to say so.
    """

    count: int
    entries: int
    cut: str
    declared: tuple[str, ...] = ()


@dataclass(frozen=True)
class CutRow:
    """One kept cut as the list shows it: the cut flow in place.

    ``passed`` is what is left after this cut and every enabled cut above it; ``kept`` is
    ``passed`` over what the cut was given (the enabled cuts above it), ``of_total`` over the
    tree's entries. A switched-off cut keeps its place and reports what it *would* keep.
    """

    name: str
    expression: str
    enabled: bool
    passed: int
    kept: float
    of_total: float


@dataclass(frozen=True)
class StudyResult:
    """A study's answer: a title, rows of ``(name, value)`` already formatted for reading,
    the plot it is drawn on, and - for a comparison - one small plot per branch."""

    kind: Literal["fit", "sideband", "subtract", "compare", "none"]
    title: str = ""
    rows: tuple[tuple[str, str], ...] = ()
    plot: PlotData | None = None
    panels: tuple[PlotData, ...] = ()
    message: str = ""
    #: The two-variable fit a kept fit is, when it is one: the contours, the pull map and the
    #: figures that are drawn over the cells of the picture itself. ``None`` for every study of
    #: one axis, whose curve and whose pulls have a study plot of their own. A fit of two axes
    #: keeps nothing of the kind: its picture is the picture, and a second pad of the same cells
    #: would be the same cells twice.
    surface_fit: _surfaces.Tile | None = None
    #: A fit's answer as named numbers and not as text - every parameter under ROOT's own name
    #: for it, ``p0`` first and a sum numbered as ROOT numbers it, then the figures of merit,
    #: then a peak's area in the note's own words, "Entries in the peak" - for a caller that
    #: has to compute with it or check it. The rows are the same numbers spelled for a reader.
    summary: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class _Over:
    """What a study leaves drawn over the bars: its curves, its bands, its notes, its pulls.

    The study's own plot is a picture made when the study was made; what the pad shows
    afterwards is *this* expression's picture with these four things over it, because a curve
    that belongs to ``mass`` must not be drawn over ``pt`` and a band of the study's window must
    not vanish when a cut is typed.
    """

    curves: tuple[Curve, ...] = ()
    bands: tuple[Band, ...] = ()
    notes: tuple[tuple[str, str], ...] = ()
    pulls: Pulls | None = None


@dataclass(frozen=True)
class RowsPage:
    """A page of the entries that pass, as text cells, and where it sits."""

    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    start: int
    passing: int


class _Aimed(NamedTuple):
    """Which entries a page shows, how many of them pass, and how those rows are to be read.

    ``numbers`` is the entry numbers of the page and nothing when the page is a stretch of the
    tree's own; ``selected`` says the rows are read with the live selection applied to them,
    which is what a page under a cut over a collection needs, because the elements that cut
    keeps of an entry are what the table shows of it; and ``whole`` is the engine's own page of
    the whole table, which a selection no number of the tree can describe still gets.
    """

    numbers: Any = None
    passing: int = 0
    whole: bool = False
    selected: bool = False


class Box(NamedTuple):
    """A rectangle dragged on a picture of two expressions: the ends of each axis, low first.

    It is a selection and not a cut until *Cut to this box* is pressed, exactly as a dragged
    range is, and it is a state of its own rather than two ranges in a list: a rectangle has
    two axes and a range has one, and a face asks for whichever of the two a drag made.
    """

    x_low: float
    x_high: float
    y_low: float
    y_high: float

    @property
    def across(self) -> tuple[float, float]:
        """The horizontal ends of the rectangle, low first."""
        return self.x_low, self.x_high

    @property
    def up(self) -> tuple[float, float]:
        """The vertical ends of the rectangle, low first."""
        return self.y_low, self.y_high


@dataclass(frozen=True)
class _Snapshot:
    """Everything one undoable gesture can change, kept as plain data.

    The session is JSON rather than a viewer's own objects because it is what a saved session
    is: a state that came back through a file has been checked to be a state at all. The
    session holds the chart, so a chart chosen and a chart undone go the same way as a cut.
    """

    current: str | None = None
    session: str = ""
    scratch: str = ""
    expression: str = ""
    bins: int | None = None
    low: float | None = None
    high: float | None = None
    log_y: bool = False
    selection: tuple[float, float] | None = None
    boxed: str = ""
    across_up: tuple[float, float] | None = None


@dataclass
class Workbench:
    """The open files, the current tree's viewer, and every gesture the window offers."""

    explorer: Explorer = field(default_factory=Explorer)
    listeners: list[Callable[[Topic], None]] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    #: The viewers made so far, by tree key: switching back to a tree keeps its cuts and its
    #: steps, which is what makes a comparison between two samples possible at all.
    _viewers: dict[str, Any] = field(default_factory=dict)
    #: The key of the tree the window is showing, ``None`` before one is chosen.
    _current: str | None = None
    _expression: str = ""
    _bins: int | None = None
    _low: float | None = None
    _high: float | None = None
    _log_y: bool = False
    _selection: tuple[float, float] | None = None
    #: The name of the rectangle a drag is selecting on a picture of two expressions, until a
    #: button spends it. The rectangle itself is a region like any other and is kept with the
    #: session; this is only which of them the plot's own bar is acting on, so that *Keep only
    #: this*, *Zoom* and *Clear* can spend it and undo can put it back.
    _boxed: str = ""
    #: The vertical ends a zoom or a box gave, when they are not the draw's own: one axis's
    #: binning boxes cannot say how far up the second axis of a picture of two runs.
    _across_up: tuple[float, float] | None = None
    #: The ends each expression was ranged between, by tree and expression, and each branch's
    #: sparkline by tree and branch: a paint must not read the tree to work out where to draw.
    _spans: dict[tuple[str, str], tuple[float, float]] = field(default_factory=dict)
    _sparklines: dict[tuple[str, str], np.ndarray[Any, Any] | None] = field(
        default_factory=dict
    )
    #: A histogram or a graph opened from the Files panel, shown as it was stored.
    _shown: PlotData | None = None
    #: The bars of the plot as last drawn, with the state they were drawn from: the region line's
    #: count is summed from them, so that the count follows a dragged edge off values the picture
    #: has already read instead of asking the tree again on every movement of the mouse.
    #: The bars a paint left, with the state they were drawn from and the histogram they were
    #: read off: a face asks for the picture at each tenth of a job, and a picture under a cut is
    #: a pass over the tree - so what was drawn for this state is what is handed back.
    _paint: tuple[tuple[Any, ...], tuple[Any, ...], Any] | None = None
    #: The last study, and the expression it was made on: its curve and its bands belong to
    #: that expression and vanish when another one is drawn.
    _study: StudyResult | None = None
    _overlaid: str = ""
    #: The picture's expressions as the last read left them, by (expressions, live cut): a region's
    #: count and a shape's, the amber overlay and the margins are all answered from here, so that
    #: nothing that follows the mouse is a pass over the file.
    _held: Columns = field(default_factory=Columns)
    #: The values and the masks every gesture is answered from: an expression read once for the
    #: session with no cut on it, a cut kept as a mask over the entries, and all of it inside
    #: :attr:`budget` bytes. A picture, its statistics, each cut's row, a region's count, the
    #: margins and the amber overlay are counted over these and read the tree only when a branch
    #: nobody has plotted yet is asked for.
    _keep: Held = field(default_factory=Held)
    #: How the entries inside a region are scaled when they are drawn over another expression:
    #: ``entries`` as they are, ``area`` to the area of everything shown so that two can be read
    #: against each other. A way of looking, and not part of what a session did.
    _overlay_scale: str = "entries"
    #: The model and the range of the fit that is kept, so that a cut typed beside it fits it
    #: again: a fit is a fit to what is shown, and what is shown is what the cuts leave.
    _last_fit: tuple[str, tuple[float, float], Any] | None = None
    #: How many knots a fitted spline has, when the reader chose the number: ``None`` asks the
    #: data again, which is where the slider starts. The count found from the data is kept beside
    #: it with the picture it was found on, because finding it is a search - one linear solve per
    #: knot count - and a picture that has not moved asks the same question.
    _spline_count: int | None = None
    _spline_order: int = _splines.CUBIC
    _spline_found: tuple[tuple[Any, ...], int, int] | None = None
    _undo: list[_Snapshot] = field(default_factory=list)
    _redo: list[_Snapshot] = field(default_factory=list)
    #: The job in hand: the one thing that writes into this workbench at a time. A second job
    #: started while this one is unfinished is refused in a sentence naming it, which is the rule
    #: the window's worker lives by - it runs one job, a step at a time, and starts the next when
    #: this one is done or has been cancelled. The handle on it is weak, and it is kept beside the
    #: moment the job found: a job holds the workbench it writes into, so a strong reference here
    #: would be a pair only the collector could break, and a window dropped with a job in hand
    #: would keep its file open until it did. A job nobody holds any more is a job nobody can
    #: step again, and it is put back from that moment as a cancel would have put it back.
    _job: tuple[weakref.ref[Job], Frozen] | None = field(
        default=None, repr=False, compare=False
    )
    #: How many of a job's steps are running right now: one, while a listener's own verb is being
    #: answered inside it. The rule is one job at a time *between* steps.
    _stepping: int = field(default=0, repr=False, compare=False)
    #: The explorer's tiles as the last explore left them, which is what a panel draws once the
    #: job that fitted them is over; while one is fitting them, ``tiles`` is the job's own answer.
    _tiles: tuple[Any, ...] = field(default=(), repr=False, compare=False)
    #: The picture a read is filling, a chunk of entries at a time, while the job that asked for
    #: it runs: what :attr:`plot_data` is answered from between two steps, and what the last step
    #: paints. Nothing when no picture is being read, which is every moment no job is in flight.
    _painting: Any = field(default=None, repr=False, compare=False)
    #: The page of rows just read, with the state it was read under: a table asked for the same
    #: page again - the footer's own redraw, a second look at the top of a list - is answered by a
    #: lookup, because a page is eighty-one baskets and not a stretch of the file to read twice.
    _page_kept: tuple[tuple[Any, ...], RowsPage] | None = field(
        default=None, repr=False, compare=False
    )
    #: The outline behind a picture a job is painting, a slice of entries at a time: a cut shows
    #: what it removed by the shape behind the bars, and that shape is a second sweep of the same
    #: values on the axes the bars booked. Nothing when no picture is being painted.
    _outline: Any = field(default=None, repr=False, compare=False)
    #: The outline last drawn, with the expression and the axis it was drawn for: filling one is a
    #: pass over the whole column, and a face asks for the same outline at every tenth of a job.
    _before_kept: tuple[tuple[Any, ...], Any] | None = field(
        default=None, repr=False, compare=False
    )

    @property
    def budget(self) -> int:
        """The bytes of values and masks this session may hold at once, a gibibyte to begin with.

        A window is one session over one file, so what it may keep is a property of the window and
        not of the module: a reader with a smaller machine sets it before opening the file, and
        what does not fit is not kept and is read again instead.
        """
        return self._keep.budget

    @budget.setter
    def budget(self, size: Any) -> None:
        self._keep.budget = int(size)

    @property
    def cache_bytes(self) -> int:
        """Bytes currently held in the session's column and mask cache."""
        return self._keep.bytes

    def clear_cache(self) -> None:
        """Release all cached columns and masks to reclaim memory on large files."""
        self._keep.forget()
        self._paint = None
        self._before_kept = None
        self._page_kept = None
        self._notify("status")

    # -- files -----------------------------------------------------------------------------

    def open(self, path: Any) -> Item | None:
        """Open a file and show the tree it holds: its only one, however deep in a folder it
        sits, or the largest of several with a sentence naming the others.

        A file of several trees used to leave none current and an empty pad, which asked a
        newcomer to choose a name they had not seen yet. The largest is chosen because that is
        the tree a file is usually about, and the sentence saying so hands the choice back with
        the others named, so a reader can see that there was a choice to make.
        """
        return self.opening(path).run()

    def opening(self, path: Any) -> Making[Item | None]:
        """The same open as a job: the file read, then the tree it holds made current.

        One step, and not one per folder: a file's key list is one call in the explorer - its
        header and its directories are read together - so there is no level of it to stop
        between. A cancel lands before that step or not at all, which is why there is no
        half-opened file to close.
        """
        return self._starting(
            Making(f"Opening {pathlib.Path(str(path)).name}", bench=self,
                   make=lambda: self._opened(path), expressions=reads_nothing,
                   detail=str(path))
        )

    def _opened(self, path: Any) -> Item | None:
        """The open itself: refused in a sentence, or the file's item with its tree current."""
        try:
            item = self.explorer.open(path)
        except _MISTAKES as why:
            self._say(_sentence(why))
            return None
        search = self.explorer.trees(item.key)
        chosen = self._choose(search.keys()[0]) if search.trees else self._first_stored(item.key)
        for said in _tree_news(search):
            self._say(said)
        self._notify("files", "status", *chosen)
        return item

    def _first_stored(self, file_key: str) -> tuple[Topic, ...]:
        """Auto-display the first stored histogram or graph when a file has no tree."""
        for child in self.explorer.children(file_key):
            if child.kind in ("histogram", "graph"):
                self._stored(child)
                return ("plot",)
        return ()

    def open_demo(self, folder: Any) -> Item | None:
        """Write the demo file (a peak on a falling background in ``m``, with ``pt``, ``eta``,
        ``nj``) into ``folder``, open it and make its tree current - the welcome page's
        *Open the demo file*.

        The demo file is written from nought, so it is refused when it is one of the files this
        window already has open: a reader who opened ``demo.root`` itself to look at it would
        otherwise have it emptied and written over by this gesture.
        """
        try:
            refuse_to_write_over(
                pathlib.Path(str(folder)) / DEMO_FILE, self.explorer.paths(), "the demo file"
            )
            path = write_demo(folder)
        except _MISTAKES as why:
            self._say(_sentence(why, "written"))
            return None
        return self.open(path)

    def close_file(self, key: str | None = None) -> str | None:
        """Close the file the key belongs to - the current one when none is named - and forget
        the viewers over its trees: the cuts and the steps belong to the file they were made on,
        and a file that is no longer open has none. The closed file's key, or ``None``.
        """
        target = self._current if key is None else str(key)
        if target is None:
            self._refused(NO_FILE)
            return None
        try:
            self.explorer.close(target)
        except _MISTAKES as why:
            self._refused(str(why))
            return None
        file_key = target.partition(":")[0]
        self._forget_file(file_key)
        self._notify("files", "plot", "cuts", "rows", "status", "macro", "steps", "history")
        return file_key

    def close_files(self) -> tuple[str, ...]:
        """Close every file this workbench has open: what a window closing leaves behind.

        A window is not one file. A reader who opened two of them to compare them has both
        listed, both read and both held - a reader over the file, the viewers over its trees and
        the values kept for them - and closing only the current one leaves the other's handle
        open for as long as the window object lives. A handle nobody closes is closed by the
        garbage collector's finaliser instead: a ``ResourceWarning`` in whatever was running when
        the collection answered, and on a file held in a cycle, no close at all until that cycle
        is collected. So every file is shut by name here, and what referred to it is let go of
        with it, so that a closed workbench holds no file and nothing in it can read one. The
        keys closed, in the order they were opened.
        """
        closed = tuple(root.key.partition(":")[0] for root in self.explorer.roots())
        for key in closed:
            self.explorer.close(key)
            self._forget_file(key)
        if closed:
            self._notify("files", "plot", "cuts", "rows", "status", "macro", "steps", "history")
        return closed

    def _forget_file(self, file_key: str) -> None:
        """Drop what was held for one closed file: its values, viewers, plot and history."""
        for held in [one for one in self._viewers if one.partition(":")[0] == file_key]:
            self._release(held)
            del self._viewers[held]
        if self._current is not None and self._current.partition(":")[0] == file_key:
            self._current = None
            self._forget_view()
        self._undo.clear()
        self._redo.clear()

    def activate(self, key: str) -> None:
        """A click in the Files panel: a tree becomes current; a branch makes its tree current
        and is plotted; a histogram or a graph is shown as it is stored."""
        try:
            item = self.explorer.item(key)
            self._activated(item)
        except _MISTAKES as why:
            self._refused(str(why))
            return
        self._notify("plot", "cuts", "rows", "status", "macro", "steps", "history")

    def _activated(self, item: Item) -> None:
        """What one click does, refused in a sentence when the item is nothing to draw."""
        if item.kind == "tree":
            self._choose(item.key)
        elif item.kind == "branch":
            self._chosen_branch(item)
        elif item.kind in ("histogram", "graph"):
            self._stored(item)
        elif item.kind == "object":
            self._say(
                f"{item.name} is a {item.detail.split(' · ')[0]} · this window draws branches, "
                "histograms and graphs, and nothing else a file holds"
            )

    def _chosen_branch(self, item: Item) -> None:
        """A branch click: its tree becomes current, and the column is drawn.

        A branch that is not a column of numbers - an object ROOT wrote whole, a split object, a
        column of words - is answered in the file's own terms rather than by handing its name to
        the expression parser: the name is a name, and what is wrong with it is what it holds.
        """
        self._choose(item.key.rpartition("/")[0])
        if item.plottable:
            self._show(item.name)
            return
        self._say(self.explorer.cannot_draw(item.key))

    @property
    def current(self) -> str | None:
        """The key of the current tree, ``None`` before one is chosen."""
        return self._current

    @property
    def expression(self) -> str:
        """The expression the plot is showing, empty before one is drawn - what the window's
        expression box reads back, so that an undo shows the expression it went back to."""
        return self._expression

    @property
    def binning(self) -> tuple[int | None, float | None, float | None]:
        """The binning the plot was asked for: bins, low and high, ``None`` where the engine
        chooses. A zoom writes all three, and the boxes beside the plot have to say so."""
        return self._bins, self._low, self._high

    @property
    def log_y(self) -> bool:
        """Whether the vertical axis is on a log scale: the two places that set it - the
        window's menu and the plot's own box - read the one state."""
        return self._log_y

    @property
    def study(self) -> StudyResult | None:
        """The last study made, ``None`` before one is and once another expression is drawn:
        a study's curve belongs to the expression it was fitted on."""
        return self._study

    @property
    def viewer(self) -> Any:
        """The current tree's ``TTreeViewer``, ``None`` before one is chosen."""
        return None if self._current is None else self._viewer(self._current)

    def _viewer(self, key: str) -> Any:
        """The viewer over one tree, made on first use so that opening a file reads no data.

        The session names its tree the way a ROOT macro and a reopened file name it - by its
        path inside the file, ``Btree/DecayTree`` and not ``DecayTree`` - because that path is
        what ``TFile::Get`` takes and what the file's own lookup walks, and a tree in a folder
        is found by nothing else.
        """
        if key not in self._viewers:
            viewer = TTreeViewer(self.explorer.tree(key))
            viewer.session.tree = key.partition(":")[2]
            self._viewers[key] = viewer
        return self._viewers[key]

    def completions(self, prefix: str) -> list[str]:
        """Branch names and ``TMath::`` functions starting with ``prefix``, for the
        expression and cut boxes."""
        viewer = self.viewer
        names = [one.name for one in viewer.columns()] if viewer is not None else []
        names.extend(f"TMath::{one}" for one in TMATH)
        return sorted({one for one in names if one.startswith(str(prefix))})

    # -- the plot --------------------------------------------------------------------------

    @property
    def plot_data(self) -> PlotData:
        """What the plot shows now."""
        if self._shown is not None:
            return self._shown
        if self._current is None:
            return PlotData(message=NO_FILE)
        if not self._expression:
            return PlotData(message=NO_EXPRESSION)
        return self._pictured()

    def _pictured(self) -> PlotData:
        """The plotted expression under the live selection, as the face paints it."""
        return self._picture(self._chosen_chart())

    def reading(self, expressions: Sequence[str] | None = None,
                chunk: int = SLICE) -> Reading:  # fmt: skip
        """A read of what the plot is drawn from, a chunk of entries at a time.

        This is the hook a face's worker thread drives: :meth:`Reading.step` reads the next chunk
        and nothing else in the workbench reads the tree, so a worker may step it while the
        window draws :attr:`plot_data` - the picture of the entries read so far - and
        :meth:`Reading.cancel` stops it the moment a gesture makes the rest pointless. The
        expressions are the plot's axes and the branches the live selection reads, because a
        picture is not complete without the mask its cut is answered by; pass others to read
        them instead. The threading rule is one line: a reading and everything it writes belong
        to the thread that steps it, so one thread at a time touches this workbench - the
        window's thread paints between steps, and never while a step is running.
        """
        viewer = self.viewer
        if viewer is None:
            raise UnsupportedFeatureError(NO_FILE)
        names = list(self.axes if expressions is None else expressions)
        return Reading(viewer, [*names, *self._cut_branches()], self._keep, int(chunk))

    def _chunked(self, expressions: Sequence[str]) -> Reading:
        """A reading of exactly these expressions, and of nothing else a gesture might need.

        :meth:`reading` is what the window's worker drives and it adds the branches the live
        selection reads, because a picture is not finished without the mask its cut is answered
        by. A job that has already named everything it reads - the plot's axes and those branches,
        or nothing at all - asks for that list and no other, so that a page of rows or a write is
        not held up by a read it will never use.
        """
        viewer = self.viewer
        if viewer is None:
            raise UnsupportedFeatureError(NO_FILE)
        return Reading(viewer, list(expressions), self._keep)

    def _painting_for(self) -> _kept.Painting | None:
        """The picture this read is filling, a chunk of entries at a time, or nothing.

        A distribution and nothing else: a picture of two expressions is binned into cells whose
        ranges are read from whole columns, which is a different picture and a different read.
        Nothing either when the values cannot be binned the way the engine bins them, or when the
        live selection's answer is not held - a picture under a cut nobody has counted yet is the
        engine's own draw, in its own words, which is what it always was.
        """
        viewer = self.viewer
        if viewer is None or not self._expression or len(axes_of(self._expression)) != 1:
            return None
        if self._keep.column(viewer, self._expression) is not None:
            # The values are kept, or partly: the picture of them is one draw of what is there,
            # and a painting would have to be given everything already read before it could be
            # the same picture - which is the draw itself, and not a saving.
            return None
        texts = self._live_texts()
        passing = self._keep.passing_held(viewer, texts) if texts else None
        if texts and passing is None:
            return None
        try:
            return _kept.Painting(viewer, self._keep, self._expression, passing,
                                  bins=self._booking(), selection=self._live_cut())
        except _MISTAKES:
            return None

    def _booking(self) -> Any:
        """The binning the boxes gave a distribution: a count, or a count and its two ends.

        One rule for the engine's draw and for the picture a read fills, because the two have to
        book the same axis to be the same picture: the boxes' ends when both are there, and their
        count alone when they are not.
        """
        if self._low is None or self._bins is None:
            return self._bins
        return (self._bins, self._low, self._high)

    def _needs_stream(self) -> bool:
        """Whether the read abandoned caching (e.g. a multi-GB column) and should stream."""
        return self._painting is not None and self._painting.abandoned

    def _streaming_wanted(self, start: int = 0) -> _kept.Sweeping:
        """Bounded-RAM progressive sweep continuing an abandoned read from ``start``."""
        viewer = self.viewer
        cut = self._live_cut() or None
        painting = self._painting
        assert painting is not None
        painting.abandoned = False
        return _kept.Sweeping(
            viewer, self._keep, painting, cut, chunk=self._slice(), start=start,
        )

    def _painting_wanted(self) -> _kept.Sweeping | None:
        """The picture the next step is fitted to, as slices of work, or nothing when it is up.

        The one picture no read can fill is the picture under a cut that answers per *element*:
        the read keeps values per entry and the cut keeps some of an entry's elements, so no mask
        of the entries says what the bars are made of and the whole picture is one engine draw of
        the tree - nineteen seconds of one step on the file the design note measures, with
        nothing to show until it was over. Painted a slice of entries at a time it is the same
        picture, arrived at bar by bar, and the fills it is made of are the values already kept
        when the cut has just been counted, so it reads nothing at all.

        Nothing when the bars for this exact state are already painted, when no cut is live (a
        draw of a whole column is the read's own and nothing here shortens it), and when the
        picture is a scatter, is scaled to a sum of one, or weighs its entries - three things a
        fill of weight one does not stand for.
        """
        viewer = self.viewer
        if viewer is None or not self._wanted_here():
            return None
        try:
            painting = _kept.Painting(viewer, self._keep, self._expression, None,
                                      bins=self._booking(), selection=self._live_cut())
            return _kept.Sweeping(viewer, self._keep, painting, self._live_cut(),
                                  chunk=self._slice())  # fmt: skip
        except _MISTAKES:
            return None

    def _wanted_here(self) -> bool:
        """Whether a picture is to be painted here at all, before how it would be painted.

        A distribution of one expression, with a selection live, whose bars for this exact state
        are not on the pad yet and are not being filled by a read: those four are the whole of
        it, and each is a reason the next step has nothing to paint.
        """
        viewer = self.viewer
        if viewer is None or not self._expression or len(axes_of(self._expression)) != 1:
            return False
        if self._painting is not None and not self._painting.abandoned:
            return False  # a read is filling this very picture, and what it has is what is shown
        if self._paint is not None and self._paint[0] == self._paint_state():
            return False  # the bars for this state are on the pad already
        return bool(self._live_texts()) and bool(numeric(viewer))

    def _slice(self) -> int:
        """How many entries one slice of work covers: one chunk of a read, and one of a sweep.

        A test drives a tree of four hundred entries and wants steps to count between, so the
        slice is a method of the workbench and not a constant read where it is used - the same
        seam ``_chunked`` is, and for the same reason.
        """
        return SLICE

    def _painting_steps(self) -> Iterator[Any]:
        """Paint the picture the next step is made against, a slice of entries a step.

        Nothing at all when the picture is already up: the tiles of an explore are fitted to bars
        that are on the pad, and a step with nothing to paint yields nothing and costs nothing.
        A selection the fill cannot honour - one that weighs each entry by its own value, or two
        expressions of different shapes - gives up the picture here rather than raising at a
        face, and the bars are then the engine's own draw, in its own time.

        The outline behind the bars is the same column with no selection at all, binned on the
        axes the bars booked - so it cannot be filled beside them, because those axes are only
        known once the bars are booked. It is a second sweep of the same values, a slice a step,
        which reads nothing and bins a slice: a quarter of a second a step on seventy-two million
        entries, where filling it in one go is four seconds of a face showing nothing.
        """
        sweep = self._painting_wanted()
        if sweep is None:
            return
        self._painting = sweep.painting
        try:
            while sweep.step():
                yield sweep
        except _MISTAKES:
            sweep.painting.abandoned = True
            self._painting, self._paint, self._outline = None, None, None
            return
        yield from self._outline_steps()
        # The bars this state is painted with, kept now that they are all of them: a face that
        # asks for the picture after the job is over is answered by a lookup and not by a draw.
        drawn = sweep.painting.histogram()
        bars = self._bars_of(drawn)
        self._paint = (self._paint_state(), bars, drawn)

    def _outline_steps(self) -> Iterator[Any]:
        """Paint the outline behind the picture on the pad, a slice of entries a step.

        Nothing when there is no picture being painted or no cut to show behind it. The outline
        is the same column with no selection at all, binned on the axes the bars booked - and it
        cannot be filled beside them, because those axes exist only once the bars are booked: so
        it is a second sweep of the same values, a slice at a time, which reads nothing when the
        values are kept and fills a slice where filling it whole is seconds of a face showing
        nothing at all.
        """
        painting = self._painting
        if painting is None or painting.abandoned:
            return
        drawn = painting.histogram()
        outline = self._outline_wanted(painting, drawn)
        if outline is None:
            return
        self._outline = outline.painting
        try:
            while outline.step():
                yield outline
        except _MISTAKES:
            self._outline = None
            return
        # It is the outline of the axis the bars booked, and of every picture of that axis after
        # this one: kept, so that a face asking for the picture again is answered by a lookup.
        self._before_kept = (self._before_key(drawn),
                            bars_of(outline.painting.histogram(), "before",
                                    f"{self._expression} before the cut"))  # fmt: skip
        self._outline = None

    @property
    def partial(self) -> bool:
        """Whether the picture now on the plot is drawn from a reading still coming in.

        The statistics box says the same thing in words - ``Entries 1,200,000 of 9,796,409`` -
        because the number in it is the entries the picture was made of and not the tree's; a
        face that wants the fact without the sentence reads this.
        """
        if self.viewer is None or not self._expression:
            return False
        return self._remaining(self.axes) is not None

    def _picture(self, chart: ChartKind, bins: float = 1.0,
                 points: float = 1.0, drawn: Any = None) -> PlotData:  # fmt: skip
        """One chart of the shown expression, drawn.

        A redraw can refuse - a cut typed beside one a reopened session keeps, where each reads
        alone and the two do not read together - and then the plot says why rather than raising:
        a face asked to draw must always be given something to draw. ``bins`` and ``points``
        are what a thumbnail keeps of the chart's own binning and sample. ``drawn`` is a draw the
        caller has already made of this expression - the plot button makes one to record the step
        - and a distribution is its bars rather than a second pass over the same values.
        """
        try:
            return self._drawn_chart(chart, bins, points, drawn)
        except _MISTAKES as why:
            return PlotData(title=self._expression, message=str(why), chart=chart)

    def _drawn_chart(self, chart: ChartKind, bins: float, points: float,
                     drawn: Any = None) -> PlotData:  # fmt: skip
        """The picture itself, drawn in one way of drawing.

        Which way is a chart's own business: one expression is a distribution, two are a
        picture of one against the other - binned, sampled, or averaged - and three are a cloud
        in space. The option was checked against the number of expressions before it arrived.
        """
        self._settled()  # a picture may be drawn under a cut that names a polygon
        if len(self.axes) == 1:
            return self._bars_picture(chart, drawn)
        if chart == "PROF":
            return self._profile_picture(chart, bins)
        if chart in SAMPLE:
            return self._points_picture(chart, points)
        return self._cells_picture(chart, bins)

    def _bars_now(self) -> tuple[tuple[Any, ...], Any]:
        """The bars of this picture as they stand, and the histogram they were read off.

        A picture under a cut over a collection is a pass over the tree, and a face asks for one
        at each tenth of whatever job is running - so the bars drawn for this exact state are
        kept and handed back, and only a gesture that moved the state on draws them again.
        """
        painted = self._bars_of_painting()
        if painted is not None:
            return painted
        cache = self._paint
        if cache is not None and cache[0] == self._paint_state():
            return cache[1], cache[2]
        drawn = self._draw(self._expression)
        return self._bars_of(drawn), drawn

    def _bars_of_painting(self) -> tuple[tuple[Any, ...], Any] | None:
        """The bars of the picture a job is filling, as they stand, or nothing when none is.

        Nothing while a picture is being painted and nothing once it is abandoned; what a face
        sees between two steps is this, which is why a picture under a cut over a collection is
        on the pad at the first step and not only at the last.
        """
        painting = self._painting
        if painting is None or painting.abandoned:
            return None
        drawn = painting.histogram()
        return self._bars_of(drawn), drawn

    def _bars_picture(self, chart: ChartKind, drawn: Any = None) -> PlotData:
        """A distribution: the bars, the same before the selection behind them, and whatever
        the last study drew over them - and, over both, the entries inside the regions a reader
        marked on another expression, in amber, which is what a side band looks like from here."""
        if drawn is None:
            bars, drawn = self._bars_now()
        else:
            bars = self._bars_of(drawn)
        self._paint = (self._paint_state(), bars, drawn)
        over = self._overlay()
        return PlotData(
            title=self._expression,
            x_label=self._expression,
            bars=bars + self._amber(bars[-1]),
            curves=over.curves,
            bands=self._selection_band() + self._region_bands() + over.bands,
            log_y=self._log_y,
            entries=int(drawn.selected),
            notes=over.notes,
            stats=self._stats(drawn),
            cut=self._live_cut(),
            chart=chart,
            pulls=over.pulls,
        )

    def _cells_picture(self, chart: ChartKind, scale: float) -> PlotData:
        """Two expressions binned: the cells of a heat map, of boxes, contours, a lego or a
        surface, over the ends each axis is drawn between.

        A flat one of them takes regions like a distribution does, and its margins are the two
        projections those regions are read against: the whole above and the part inside filled.
        A kept two-variable fit is drawn here rather than on a pad of its own - its contours over
        the cells, its pulls as a map of cells, its figures in the statistics box, its own
        projections in red over the data's in the margins - because the cells it describes are the
        cells this picture already shows; and with a fit on it and no region marked the picture
        has margins anyway, because the fit is what a reader is comparing them with.
        """
        across, up = self.axes[0], self.axes[1]
        drawn = self._draw(self._expression, bins=self._booked(bins_of(chart) * scale))
        cells = cells_of(drawn)
        kept = self._surface_kept()
        surface, pulls = (None, None) if kept is None else _kept_drawings(kept)
        margins = self._measured(self._grid_of(chart, scale))
        if kept is not None and margins is None:
            margins = _surfaces.projected(cells, self.axes[:2])
        return PlotData(
            title=self._expression,
            x_label=across,
            y_label=up,
            z_label="entries",
            cells=cells,
            surface=surface,
            pulls=pulls,
            log_y=self._log_y,
            entries=int(drawn.selected),
            notes=() if kept is None or not kept.poor else ((POOR, ""),),
            stats=self._stats() + (() if kept is None else _surface_boxed(kept)),
            cut=self._live_cut(),
            chart=chart,
            bands=self._region_bands(),
            shapes=self._painted_shapes(),
            margins=margins,
            margin_fits=() if kept is None else _surfaces.projections(kept, cells),
        )

    def _profile_picture(self, chart: ChartKind, scale: float) -> PlotData:
        """The mean of the vertical expression in bins of the horizontal one, with the error on
        each mean - ROOT's own PROFILE, and the bins too empty to have a mean left out.

        A profile is a flat picture of two expressions like any other, so a region marked on it is
        a region and the strips beside it are the entries' own projection - the means are what the
        picture draws, but what a region holds is entries.
        """
        across, up = self.axes[0], self.axes[1]
        low, high = self._ranges()[0]
        count = self._bins or max(round(bins_of(chart) * scale), 2)
        drawn = self._draw(self._expression, bins=(count, low, high), option="PROF")
        return PlotData(
            title=self._expression,
            x_label=across,
            y_label=f"mean of {up}",
            profile=profile_of(drawn, f"mean of {up}"),
            log_y=self._log_y,
            entries=int(drawn.selected),
            stats=self._stats(),
            cut=self._live_cut(),
            chart=chart,
            bands=self._region_bands(),
            shapes=self._painted_shapes(),
            margins=self._measured(self._grid_of(chart, scale)),
        )

    def _points_picture(self, chart: ChartKind, scale: float) -> PlotData:
        """The entries themselves: a scatter of two expressions, or a cloud of three.

        A sample of them and not all of them, because a scatter is read as a density and a
        million discs draw the same shape as nine thousand; the ranges are the axes' own, so
        that the sample is drawn in the frame the full picture would have had. A sampled picture
        says so in its notes - "sample 9,000 of 9,796,409" - because a reader counting dots in a
        picture of a sample is counting the wrong thing, and the note is drawn where a fit's
        figures are. At most :data:`~.charts.SAMPLE` points are drawn and no more than twenty
        thousand by any chart of them.
        """
        names = self.axes
        held = self._columns(names)
        total = int(held[names[0]].size)
        keep = sampled(total, int(SAMPLE[chart] * scale))
        sampled_note = () if keep.size >= total else (
            ("sample", f"{count(int(keep.size))} of {count(total)}"),)  # fmt: skip
        return PlotData(
            title=self._expression,
            x_label=names[0],
            y_label=names[1],
            z_label=names[2] if len(names) > 2 else "",
            points=Points(
                x=held[names[0]][keep],
                y=held[names[1]][keep],
                z=None if len(names) < 3 else held[names[2]][keep],
                ranges=self._ranges()[: len(names)],
                total=total,
            ),
            log_y=self._log_y,
            entries=total,
            notes=sampled_note,
            stats=stats_rows(names, held),
            cut=self._live_cut(),
            chart=chart,
            bands=self._region_bands(),
            shapes=self._painted_shapes(),
            margins=self._measured(self._grid_of(chart, scale)),
        )

    def _stats(self, drawn: Any = None) -> tuple[tuple[str, str], ...]:
        """The statistics box: ROOT's own rows, over the entries the selection keeps.

        While a reading is still coming in the first row says how many entries of how many the
        picture was made of - ``Entries 1,200,000 of 9,796,409`` - because a box that said only
        the first number would be a box about a tree that does not exist yet. The last chunk read
        makes the two the same and the row says the count alone, as it always has.

        A picture whose values the budget would not hold answers the box from the histogram the
        draw filled - ``GetEntries``, ``GetMean``, ``GetStdDev``, which is where ROOT's own box
        reads - rather than from a second pass over a column that was too big to keep: the draw
        has already been over every entry, and reading them again is the cost the box would add
        to a plot that is not kept.
        """
        names = self.axes
        held = self._keep.values(self.viewer, names, self._live_cut())
        if held is not None:
            rows = stats_rows(names, held)
        elif drawn is not None and hasattr(drawn, "mean"):
            rows = _drawn_box(drawn, len(names))
        else:
            rows = stats_rows(names, self._columns(names))
        left = self._remaining(names)
        if left is None:
            return rows
        return (("Entries", f"{rows[0][1]} of {count(left)}"), *rows[1:])

    def _remaining(self, names: Sequence[str]) -> int | None:
        """How many entries the tree holds when these expressions are only partly read."""
        columns = [self._keep.column(self.viewer, one) for one in names]
        if any(one is None for one in columns):
            return None
        rows = min((one.rows for one in columns if one is not None), default=0)
        total = int(self.viewer.entries)
        return None if rows >= total else total

    def _columns(self, names: Sequence[str]) -> dict[str, np.ndarray[Any, Any]]:
        """The entries the live cut keeps, one array per expression, from the values kept.

        A statistics box, a scatter and a profile are the entries themselves rather than a
        binning of them, so they ask the column the picture is binned from for the entries the
        same mask keeps: one read of a branch under every cut it is ever drawn with.
        """
        found = self._keep.values(self.viewer, names, self._live_cut())
        return read(self.viewer, names) if found is None else found

    def _live_cut(self) -> str:
        """The live cut, for the picture's title as ``TTree::Draw`` writes it, or nothing."""
        viewer = self.viewer
        return "" if viewer is None else viewer.cut

    def _bars_of(self, drawn: Any) -> tuple[Any, ...]:
        """The bars, with the distribution before the cut behind them when a cut is live.

        The outline a job is painting, or one already drawn for this axis, is taken as it is; a
        picture a job is *filling* is not given one until it is filled, because the outline is a
        pass over the whole column and the axes the bars are booked with are not the axes a
        picture half filled would be drawn on - it arrives as its own slices, when they are.
        """
        bars = [bars_of(drawn, "data", self._expression)]
        if self.viewer.cut and (self._outline is not None or self._painting is None):
            bars.insert(0, self._before(drawn))
        return tuple(bars)

    def _before_key(self, drawn: Any) -> tuple[Any, ...]:
        """The expression, the axis and the tree the outline behind these bars is drawn for."""
        axis = drawn.axes[0]
        return (self._expression, (int(axis.nbins), float(axis.low), float(axis.high)),
                id(self.viewer))  # fmt: skip

    def _outline_wanted(self, painting: Any, drawn: Any) -> _kept.Sweeping | None:
        """The outline the picture is drawn over, as slices of work, or nothing when it is up.

        A cut takes entries away, and what it took is a shape behind the bars: the same column
        with no selection at all, binned on the axes the bars booked. Before the bars are booked
        those axes do not exist, which is why the outline is painted after them and not beside
        them - but the values are the same kept column, a slice at a time, so it costs a slice
        and not a pass over the tree.
        """
        viewer = self.viewer
        if viewer is None or not self._live_cut():
            return None
        axis = drawn.axes[0]
        booked = (int(axis.nbins), float(axis.low), float(axis.high))
        try:
            plain = _kept.Painting(viewer, self._keep, self._expression, None, bins=booked,
                                   selection="")  # fmt: skip
            return _kept.Sweeping(viewer, self._keep, plain, None, chunk=self._slice())
        except _MISTAKES:
            return None

    def _before(self, drawn: Any) -> Any:
        """The same distribution with no cut at all, on the binning the plot was booked with.

        The outline behind the bars is what shows a newcomer that a cut *removed* something, and
        it is the same kept column binned with no mask rather than a second pass over the tree
        under no selection at all: the axis is the picture's own, so the two outlines are one
        histogram of one column, and the shape is the same shape it always was.

        The outline a job is painting comes first, because it is the outline of this very state
        and is being filled bar by bar; then the one drawn for this axis, kept because it is a
        pass over the whole column and a face asks for the same outline at every tenth of a job.
        """
        key = self._before_key(drawn)
        outline = self._outline
        if outline is not None and not outline.abandoned:
            bars = bars_of(outline.histogram(), "before", f"{self._expression} before the cut")
            # It is the outline of this booking, and of the next: once it is painted the outline
            # of this axis is a lookup, whatever job asks for it afterwards.
            self._before_kept = (key, bars)
            return bars
        kept = self._before_kept
        if kept is not None and kept[0] == key:
            return kept[1]
        made = self._keep.drawn(self.viewer, self._expression, (), bins=key[1])
        if made is None:
            return before_of(self.viewer, self._expression, drawn)
        bars = bars_of(made, "before", f"{self._expression} before the cut")
        # Kept, because filling one is a pass over the whole column and a face asks for the same
        # outline at every tenth of a job: the axis and the expression are what it is drawn for.
        self._before_kept = (key, bars)
        return bars

    def _overlay(self) -> _Over:
        """What the last study drew over this expression: its curves, bands, notes and pulls."""
        if self._study is None or self._study.plot is None or self._overlaid != self._expression:
            return _Over()
        shown = self._study.plot
        return _Over(shown.curves, shown.bands, shown.notes, shown.pulls)

    def _surface_kept(self) -> _surfaces.Tile | None:
        """The two-variable fit last kept on this picture, or ``None`` when there is none.

        A fit of two axes has no study plot to travel in: the picture of the cells *is* the pad it
        is drawn on, so what it leaves - its contours, its pull map, its figures - is read off the
        study here and laid over this expression's own cells, and not drawn at all once another
        expression is the one on the pad.
        """
        if self._study is None or self._overlaid != self._expression:
            return None
        return self._study.surface_fit

    def _region_bands(self) -> tuple[Band, ...]:
        """The regions marked on this picture's expressions, as the bands a face shades.

        A picture of two expressions has one band per region of either axis, each carrying the
        axis its expression is drawn on: a region of the expression across is a stripe up the
        picture and one of the expression up the page is a stripe across it.
        """
        return _shapes.drawn(self.axes, self.viewer.session.regions)

    def _painted_shapes(self) -> tuple[Shape, ...]:
        """The shapes marked on this picture, as the pad is handed them: kind, corners, label."""
        return tuple(_shapes.shape_of(one) for one in self.shapes)

    def _amber(self, drawn: Bars) -> tuple[Bars, ...]:
        """The entries inside the regions of another expression, binned as this picture is.

        This is the side-band study of any other branch without a study: mark two bands on the
        mass, click the lifetime, and the background's own shape is on the pad over everyone's.
        The values are read once, together with the regions' own columns, so the overlay costs one
        pass of the file and not two - and nothing at all once they are kept. The regions are the
        ones this picture answers for, so a rectangle marked on another pair of expressions is in
        the amber of the lifetime exactly as a band of the mass is.
        """
        pairs, shapes = self._elsewhere(), self._carried()
        if not pairs and not shapes:
            return ()
        held = self._read(_shapes.needed((self._expression,), pairs, shapes), shapes)
        amber = _shapes.overlaid(held, self._expression, pairs, shapes, drawn.edges,
                                 self._overlay_scale)  # fmt: skip
        return () if amber is None else (amber,)

    def _elsewhere(self) -> tuple[tuple[str, MarkedRegion], ...]:
        """The regions marked on an expression that none of this picture's axes is: in amber."""
        axes = self.axes[:2]
        return tuple((one, marked) for one, marked in self._live_pairs() if one not in axes)

    def _measured(self, edges: Sequence[Any], regions: Sequence[MarkedRegion] | None = None,
                  shapes: Sequence[MarkedShape] | None = None,
                  ) -> tuple[tuple[Bars, ...], tuple[Bars, ...]] | None:  # fmt: skip
        """The projections of a flat picture's margins, or none when there is nothing to project.

        The binning is the picture's own - a bin of a strip is a column of the heat map - so that
        a shape dragged over the picture moves the filled part of the projection and not the grid
        it is counted on. Both parts are cut from the arrays the picture has read, and over the
        same regions the region line counts, so that a strip and the number beside it agree.

        ``regions`` and ``shapes`` are the set a drag in flight *would* leave, exactly as they are
        for :meth:`marks`: a strip that went on drawing the last marked rectangle under a shape
        the hand has already carried away would be a picture of two different moments.
        """
        pairs = self._live_pairs() if regions is None else self._standing_in(regions)
        held = ((*self.shapes, *self._carried()) if shapes is None
                else (*shapes, *self._carried()))  # fmt: skip
        if not pairs and not held:
            return None
        kept = self._read(_shapes.needed(self.axes, pairs, held), held)
        ends = [(float(np.min(one)), float(np.max(one))) for one in edges]
        return _shapes.margins(kept, self.axes, pairs, held, ends,
                               [len(one) - 1 for one in edges])  # fmt: skip

    def projections(self, regions: Sequence[MarkedRegion] | None = None,
                    shapes: Sequence[MarkedShape] | None = None,
                    ) -> tuple[tuple[Bars, ...], tuple[Bars, ...]] | None:  # fmt: skip
        """The margins a drag in flight would leave, on the grid the picture is already drawn on.

        This is :meth:`marks`' promise made of the two strips instead of the line: the part of the
        projection that is filled is the entries inside the regions *as the hand has them now*, so
        a rectangle dragged across a heat map carries its own shadow in the strips with it. It is
        a reading and not a gesture - nothing is marked, recorded or replayed - and it costs no
        pass over the file, because the values a shape is counted from are the ones the picture's
        own pass kept. The grid is the picture's, so the strip's bins stay the columns of the heat
        map and only the filled part moves.
        """
        return self._measured(self._grid_of(self._drawn_chart_kind(), 1.0), regions, shapes)

    def _drawn_chart_kind(self) -> ChartKind:
        """ROOT's draw option of the picture on the pad: what the margins are counted on.

        A study draws its own picture over the plot, and the pad marks that one as surely as it
        marks a picture of the plot's own - so the way of drawing is read from what is shown and
        not from what the chart gallery last chose, which is what keeps the strips' bins on the
        columns of the picture they stand beside.
        """
        return self._chosen_chart() if self._shown is None else self._shown.chart

    def _grid_of(self, chart: ChartKind, scale: float) -> tuple[np.ndarray[Any, Any], ...]:
        """The even edges each of a flat picture's two axes is projected onto, x first.

        A heat map's strip is counted on the picture's own binning, one bin per column, and a
        scatter's - which bins nothing itself - on the ranges its frame is drawn between at the
        count of bins its chart asks for, which is the grid a heat map of the same entries would
        have had. Written once so that the strips of a picture and the strips of a drag over it
        are counted on one grid and cannot disagree about where a bin begins.
        """
        if chart in SAMPLE:
            return self._even(max(round(bins_of(chart) * scale), 2))
        grid = tuple(
            np.linspace(float(low), float(high), int(count) + 1)
            for count, low, high in self._booked(bins_of(chart) * scale)
        )
        return grid[0], grid[1]

    def _even(self, count: int) -> tuple[np.ndarray[Any, Any], ...]:
        """Evenly spaced bin edges across each axis, for a picture that bins nothing of its own.

        A scatter draws the entries themselves, so it has no binning to project onto; the margins
        of one are counted on the ranges its frame is drawn between, at the count of bins its
        chart asks for, which is the grid a heat map of the same entries would have had.
        """
        return tuple(
            np.linspace(float(low), float(high), int(count) + 1) for low, high in self._ranges()[:2]
        )

    def _selection_band(self) -> tuple[Band, ...]:
        """The drag, shaded: the gesture every button in the plot's own bar acts on."""
        if self._selection is None:
            return ()
        return (Band(self._selection[0], self._selection[1], "selection"),)

    @property
    def axes(self) -> tuple[str, ...]:
        """The expressions the plot shows, x first: ``"pt:m"`` draws m across and pt up."""
        return axes_of(self._expression)

    @property
    def chart(self) -> str:
        """ROOT's draw option the picture is drawn with: the card the gallery outlines."""
        return self._chosen_chart()

    def plot_axes(self, x: Any, y: Any = "", z: Any = "", record: bool = False) -> PlotData:
        """Draw the axis wells: x across, y up, and z into the page.

        The three wells and the plot-anything box are two views of one expression, and this is
        the one that writes it - ``TTree::Draw``'s own spelling, ``"z:y:x"``. A well that is
        empty is simply not in it, and a z with no y is refused in a sentence rather than moved
        quietly onto the y axis, because a picture of something else is worse than no picture.
        """
        return self.plotting(x, y, z, record=record).run()

    def plotting(self, x: Any, y: Any = "", z: Any = "", record: bool = False) -> Showing:
        """The axis wells as a job: the picture :meth:`plot_axes` draws, a step at a time.

        The wells are read once, before anything works, so that a picture of a well that is not
        an expression is refused at once rather than by a job that never had work to do.
        """
        try:
            text = spelling(x, y, z)
        except ValueError as why:
            return self.showing("", record=record, refusal=str(why))
        return self.showing(text, record=record)

    def set_chart(self, option: Any) -> PlotData:
        """The gallery's click: the same expressions drawn another way. A gesture.

        The option is ROOT's own word for the picture - ``LEGO2``, ``PROF`` - so choosing it is
        undone like a cut and kept in the session like one: a reader who liked the lego of
        ``pt:m`` opens the session tomorrow and finds the lego, and one who did not presses
        undo. A chart of two expressions is refused for one, in a sentence naming the cards
        that are offered, and nothing changes.
        """
        return self.charting(option).run()

    def charting(self, option: Any) -> Showing:
        """The gallery's click as a job: the values read, then the same expressions drawn anew.

        A chart of a picture already drawn reads nothing - the values are kept - so this is the
        gesture that is one step when the tree is already in hand, and the one that reads when a
        chart asks for values nobody has asked for yet (a scatter's, a profile's).
        """
        return self._starting(Showing(bench=self, expression=self._expression,
                                     chart=str(option).strip().upper()))  # fmt: skip

    def _chart_refusal(self, option: str) -> str:
        """Why ``option`` cannot be the chart of this plot, in a sentence, or nothing at all."""
        blocker = self._chart_blocker()
        if blocker:
            return blocker
        if any(one.option == option for one in charts_for(len(self.axes))):
            return ""
        return self._cards_message(option)

    def _chart_blocker(self) -> str:
        """What stops a chart being chosen at all, in a sentence, or nothing when it can be."""
        if self.viewer is None:
            return NO_FILE
        if self._shown is not None:
            return STORED_CHART
        return "" if self._expression else NO_EXPRESSION

    def _cards_message(self, option: str) -> str:
        """The cards a picture of this many expressions is offered, which is the answer to a
        chart it is not: a reader who clicked the wrong card wants to see the right ones."""
        count = len(self.axes)
        cards = ", ".join(f"{one.name} {one.option}" for one in charts_for(count))
        return (
            f"{option or 'no option'} is not a way of drawing {count} "
            f"expression{'s' if count > 1 else ''} · the cards for {self._expression} are "
            f"{cards or 'none at all'}"
        )

    def _chosen_chart(self) -> ChartKind:
        """The way of drawing the picture is drawn in.

        The session's own choice when it draws this many expressions, and the default of that
        many when none was ever made: a lego of two expressions says nothing about how to draw
        one, which has no lego at all.
        """
        offered = charts_for(len(self.axes))
        held = "" if self.viewer is None else self.viewer.session.chart
        fallback = offered[0].option if offered else "HIST"
        return next((one.option for one in offered if one.option == held), fallback)

    def preview(self, option: Any) -> PlotData:
        """The current selection drawn as ``option`` at a thumbnail's size: half the bins, and
        a fifth of the points.

        A card in the gallery shows the same data the canvas does, and drawing seven of them
        must not be seven full pictures. Nothing here is recorded, nothing is notified and
        nothing is remembered, so a face can draw every card on a turn of the event loop and
        throw the answers away; the only thing left behind is the ends it read, which are the
        tree's own numbers and not a choice of the reader's.
        """
        chosen = str(option).strip().upper()
        refusal = self._chart_refusal(chosen)
        if refusal:
            return PlotData(message=refusal)
        return self._picture(_chart_kind(chosen), PREVIEW_BINS, PREVIEW_POINTS)

    def sparkline(self, branch: Any) -> np.ndarray[Any, Any] | None:
        """One branch's distribution in 28 bins, for the row beside its name: the counts, over
        the branch's middle 99.4%, from at most the first twenty thousand entries.

        Read once per tree and branch and kept, because a row is drawn as soon as it scrolls
        into view and reading the branch again to draw 28 bars would make the list the slowest
        thing in the window. The whole tree and not the selection, since the row is a hint about
        what the branch looks like and the cache belongs to the tree. ``None`` for a branch
        nothing can be binned from - one the tree does not hold, or a column of strings or of
        arrays.
        """
        if self.viewer is None or self._current is None:
            return None
        key = (self._current, str(branch))
        if key not in self._sparklines:
            self._sparklines[key] = self._counted_sparkline(key[1])
        return self._sparklines[key]

    def _counted_sparkline(self, branch: str) -> np.ndarray[Any, Any] | None:
        """A branch's sparkline counts, or ``None`` when there is nothing in it to bin."""
        if branch not in numeric(self.viewer):
            return None
        return sparkline_counts(self._sparkline_values(branch))

    def _sparkline_values(self, branch: str) -> np.ndarray[Any, Any]:
        """A branch's first entries, from the first slice kept when it has reached them.

        A row's sparkline is drawn as soon as it scrolls into view, so it is the first twenty
        thousand entries and never more: read off the kept column that is nothing at all, and
        read from the tree it is twenty thousand entries - never a whole branch per row, which
        for a tree of eighty-one branches would be the file read once per turn of the wheel.
        """
        held = self._keep.column(self.viewer, str(branch))
        if held is not None and not held.loops and held.rows >= SPARKLINE_ENTRIES:
            return held.content[:SPARKLINE_ENTRIES]
        return read(self.viewer, [str(branch)], cut="", entries=SPARKLINE_ENTRIES)[str(branch)]

    def _step_index(self) -> int | None:
        """Where the step of the picture drawn last is, when a step is that very picture."""
        steps = self.viewer.session.steps
        last = steps[-1] if steps else None
        if last is None or str(last.kind) != "plot" or last.expression != self._expression:
            return None
        return len(steps) - 1

    def _step_drawn_as(self, chart: str) -> None:
        """Write the chosen chart on the step of this picture, when the picture is a step.

        A step made in the default and looked at again as a lego is a step a macro should draw
        as a lego, so the step is rewritten: what is recorded is what the reader is looking at.
        """
        at = self._step_index()
        if at is None:
            return
        steps = self.viewer.session.steps
        named = "" if chart == default_chart(len(self.axes)) else chart
        steps[at] = replace(steps[at], chart=named)

    def _recorded(self) -> tuple[Topic, ...]:
        """The topics a change to the picture's own words tells: the macro and the step list,
        and only when the picture is a step already."""
        return () if self._step_index() is None else ("macro", "steps")

    def _ranges(self) -> tuple[tuple[float, float], ...]:
        """The ends each shown expression is drawn between, x first.

        The binning boxes' ends when they gave both, and otherwise the middle 99.4% of the
        expression over the whole tree, widened to round numbers: over the whole tree and not
        over the selection, so that a cut moves the data inside the frame instead of moving the
        frame around the data - watching a shape change is what a cut is for.
        """
        ends = [self._range_of(one) for one in self.axes]
        if self._low is not None and self._high is not None:
            ends[0] = (self._low, self._high)
        if len(ends) > 1 and self._across_up is not None:
            ends[1] = self._across_up
        return tuple(ends)

    def _range_of(self, expression: str) -> tuple[float, float]:
        """One expression's own ends, read once per tree: a paint must not read the tree.

        The ends are asked for on every movement of a shape - the strip a drag leaves is counted
        on the same grid the picture is drawn on, and the grid is the edges these ends make - so
        the answer kept when the picture was drawn is given before anything is read. A tree this
        picture has never been drawn from has no kept answer, and reading it then is the pass
        that makes the picture possible rather than a pass a gesture repeats.
        """
        kept = self._spans.get((str(self._current), str(expression)))
        if kept is not None:
            return kept
        held = self._keep.column(self.viewer, str(expression))
        if held is not None and not held.loops and held.rows > 0:
            if held.rows >= int(self.viewer.entries):
                return self._ends(expression, held.content)
            return robust(held.content)  # a reading still coming in: the frame follows it
        return self._ends(expression, read(self.viewer, [expression], cut="")[expression])

    def _ends(self, expression: str, values: np.ndarray[Any, Any]) -> tuple[float, float]:
        """One expression's ends, worked out once per tree and then kept for every later ask.

        :meth:`_range_of` answers from here without touching the tree, which is what lets a shape
        dragged across the picture be counted on the picture's own grid at every movement: the
        ends are worked out on the pass that draws, and no movement of the hand is a pass.
        """
        ends = robust(values)
        self._spans[(str(self._current), expression)] = ends
        return ends

    def _booked(self, count: float) -> tuple[tuple[int, float, float], ...]:
        """A picture of two expressions' binning, x first: the chart's own count unless the
        boxes gave one, over the ends each axis is drawn between."""
        bins = self._bins or max(round(count), 2)
        return tuple((bins, low, high) for low, high in self._ranges()[:2])

    def show(self, expression: str, bins: int | None = None, low: float | None = None,
             high: float | None = None, record: bool = False) -> PlotData:
        """Draw ``expression`` under the live selection; ``None`` binning is automatic.
        ``record`` is the *Plot* button: the plot becomes a step of the macro."""
        return self.showing(expression, bins, low, high, record).run()

    def showing(self, expression: str, bins: int | None = None, low: float | None = None,
                high: float | None = None, record: bool = False,
                refusal: str = "") -> Showing:  # fmt: skip
        """The same picture as a job: the values read a chunk at a time, then the picture.

        This is what a window's worker drives when the reader clicks a branch: one step reads a
        chunk and leaves the plot the picture of the entries read so far, and the last one paints
        the whole of it - the same code path ``show`` runs to its end, so the two cannot disagree.
        ``refusal`` is a sentence the picture is refused with before anything is read, which is
        what a face that took the expression out of three boxes hands over.
        """
        return self._starting(
            Showing(bench=self, expression=expression, bins=bins, low=low, high=high,
                    record=record, refusal=refusal)
        )

    def _showing(self, expression: str, bins: Any = None, low: Any = None, high: Any = None,
                 record: bool = False) -> Showing:  # fmt: skip
        """A picture drawn for a face that tells its own listeners: the job, without the news."""
        return self._starting(
            Showing(bench=self, expression=expression, bins=bins, low=low, high=high,
                    record=record, announce=False)
        )

    def _show(self, expression: str, bins: Any = None, low: Any = None, high: Any = None,
              record: bool = False) -> PlotData:  # fmt: skip
        """Draw an expression and keep it as what the plot shows, telling no listener."""
        return self._showing(expression, bins, low, high, record).run()

    def _aimed(self, expression: Any, bins: Any = None, low: Any = None,
               high: Any = None) -> PlotData | None:  # fmt: skip
        """What a picture does before it reads an entry: its boxes checked, and it becomes the
        plot's. ``None`` when it is ready to be read and drawn, or the picture that refuses it.

        Every rule a picture is refused by is decided here and nowhere else - no file, no
        expression, a binning box that is not a number - so that a job's first step is the whole
        of what the gesture used to check, and a refused picture answers before it reads.
        """
        if self.viewer is None:
            return self._empty(NO_FILE)
        text = str(expression).strip()
        if not text:
            return self._empty(NO_EXPRESSION)
        try:
            booked, bottom, top = _boxed(bins, low, high)
        except ValueError as why:
            return self._empty(str(why))
        previous = len(self.axes)
        self._expression, self._bins, self._low, self._high = text, booked, bottom, top
        self._shown, self._study, self._overlaid = None, None, ""
        self._boxed, self._across_up = "", None
        if previous and previous != len(self.axes):
            # a chart chosen for a picture of two expressions says nothing about one of three,
            # and nothing drawn yet is no chart to carry over from
            self.viewer.session.chart = ""
        return None

    def _chart_aimed(self, option: str) -> PlotData | None:
        """What a chart chosen does before the picture is drawn: refused, unchanged, or chosen.

        ``None`` when the chart is to be drawn anew, and the answer itself when there is nothing
        to do - a card whose option this picture does not offer, refused in the sentence naming
        the ones it does, and the card already outlined, which is not a second gesture and is
        not recorded as one.
        """
        refusal = self._chart_refusal(option)
        if refusal:
            return self._empty(refusal)
        if option == self._chosen_chart():
            return self.plot_data  # the card already outlined is not a second gesture
        self.viewer.session.chart = option
        self._step_drawn_as(option)
        return None

    def _picture_made(self, record: bool, before: _Snapshot,
                      announce: bool = True) -> PlotData:  # fmt: skip
        """The last step of a newly drawn picture: draw it, record it, tell the panels, answer.

        ``before`` is the snapshot the job took when the verb was asked for, because what undo
        must go back to is what was there when the reader clicked and not what a step in between
        left; a picture that refuses is the sentence the reader has always been shown.
        """
        try:
            made = self._picture_bars(record)
        except _MISTAKES as why:
            return self._empty(str(why))
        if record:
            self._remember(before)
        data = self._picture(self._chosen_chart(), drawn=made)
        if announce:
            self._notify("plot", "status", *(() if not record
                                             else ("macro", "steps", "history")))  # fmt: skip
        return data

    def _picture_bars(self, record: bool) -> Any:
        """The bars a newly drawn picture is made of, recorded as a step when the button asked.

        A picture painted a chunk at a time is already binned, and drawing it again at the last
        step would be the whole pass the painting exists to avoid: what is recorded is the
        histogram the read filled, which is the histogram the pass would have filled.
        """
        painting = self._painting
        if painting is None or painting.abandoned:
            return self._draw(self._expression, record, chart=self._name_of_chart())
        made = painting.histogram()
        if record:
            self.viewer.note_plot(str(self._expression), self._live_cut(), made,
                                  str(self._name_of_chart()))
        return made

    def _chart_drawn(self, option: str, before: _Snapshot) -> PlotData:
        """The last step of a chart chosen: record it, tell the panels, answer the picture.

        A chart is chosen from the gallery's cards and from nowhere else - a face draws every card
        as a preview and clicks one - so there is no second caller that draws a chart silently,
        and the picture it answers with is what the gallery has just outlined.
        """
        self._remember(before)
        self._notify("plot", "history", *self._recorded())
        return self.plot_data

    def _name_of_chart(self) -> str:
        """The chart to write on a step: its option unless it is the default for its count."""
        chart = self._chosen_chart()
        return "" if chart == default_chart(len(self.axes)) else chart

    def _draw(self, expression: str, record: bool = False, bins: Any = None,
              chart: str = "", option: str = "") -> Any:
        """The engine's own draw of one expression at this workbench's binning.

        ``bins`` is a picture's own binning - one spec per axis, x first - which a
        two-dimensional draw needs and a distribution does not. Without it, a distribution is
        booked at the binning boxes' count and ends, and a two-dimensional expression is left
        to choose its own, since one count is not half of that. ``option`` is ROOT's own draw
        option for the *engine* - ``PROF`` for a profile - which is a different word from the
        chart's, whose lego and surface are this window's own pictures of the same cells.

        The values come from the column kept for this expression and the entries from the masks
        kept for the live selection, and only what cannot be honoured that way - a branch of a
        fixed-size array, a cut that weighs an entry by its own value - is drawn by the engine
        itself, which is the slower answer and the same picture.
        """
        if bins is None and len(axes_of(expression)) == 1:
            bins, low, high = self._bins, self._low, self._high
        else:
            low, high = None, None
        booked = bins if low is None or bins is None else (bins, low, high)
        made = self._keep.drawn(self.viewer, str(expression), self._live_texts(), bins=booked,
                                option=str(option), selection=self._live_cut())  # fmt: skip
        if made is None:
            made = self.viewer.plot(str(expression), option=str(option), bins=bins, low=low,
                                    high=high, record=False, chart=chart)  # fmt: skip
        if record:
            self.viewer.note_plot(str(expression), self._live_cut(), made, str(chart))
        return made

    def set_log_y(self, on: bool) -> None:
        """Draw the vertical axis on a log scale.

        The scale two places set - the window's menu and the plot's own box - is one state, so
        each reads the other back and both end up asking for the same thing: asking twice is
        not a second gesture, and must not be a second step of the macro or of the history.
        """
        if bool(on) == self._log_y:
            return
        before = self._snapshot()
        self._log_y = bool(on)
        if self._shown is not None:
            self._shown = replace(self._shown, log_y=self._log_y)
        self._remember(before)
        self._notify("plot", "history")

    @property
    def selection(self) -> tuple[float, float] | None:
        """The dragged range of the plotted expression, ``None`` with none."""
        return self._selection

    @property
    def box_selection(self) -> Box | None:
        """The rectangle dragged on a picture of two expressions, ``None`` with none.

        A drag is one thing and not two: it marks a rectangle region, and the rectangle is also
        what the plot's own bar acts on until one of its three buttons spends it. So the box is
        read off the shape the drag marked - see :meth:`select_box` - rather than kept beside it,
        and the selection a face paints and the region the region line counts cannot come apart.
        A shape removed by name takes its selection with it, which is why this is a reading of
        what is marked and not a state of its own.
        """
        held = next((one for one in self.shapes if one.name == self._boxed), None)
        if held is None:
            return None
        return Box(held.x[0], held.x[1], held.y[0], held.y[1])

    def select(self, low: float, high: float) -> None:
        """A drag across the plot: the range is shaded, and the actions that use it light up."""
        try:
            ends = _pair(low, high)
        except (TypeError, ValueError):
            self._refused(
                f"a range is two numbers and {low!r} to {high!r} is not one · drag across the "
                "plot, or give the two ends"
            )
            return
        before = self._snapshot()
        self._selection = ends
        self._unbox()  # one selection at a time: a range and a rectangle are one gesture
        self._remember(before)
        self._notify("plot", "history")

    def select_box(self, x_low: float, x_high: float, y_low: float, y_high: float) -> None:
        """A drag across a picture of two expressions: a rectangle region, and its conditions.

        A rectangle is a region of two axes like a band is of one, and the note's gesture table
        has the drag mark it: so it is named, shaded, counted into the region line's cut and
        undone like any other shape. It is also what the plot's own bar acts on - *Keep only
        this*, *Zoom* and *Clear* - and a second drag moves that one rectangle and keeps its
        name, because one box at a time is what those three buttons offer.

        A range and a rectangle are the same gesture on two kinds of picture, so choosing one
        puts the other away: a face shades whichever the drag made, and *Cut to this* must write
        one cut and not both.
        """
        try:
            box = Box(*_pair(x_low, x_high), *_pair(y_low, y_high))
        except (TypeError, ValueError):
            self._refused(
                f"a rectangle is four numbers and {x_low!r} to {y_low!r} is not one · drag a "
                "box across the picture, or give the two ends of each axis"
            )
            return
        if len(self.axes) < 2:
            self._refused(
                f"{self._expression or 'the plot'} draws one axis and a box is a range of two · "
                "drag across the plot to select a range, or draw a second expression up the y "
                "axis"
            )
            return
        before = self._snapshot()
        self._selection, self._boxed = None, self._rectangle(box)
        self._remember(before)
        self._settled()
        self._refit()
        self._notify("plot", "study", "history")

    def _rectangle(self, box: Box) -> str:
        """The rectangle a dragged box is, marked on this picture, and the name it is called.

        The rectangle is a shape and not a state of the workbench's own, so that what a face
        paints as the selection and what the region line counts is one rectangle: the box's four
        numbers are its two corners, and its cut is the two half-open conditions the note writes.
        A second drag over the same picture moves that rectangle rather than marking another - the
        plot's bar offers one box at a time - and a rectangle already marked at the box's own edges
        is that rectangle, because a face reports one drag as a box and as a shape and the two are
        not two regions.
        """
        held = self.shapes
        corners = ((box.x_low, box.x_high), (box.y_low, box.y_high))
        name = next(
            (
                one.name
                for one in held
                if one.name == self._boxed or _alike(one, corners)
            ),
            "",
        )
        if name:
            moved = _shapes.moved(held, name, *corners)
            name = self._boxed or name
        else:
            made = _shapes.made(held, _shapes.RECTANGLE, corners[0], corners[1],
                                self.axes[0], self.axes[1], None, self._names())  # fmt: skip
            moved, name = (*held, made), made.name
        self.viewer.session.shapes[self._expression] = list(moved)
        return name

    def _unbox(self) -> None:
        """Take the rectangle the drag marked off the picture, when one is being selected.

        The three buttons spend a selection: what *Keep only this* keeps is a cut of it, what
        *Zoom* shows is its range, and *Clear* rubs it out - so the rectangle that was the drag
        goes with it rather than lying over the picture as a region nobody is selecting any more.
        It stays where the reader put it when nothing spends it, because it is a region and a
        region is what an analysis is made of.
        """
        name, self._boxed = self._boxed, ""
        if self.viewer is not None and any(one.name == name for one in self.shapes):
            self.viewer.session.shapes[self._expression] = list(_shapes.without(self.shapes, name))
            self._settled()
            self._refit()

    def clear_selection(self) -> None:
        """Escape, or *Clear*: whichever of the two selections is on the plot goes."""
        if self._selection is None and self.box_selection is None:
            return
        before = self._snapshot()
        self._selection = None
        self._unbox()
        self._remember(before)
        self._notify("plot", "study", "history")

    def zoom(self) -> None:
        """Redraw over the selection only, with the same number of bins; the selection clears."""
        if self.viewer is None or not self._expression:
            self._refused(NO_FILE if self.viewer is None else NO_EXPRESSION)
            return
        before = self._snapshot()
        reason = self._zoomed()
        if reason:
            self._refused(reason)
            return
        self._selection = None
        self._unbox()
        self._remember(before)
        self._notify("plot", "study", "history")

    def _zoomed(self) -> str:
        """Set the binning the selection zooms to, and say why when there is none to set.

        One axis's zoom keeps the axis's own count of bins and takes the dragged ends; a
        rectangle zooms both axes of a binned picture of two expressions, so it also writes
        the ends of the vertical axis.
        """
        box = self.box_selection
        if box is not None:
            return self._zoomed_box(box)
        if self._selection is None:
            return NO_SELECTION
        return self._zoomed_range(self._selection)

    def _zoomed_range(self, ends: tuple[float, float]) -> str:
        """Zoom to a dragged range, keeping the bin count it was drawn with."""
        bars = self.plot_data.bars
        if not bars:
            return self.plot_data.message or NO_ZOOM_2D
        self._bins, self._low, self._high = len(bars[-1].edges) - 1, *ends
        return ""

    def _zoomed_box(self, box: Box) -> str:
        """Zoom to a dragged rectangle: both axes' ends, and the count of bins across."""
        shown = self.plot_data
        cells = shown.cells
        if cells is None:
            return shown.message or self._no_box_zoom(shown)
        self._bins, self._low, self._high = len(cells.x_edges) - 1, *box.across
        self._across_up = box.up
        return ""

    def _no_box_zoom(self, shown: PlotData) -> str:
        """Why a rectangle cannot be zoomed on ``shown``, in the words of what that picture is.

        A profile is binned across and its height is a mean, so it is refused in its own
        sentence rather than in the one a scatter and a cloud in space are refused in: a reader
        told their profile is "the entries themselves" would look for a picture that is not on
        the screen.
        """
        return NO_ZOOM_PROFILE if shown.profile is not None else NO_ZOOM_UNBINNED

    # -- the selection (cuts) --------------------------------------------------------------

    def try_cut(self, text: str) -> CutCheck:
        """Try a cut as it is typed: it becomes the scratch when it reads, and the plot and
        the rows redraw under it; a cut that does not read leaves the selection as it was."""
        return cast("CutCheck", self.cutting(text).run())

    def cutting(self, text: str) -> Counting:
        """The same try as a job: the branches the cut reads, a chunk at a time, then its answer.

        The read is the slow part and it is the part that can be stopped: while it runs the
        footer's bar and the statistics box say how much of the tree the count is made of, and a
        cancel leaves the selection as it was rather than half tried. A cut on a branch already
        read has nothing to read at all, so the job is then the count alone - and the count is a
        slice of entries a step, not one expression over the whole column.
        """
        return self._starting(Counting(bench=self, text=str(text)))

    def _branches_of(self, text: Any) -> tuple[str, ...]:
        """The branches an expression reads: what a count of it is answered from, once read."""
        viewer = self.viewer
        return () if viewer is None else self._keep.branches(viewer, str(text))

    def _slicing(self, text: str) -> Slices | None:
        """One selection as slices of work, or nothing when only the engine can count it.

        The values a cut is worked out from are the ones held when they cover the tree, and the
        tree a slice at a time when they are not - so the count of a cut on a branch already
        read costs no read at all, and the count of one on a branch nobody has read costs a
        slice of memory however long the tree is. Nothing comes back for a tree whose columns
        are not numbers, which is the one case the engine's own draw still counts.
        """
        viewer = self.viewer
        if viewer is None or not numeric(viewer):
            return None
        return self._keep.sliced(viewer, str(text))

    def _cut_counted(self, text: str, slices: Slices | None) -> CutCheck:
        """The try itself once the selection is counted: the scratch, and the plot redrawn.

        ``slices`` is the count a job made a slice at a time, and nothing when only the engine
        can count the cut - which is then counted exactly as it was before, in its own words.
        """
        viewer = self.viewer
        if viewer is None:
            return self._check_refused(NO_FILE)
        try:
            passed, total = self._counted_at(viewer, str(text)) if slices is None else (
                slices.count, int(viewer.entries))  # fmt: skip
        except _MISTAKES as why:
            self._say(str(why))
            return CutCheck(ok=False, total=viewer.entries, message=str(why))
        if slices is not None:
            self._keep.keep_count(viewer, str(text), passed)
        viewer.scratch = str(text)
        self._refit()
        self._notify("plot", "cuts", "rows", "status")
        return CutCheck(ok=True, passed=passed, total=total)

    def _counted_at(self, viewer: Any, text: str) -> tuple[int, int]:
        """How many entries a selection keeps, from the masks kept; the engine's count otherwise.

        A cut on a branch already read is a mask of the values held and costs no read at all; one
        on a branch nobody has read costs that branch once, and keeps it. What the masks cannot
        answer - a selection whose value weighs an entry rather than keeping it, a tree with no
        number in it to fill a histogram with - is counted by the engine, in its own words.
        """
        self._ensure(viewer, self._keep.branches(viewer, text))
        mask = self._keep.mask(viewer, text) if numeric(viewer) else None
        if mask is None:
            return counted(viewer, text)
        return mask.count, int(viewer.entries)

    def keep(self, name: str | None = None) -> str | None:
        """Keep the scratch as a named cut (``cut 1``, ``cut 2`` … when unnamed); its name."""
        return self.keeping(name).run()

    def keeping(self, name: str | None = None) -> Making[str | None]:
        """The same keep as a job: the scratch's own branches read, then the cut kept.

        What the cut box holds has usually been read already by the try that put it there, in
        which case there is nothing to read and keeping is one step.
        """
        return self._starting(Making(
            "Keeping the cut", bench=self, make=lambda: self._kept_scratch(name),
            expressions=lambda: self._branches_of(self._scratch()),
            detail=self._scratch()))  # fmt: skip

    def _scratch(self) -> str:
        """The cut box's text, which is what *Keep* keeps and what its read is of."""
        return "" if self.viewer is None else self.viewer.scratch

    def _kept_scratch(self, name: str | None) -> str | None:
        """The keep itself: refused in a sentence, or the scratch kept under a name."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        if not viewer.scratch.strip():
            self._say(NOTHING_TO_KEEP)
            return None
        chosen = str(name or "").strip() or self._next_name(viewer)
        self._ensure(viewer, self._keep.branches(viewer, viewer.scratch))
        return self._added(viewer, chosen, viewer.scratch)

    def _next_name(self, viewer: Any) -> str:
        """``cut 1``, ``cut 2`` …: the first number no kept cut has taken, so that a rename
        never collides with a name this gave."""
        taken = {one.name for one in viewer.cuts}
        found = len(taken) + 1
        while f"cut {found}" in taken:
            found += 1
        return f"cut {found}"

    def _added(self, viewer: Any, name: str, expression: str,
               before: _Snapshot | None = None) -> str:  # fmt: skip
        """Keep one cut, snapshotting first: what a cut list is before is what undo goes back to.

        A gesture whose snapshot has already been taken hands it in, because what undo must put
        back is what was there when the gesture began - the dragged range included, for a range
        that became a cut.
        """
        held = self._snapshot() if before is None else before
        viewer.add_cut(name, expression)
        self._remember(held)
        self._refit()
        self._ensure_cut()
        self._notify("cuts", "plot", "rows", "status", "macro", "history")
        return name

    def cut_to_selection(self, name: str | None = None) -> str | None:
        """*Cut to this range*: keep ``low <= x && x < high`` of the plotted expression, named
        after it (``m range``) unless named; the selection clears.

        A rectangle dragged on a picture of two expressions is two half-open conditions, each
        on its own axis and each in the spelling a dragged range already writes: ``0 <= m &&
        m < 6.5 && 20 <= pt && pt < 80`` is one cut of the box and not two cuts the reader has
        to keep in step.
        """
        if self.viewer is None:
            self._say(NO_FILE)
            return None
        if not self._expression:
            self._say(NO_EXPRESSION)
            return None
        chosen, kept = self._selection_cut(name)
        if chosen is None:
            return None
        before = self._snapshot()
        self._selection = None
        self._unbox()  # the drag has become a cut, and the rectangle it was goes with it
        return self._added(self.viewer, chosen, kept, before)

    def _selection_cut(self, name: Any) -> tuple[str | None, str]:
        """The name and the cut a selection stands for, saying why when nothing is selected."""
        box = self.box_selection
        if box is not None:
            across, up = self.axes[0], self.axes[1]
            both = f"{cut_text(across, *box.across)} && {cut_text(up, *box.up)}"
            return str(name or "").strip() or f"{across} and {up} box", both
        if self._selection is None:
            self._say(NO_SELECTION)
            return None, ""
        return (
            str(name or "").strip() or f"{self._expression} range",
            cut_text(self._expression, *self._selection),
        )

    def switch(self, name: str, on: bool) -> None:
        """A cut row's switch."""
        self.switching(name, on).run()

    def switching(self, name: str, on: bool) -> Making[None]:
        """The same switch as a job: no read at all, because the cut's mask is kept already."""
        return self._starting(Making(
            f"Switching {name}", bench=self,
            make=lambda: self._edit(lambda viewer: viewer.enable(str(name), bool(on))),
            expressions=reads_nothing, detail=str(name)))  # fmt: skip

    def edit_cut(self, name: str, expression: str | None = None,
                 new_name: str | None = None) -> None:
        """Change a kept cut's expression or name where it stands."""
        self.editing(name, expression, new_name).run()

    def editing(self, name: str, expression: str | None = None,
                new_name: str | None = None) -> Making[None]:  # fmt: skip
        """The same edit as a job: a new expression's branches read, then the cut changed.

        A cut whose expression is edited is counted again to see that it reads, and the read of
        the branches it names is what that count is answered from.
        """
        return self._starting(Making(
            f"Editing {name}", bench=self,
            make=lambda: self._edit(lambda viewer: self._edited(viewer, name, expression,
                                                                new_name)),
            expressions=lambda: () if expression is None
            else self._branches_of(expression),
            detail=str(expression or new_name or name)))  # fmt: skip

    def _edited(self, viewer: Any, name: str, expression: str | None,
                new_name: str | None) -> None:
        """Change one cut in place: its place in the flow is the cut's own, so a rename must
        not move it, and an expression that does not read is refused before it replaces one."""
        held = self._kept(viewer, name)
        wanted = held.name if new_name is None else str(new_name).strip() or held.name
        if wanted != held.name and any(one.name == wanted for one in viewer.cuts):
            raise UnsupportedFeatureError(
                f"a cut called {wanted!r} is already kept, so renaming {name!r} to it would make "
                "two cuts of one name; choose another name"
            )
        if expression is not None:
            viewer.scratch = str(expression)
            counted(viewer)
            viewer.scratch = ""
        held.name = wanted
        held.expression = held.expression if expression is None else str(expression)

    def _kept(self, viewer: Any, name: str) -> Any:
        """The kept cut called ``name``, refused in a sentence naming the ones that are."""
        for one in viewer.cuts:
            if one.name == str(name):
                return one
        raise UnsupportedFeatureError(
            f"no cut called {name!r} is kept; the cuts kept are "
            f"{', '.join(repr(one.name) for one in viewer.cuts) or 'none yet'}"
        )

    def remove_cut(self, name: str) -> None:
        """Remove a kept cut."""
        self._edit(lambda viewer: viewer.remove(str(name)))

    def move_cut(self, name: str, index: int) -> None:
        """Move a kept cut to ``index`` in the order the flow reads in."""
        self._edit(lambda viewer: viewer.move(str(name), self._place(viewer, index)))

    def _place(self, viewer: Any, index: Any) -> int:
        """Where a moved cut lands: inside the list, so that a drop past the end is the end."""
        return max(0, min(int(index), len(viewer.cuts) - 1))

    def _edit(self, action: Callable[[Any], None]) -> None:
        """One change to the cut list, snapshotting before it and answering a refusal with a
        sentence: a typo in a cut must not be a dialog the window cannot dismiss."""
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return
        before = self._snapshot()
        try:
            action(viewer)
        except _MISTAKES as why:
            self._restore(before)
            self._refused(str(why))
            return
        self._remember(before)
        self._refit()
        self._ensure_cut()
        self._notify("cuts", "plot", "rows", "status", "macro", "history")

    def _ensure_cut(self) -> None:
        """Read the live selection's own branches once, so that its mask costs no read."""
        self._ensure(self.viewer, self._cut_branches())

    def _cut_branches(self) -> tuple[str, ...]:
        """The branches the live selection reads: what a mask of it is worked out from."""
        viewer = self.viewer
        if viewer is None:
            return ()
        return self._keep.branches(viewer, viewer.cut)

    def _ensure(self, viewer: Any, expressions: Sequence[str]) -> None:
        """Read every expression not held yet, a chunk at a time, and keep it: one pass at most."""
        if viewer is None:
            return
        wanted = [one for one in dict.fromkeys(str(entry).strip() for entry in expressions)
                  if one and self._keep.column(viewer, one) is None
                  and keepable(viewer, one, self._keep)]  # fmt: skip
        if not wanted:
            return
        try:
            Reading(viewer, wanted, self._keep).run()
        except _MISTAKES:
            pass  # what cannot be read is said by the draw that needed it, in its own words

    def _selected_values(self, viewer: Any, names: Sequence[str],
                         live: str) -> dict[str, Any] | None:  # fmt: skip
        """``names`` under ``live``, from the values kept: what a region's count is read off.

        Nothing when a column is not held, which is when ``Columns`` reads the tree itself: the
        same read, and the one place a region marked on an expression nobody has plotted still
        costs a pass.
        """
        return self._keep.values(viewer, names, live)

    def _live_texts(self) -> tuple[str, ...]:
        """The cuts the live selection is made of, in the order the flow reads them.

        The selection is these joined with ``&&``, so its answer is their masks anded: keeping
        them one at a time is what makes switching one off, moving it down the flow or changing a
        number in it a different conjunction rather than a new read.
        """
        viewer = self.viewer
        if viewer is None:
            return ()
        kept = tuple(one.expression for one in viewer.cuts if one.enabled)
        return (*kept, viewer.scratch) if viewer.scratch.strip() else kept

    def cut_rows(self) -> list[CutRow]:
        """The kept cuts as the list shows them, each counted from the masks kept.

        Every number in the list is a count of the entries a selection keeps, so that a cut
        switched off still says what it *would* keep of what the ones above it left. A count of a
        mask, or of the conjunction of a few, costs no pass over the file: the list of ten cuts is
        ten ands over arrays already in memory.
        """
        viewer = self.viewer
        if viewer is None:
            return []
        total = int(viewer.entries)
        above: tuple[str, ...] = ()
        rows = []
        for cut in viewer.cuts:
            given = self._passing(viewer, above)
            with_this = (*above, cut.expression)
            would = self._passing(viewer, with_this)
            rows.append(CutRow(cut.name, cut.expression, cut.enabled, would,
                               would / given if given else 0.0,
                               would / total if total else 0.0))
            if cut.enabled:
                above = with_this
        return rows

    def _passing(self, viewer: Any, texts: Sequence[str]) -> int:
        """How many entries a selection of these cuts keeps, zero when it cannot be counted at all.

        Zero is what a cut that does not read keeps, which is the rule the cut list has always
        followed: a row whose expression the tree cannot read says nothing rather than raising a
        dialog the window cannot dismiss.
        """
        if len(texts) == 1:
            known = self._keep.counted_cut(viewer, texts[0])
            if known is not None:
                return known  # a count that has been made is the same number as one made again
        mask = self._keep.passing(viewer, texts) if numeric(viewer) else None
        if mask is not None:
            return mask.count
        try:
            return counted(viewer, join(list(texts)))[0]
        except _MISTAKES:
            return 0

    def check(self) -> CutCheck:
        """What the live selection keeps, for the status bar, from the masks kept."""
        viewer = self.viewer
        if viewer is None:
            return self._check_refused(NO_FILE)
        texts = self._live_texts()
        if len(texts) == 1:
            known = self._keep.counted_cut(viewer, texts[0])
            if known is not None:
                # A count that has been made is the number the status bar asks for, and asking the
                # engine for it again is a pass over the tree for a sentence.
                return CutCheck(ok=True, passed=known, total=int(viewer.entries))
        mask = self._keep.passing(viewer, texts) if numeric(viewer) else None
        if mask is None:
            return self._checked(viewer)
        return CutCheck(ok=True, passed=mask.count, total=int(viewer.entries))

    def _checked(self, viewer: Any) -> CutCheck:
        """The engine's own count, for what the masks cannot answer in the engine's words."""
        try:
            passed, total = counted(viewer)
        except _MISTAKES as why:
            return CutCheck(ok=False, total=viewer.entries, message=str(why))
        return CutCheck(ok=True, passed=passed, total=total)

    def n_minus_one(self, name: str) -> PlotData:
        """The plotted expression under every enabled cut but ``name``, the region ``name``
        keeps shaded - what that one cut does."""
        return self.dropping(name).run()

    def dropping(self, name: str) -> Making[PlotData]:
        """*N-1* as a job: the picture with one cut dropped, counted from the masks kept.

        Nothing is read unless a branch nobody has plotted is in another cut: the masks of three
        cuts are three arrays already in hand, and the picture is one and of them.
        """
        return self._starting(Making(f"Dropping {name}", bench=self,
                                     make=lambda: self._without_picture(name),
                                     expressions=reads_nothing, detail=str(name)))

    def _without_picture(self, name: str) -> PlotData:
        """The picture itself, or the sentence saying why one of its cuts cannot be dropped.

        Everything the picture needs is made inside the one refusal, the outline before the cut
        included: N-1 of a picture of two expressions draws that outline on the picture's own
        binning, which the engine refuses as a binning of one axis, and a refused gesture is a
        sentence in Messages rather than a raise in a window.
        """
        if self.viewer is None:
            return self._empty(NO_FILE)
        if not self._expression:
            return self._empty(NO_EXPRESSION)
        try:
            drawn = self._without(name)
            bands = self._kept_range(name)
            return PlotData(
                title=self._expression, x_label=self._expression, bars=self._bars_of(drawn),
                bands=bands, log_y=self._log_y, entries=int(drawn.selected),
            )
        except _MISTAKES as why:
            return self._empty(str(why))

    def _without(self, name: str) -> Any:
        """The picture with one cut left out, from the masks kept: an and of the others.

        N-1 asks what the *other* cuts leave, so it is the conjunction of their masks and not a
        new selection: three cuts on three branches cost three ands, and the same branch read
        once answers for all of them.
        """
        viewer = self.viewer
        self._kept(viewer, name)  # a cut nobody kept is refused before anything is drawn
        texts = tuple(one.expression for one in viewer.cuts
                      if one.enabled and one.name != str(name)) + (
            (viewer.scratch,) if viewer.scratch.strip() else ())  # fmt: skip
        booked = self._bins if self._low is None else (self._bins, self._low, self._high)
        made = self._keep.drawn(viewer, self._expression, texts, bins=booked,
                                selection=join(list(texts)))  # fmt: skip
        if made is not None:
            return made
        return viewer.n_minus_one(
            str(name), self._expression, bins=self._bins, low=self._low,
            high=self._high, record=False,
        )

    def _kept_range(self, name: str) -> tuple[Band, ...]:
        """The range a kept cut keeps, shaded when it is spelled as one and nothing otherwise."""
        ends = range_of(self._expression, self._kept(self.viewer, name).expression)
        return () if ends is None else (Band(ends[0], ends[1], "window"),)

    # -- regions ---------------------------------------------------------------------------

    @property
    def regions(self) -> tuple[MarkedRegion, ...]:
        """The regions marked on the plotted expression, in the order they lie along the axis.

        A region belongs to its expression and not to the picture it was dragged on, so two side
        bands marked on ``mass`` are still there when another column is drawn and ``mass`` comes
        back: the study is of the column, and the column has not changed. A picture of two
        expressions has two axes, and the regions of both are its own - marked on ``mass`` they
        are bands shaded across it, on ``time`` they are stripes over it - which is what makes a
        region follow from picture to picture wherever its column is drawn.
        """
        viewer = self.viewer
        if viewer is None or not self._expression:
            return ()
        return _shapes.bands_of(self.axes, viewer.session.regions)

    @property
    def shapes(self) -> tuple[MarkedShape, ...]:
        """The shapes marked on this picture of two expressions, in the order they were made.

        A shape is kept with the pair of expressions the picture was drawn from, because a
        rectangle is not two halves of two other shapes: drawn again, the pair brings its regions
        back with it, and drawn as one of the two alone it brings them back as the entries inside
        them, over the picture.
        """
        viewer = self.viewer
        if viewer is None or not self._expression:
            return ()
        return tuple(viewer.session.shapes.get(self._expression, ()))

    def _carried(self) -> tuple[MarkedShape, ...]:
        """The shapes marked on another picture, whose entries this one draws over itself.

        A region follows from picture to picture: the bands of an expression that is on no axis
        are drawn over the picture in amber, and a rectangle is the same promise made of two
        expressions - its entries are the selection, so they are counted, written into the region
        line and projected, from one read that holds this picture's column and the two the shape
        was drawn on.
        """
        viewer = self.viewer
        if viewer is None or not self._expression:
            return ()
        return _shapes.carried(viewer.session.shapes, self._expression)

    def _probes(self) -> tuple[tuple[tuple[str, MarkedRegion], ...], tuple[MarkedShape, ...]]:
        """The regions this picture answers for: the bands of every marked column, every shape.

        One answer, asked for by the region line's cut and count, by the amber overlay and by the
        margins, so that the four of them cannot disagree about what is marked: the bands of the
        two axes and of any other expressed column, then the shapes drawn here and those of any
        other pair - each with the expression it is a region of, which is what a cut has to name.
        """
        return self._live_pairs(), (*self.shapes, *self._carried())

    def add_shape(self, kind: str, x: Any, y: Any,
                  name: str | None = None) -> MarkedShape | None:  # fmt: skip
        """Mark a region of two axes: the drag's rectangle, the ellipse inside it, a polygon.

        The shape follows from how the mouse was used and not from a tool chosen first, so this
        is the one verb every one of them arrives by: ``x`` and ``y`` are the corners the gesture
        covered, and the kind says which region those corners stand for.
        """
        if self.viewer is None:
            self._refused(NO_FILE)
            return None
        axes = self.axes
        if len(axes) < 2:
            self._refused(
                f"{self._expression or 'the plot'} draws one axis and a shape is a region of two "
                "· drag across the plot to mark a band of its axis, or draw a second expression "
                "up the y axis"
            )
            return None
        found = self._reshaped(
            lambda held: (*held, _shapes.made(held, kind, x, y, axes[0], axes[1], name,
                                              self._names()))
        )
        return None if found is None else found[-1]

    def add_band(self, axis: str, low: float, high: float,
                 name: str | None = None) -> MarkedRegion | None:  # fmt: skip
        """Mark ``[low, high)`` of one axis of the picture: a drag along that axis's scale.

        It is a region of that column like any other, because that is what it is: a band of the
        x axis of a heat map is two side bands on ``mass`` seen from a picture that also shows
        ``time``, and keeping it keeps the cut it writes.
        """
        if self.viewer is None:
            self._refused(NO_FILE)
            return None
        if str(axis) not in ("x", "y"):
            self._refused(
                f"{axis!r} is not an axis of a picture · mark a band of 'x', across, or of 'y', "
                "up the page"
            )
            return None
        at = 0 if str(axis) == "x" else 1
        if at >= len(self.axes):
            self._refused(
                f"{self._expression or 'the plot'} has no axis up the page to mark a band of · "
                "draw a second expression up the y axis, or mark a band of 'x'"
            )
            return None
        found = self._noted(
            self.axes[at],
            lambda held: _regions.added(held, low, high, name or self._free_name()),
        )
        return _covered(found, low, high)

    def move_shape(self, name: str, x: Any, y: Any) -> None:
        """Move or resize the shape called ``name``, keeping its name and its kind."""
        self._reshaped(lambda held: _shapes.moved(held, name, x, y))

    def add_region(self, low: float, high: float,
                   name: str | None = None) -> MarkedRegion | None:  # fmt: skip
        """Mark ``[low, high)`` on the plotted expression: a drag across the plot, and a gesture.

        A region dragged over one already marked joins it and takes its name, because two
        overlapping bands are one band drawn twice; a region dragged where nothing is marked is
        named with ``name``, or ``band 1``, ``band 2`` … The region that now covers the drag is
        handed back, which is the one a face draws heavier.
        """
        found = self._remarked(
            lambda held: _regions.added(held, low, high, name or self._free_name())
        )
        return _covered(found, low, high)

    def move_region(self, name: str, low: float, high: float) -> None:
        """Move or resize the region called ``name``, keeping its name however far it grows.

        The region is found where it is kept - under the expression it is a region of, which for
        a picture of two expressions may be either axis - because a band of the scale beside the
        frame is a region of the column up the page and not of the one across it.
        """
        self._noted(
            self._band_expression(name),
            lambda held: _regions.moved(held, name, low, high),
        )

    def rename_region(self, name: str, new_name: str) -> None:
        """Give the region called ``name`` another label; a label is a label, not an identity.

        The same verb renames a shape, because a name is what a reader edits and not what a
        gesture made: one list of named regions, and a name has to be unique in it.
        """
        if self._named_shape(name):
            self._reshaped(lambda held: _shapes.renamed(held, name, new_name, self._unlike(name)))
            return
        if not self._marked(name):
            self._refused(_no_region(name, self._names()))
            return
        self._noted(
            self._band_expression(name),
            lambda held: _regions.renamed(held, name, new_name, self._unlike(name)),
        )

    def remove_region(self, name: str) -> None:
        """Take the region called ``name`` off the plot, whether it is a band or a shape."""
        if self._named_shape(name):
            self._reshaped(lambda held: _shapes.without(held, name))
            return
        if not self._marked(name):
            self._refused(_no_region(name, self._names()))
            return
        self._noted(
            self._band_expression(name), lambda held: _regions.without(held, name)
        )

    def clear_regions(self) -> None:
        """Escape: every region this picture answers for goes, bands and shapes alike.

        One gesture and not two, because a reader who presses Escape twice expects to be back in
        the window they had rather than half back: the snapshot is of the picture before anything
        went, and what undo puts back is all of it. What goes is what the region line was counting -
        the bands of every marked column, and the shapes, including the ones another picture marked
        and this one is drawing over itself in amber, since a reader pressing Escape is looking at
        them and means them.
        """
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return
        if not self._expression:
            self._refused(NO_EXPRESSION)
            return
        pairs, shapes = self._probes()
        if not shapes and not pairs:
            return
        before = self._snapshot()
        for expression in viewer.session.shapes:
            viewer.session.shapes[expression] = []
        for expression, _ in pairs:
            viewer.session.regions[expression] = []
        self._remember(before)
        self._settled()
        self._refit()
        self._notify("plot", "study", "history")

    def mark_peak(self, x: float) -> MarkedRegion | None:
        """Mark the peak the click landed on as one region, named ``peak``.

        The region is the window the same click fits a peak in - the tallest bin near the click,
        its full width at half maximum, and 2.6 of those either side - so that the region a
        reader keeps and the fit they keep are of the same thing.
        """
        try:
            low, high = self._peak_window(x)
        except _MISTAKES as why:
            self._refused(str(why))
            return None
        return self.add_region(low, high, _regions.PEAK)

    @property
    def region_cut(self) -> _regions.Cut:
        """The cut the marked regions stand for, character for character as the line shows it.

        ``(5203 <= mass && mass < 5318) || (5424 <= mass && mass < 5551)``: each region one
        half-open range written as a dragged range is written, joined with ``||``. It is what
        *Keep only these* keeps and what the macro replays - nothing is selected in this window
        that cannot be read as a line of ROOT. A shape writes its own condition, exactly as the
        note spells it - a rectangle and an ellipse are formulas and a polygon is the name of the
        ``TCutG`` it is - and the regions of an expression that is not on an axis are in it too,
        because they are the ones the picture is showing in amber, as are the shapes marked on
        another picture. It is a string that may also be called, so that a face showing it and a
        caller asking for it read the same thing.
        """
        return _regions.Cut(_shapes.region_cut(*self._probes()))

    def marks(self, regions: Sequence[MarkedRegion] | None = None,
              shapes: Sequence[MarkedShape] | None = None) -> Marks:  # fmt: skip
        """What the regions marked on this picture come to: how many, what they hold, their cut.

        One reading of one state, because the line under the pad says all three at once and a
        count taken from one set of regions beside a cut written from another is a line nothing
        can be checked against. The values come from what the picture has already read - a
        region's count is two binary searches into a sorted column, a shape's a comparison over
        arrays in memory - so this costs no pass over the file and can be asked on every movement
        of the mouse.

        ``regions`` and ``shapes`` are the set a drag in flight *would* leave, so that the line
        follows the hand without marking, recording or replaying anything: ``regions`` stand in
        for the bands of the axis across, and ``shapes`` for this picture's own. Everything else
        - the regions marked up the page, those of an expression on no axis, the shapes marked on
        another picture - counts as it is, because a drag changes one thing and not the rest.
        """
        pairs = self._live_pairs() if regions is None else self._standing_in(regions)
        held = ((*self.shapes, *self._carried()) if shapes is None
                else (*shapes, *self._carried()))  # fmt: skip
        return Marks(len(pairs) + len(held), self._entries(pairs, held),
                     _shapes.region_cut(pairs, held),
                     tuple(one.name for one in held if one.kind == _shapes.POLYGON))  # fmt: skip

    def _standing_in(self, regions: Sequence[MarkedRegion]) -> tuple[tuple[str, MarkedRegion], ...]:
        """The regions this picture answers for, with ``regions`` the bands of the axis across.

        A band being dragged is not marked until the button is let go, so the set the drag would
        leave is built on a copy of the session's own: the axis across takes the dragged bands and
        every other expression keeps the ones it has. This is the one substitution
        :meth:`marks` needs, written once, so that the count and the cut a drag shows are read
        from one set of bands and cannot disagree.
        """
        viewer = self.viewer
        if viewer is None or not self._expression:
            return ()
        marked = {**viewer.session.regions, self._band_key: tuple(regions)}
        return _shapes.pairs_of(self.axes, marked)

    def region_entries(self) -> int:
        """The entries the marked regions pass: the cut's own count, and never the bars' sum.

        Exact, from values the picture has already read and never from a new pass over the file:
        a region's count is two binary searches into a sorted column, and a shape's is comparisons
        over arrays in memory. The note's promise beside the region line is that this number is
        the one the footer will say after *Keep only these* - so it is what ``GetEntries`` of
        :attr:`region_cut` answers, and not a sum of the bars the picture happens to draw, which
        puts a bin's entries on one side of an edge that falls inside it. A shape marked on
        another pair of expressions is counted from its own two columns, read in the same pass.
        """
        return self.marks().entries

    def entries_in(self, regions: Sequence[MarkedRegion]) -> int:
        """The count :meth:`region_entries` would give were ``regions`` the axis's own, unmarked.

        The region line reads the count a drag in flight would leave, and a drag is not a step of
        the macro until the button is let go - so the count of a set nobody has marked has to be
        readable without marking it. It is the same exact count from the same kept values as the
        marked ones get, so the number under the mouse is the number the release leaves, and a
        movement of the mouse costs two binary searches and no pass over the file. ``regions``
        stand in for the ones marked on the axis across; every other expression's regions and
        every shape count as they are.
        """
        return self.marks(regions=regions).entries

    @property
    def bands_across(self) -> tuple[MarkedRegion, ...]:
        """The regions marked on the axis across: what a drag under the frame marks.

        A picture of two expressions is marked by dragging along either scale, and which scale a
        region came from is the only thing that says what its ends are ends *of*: a region across
        is a window of the expression on the x axis, and one up the page is a window of the other.
        The region line offers *Keep what lies between* and *Fit the background in them* only for
        two of the first, because a gap between two windows of one column is the side-band study
        and a gap between a window of ``mass`` and one of ``time`` is nothing at all.
        """
        return self._on_axis(0)

    @property
    def bands_up(self) -> tuple[MarkedRegion, ...]:
        """The regions marked on the axis up the page: what a drag beside the frame marks."""
        return self._on_axis(1)

    @property
    def bands_elsewhere(self) -> tuple[MarkedRegion, ...]:
        """The regions of an expression on no axis: the ones this picture draws over itself.

        They are still regions of one column, so two of them are still side bands - of a
        distribution this picture shows over the top of them - which is what makes the same two
        windows a background study before and after another expression is drawn.
        """
        return tuple(marked for _one, marked in self._elsewhere())

    def _on_axis(self, at: int) -> tuple[MarkedRegion, ...]:
        """The regions marked on one of the picture's two axes, across first."""
        viewer = self.viewer
        if viewer is None or not self._expression:
            return ()
        return _shapes.bands_of(self.axes[at:at + 1], viewer.session.regions)  # fmt: skip

    @property
    def marked_elsewhere(self) -> tuple[str, ...]:
        """The expressions whose regions this picture draws over itself, in amber.

        A region belongs to its expression and not to the picture it was dragged on, so the ones
        of a column no axis shows are drawn over the picture as a second histogram - the side-band
        study of any branch without a study. The region line names the column they were marked on
        when it is one of these, because ``2 regions · 18,226 entries in them`` under a picture of
        the lifetime does not say what two regions they are.
        """
        return tuple(dict.fromkeys(one for one, _marked in self._elsewhere()))

    @property
    def overlay_scale(self) -> str:
        """How the amber overlay is scaled: ``entries`` as they are, or ``area`` to the whole."""
        return self._overlay_scale

    def _entries(self, pairs: Sequence[tuple[str, MarkedRegion]],
                 shapes: Sequence[MarkedShape]) -> int:  # fmt: skip
        """How many of the entries shown ``pairs`` and ``shapes`` pass, from the values kept."""
        if not pairs and not shapes:
            return 0
        held = self._read(_shapes.needed(self.axes, pairs, shapes), shapes)
        return _shapes.count(held, pairs, shapes)

    def keep_regions(self, how: str) -> str | None:
        """*Keep only these*, *Cut these out*, *Keep what lies between*: one cut, kept by name.

        The cut is the region line's own text, which is the promise the line makes. The name is
        the expression and which of the three it was, so that the cut list says what was done
        rather than ``cut 3``; keeping it is a gesture like any other and is undone like one.
        """
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        if not self._expression:
            self._say(NO_EXPRESSION)
            return None
        if not any(self._probes()):
            self._say(NO_REGION)
            return None
        try:
            kept, name = self._region_choice(how)
        except _MISTAKES as why:
            self._say(str(why))
            return None
        before = self._snapshot()
        return self._added(viewer, name, kept, before)

    def _region_choice(self, how: str) -> tuple[str, str]:
        """The cut one of the three buttons keeps, and the name it is kept under."""
        said = {
            "only": "regions",
            "out": "outside the regions",
            "between": "between the regions",
        }
        if how not in said:
            raise ValueError(
                f"'{how}' is not one of the three things the region line offers · keep 'only' "
                "these regions, keep what is 'out' of them, or keep what lies 'between' two of them"
            )
        return str(self._one_of(how)), f"{self._expression} {said[how]}"

    def _one_of(self, how: str) -> _regions.Cut:
        """The cut one of the three buttons stands for, as the region line writes it."""
        if how == "between":
            return self._between()
        return self.region_cut if how == "only" else _regions.Cut(f"!({self.region_cut})")

    def _between(self) -> _regions.Cut:
        """The gaps between the bands marked across the picture: the signal window of two of them.

        A shape has no between: two rectangles bound four gaps and not one, and what a reader
        would mean by them is a window they have not dragged.
        """
        held = self.regions
        return _regions.between(self._band_key, held)

    def _remarked(self,
                  action: Callable[[tuple[MarkedRegion, ...]], tuple[MarkedRegion, ...]]
                  ) -> tuple[MarkedRegion, ...] | None:  # fmt: skip
        """One change to the regions marked across the picture: refused, or made and recorded."""
        return self._noted(self._band_key, action)

    def _noted(self, expression: str,
               action: Callable[[tuple[MarkedRegion, ...]], tuple[MarkedRegion, ...]]
               ) -> tuple[MarkedRegion, ...] | None:  # fmt: skip
        """One change to the regions marked on ``expression``, refused or made and recorded.

        By expression and not by picture, because a picture of two expressions can be marked on
        either of them: a drag along the scale under the frame marks ``mass`` and one along the
        scale beside it marks ``time``, and each is kept under the column it is a region of.
        """
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return None
        if not self._expression:
            self._refused(NO_EXPRESSION)
            return None
        before = self._snapshot()
        try:
            held = action(tuple(viewer.session.regions.get(str(expression), ())))
        except _MISTAKES as why:
            self._restore(before)
            self._refused(str(why))
            return None
        viewer.session.regions[str(expression)] = list(held)
        self._remember(before)
        self._refit()
        self._notify("plot", "study", "history")
        return held

    def _reshaped(self,
                  action: Callable[[tuple[MarkedShape, ...]], tuple[MarkedShape, ...]]
                  ) -> tuple[MarkedShape, ...] | None:  # fmt: skip
        """One change to the shapes marked on this picture: refused, or made and recorded.

        Undone like any other gesture, because the shapes are kept in the session with the
        regions: a rectangle dragged on by mistake comes back off with the undo button, and what
        a saved session opens with is what the macro replays.
        """
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return None
        if not self._expression:
            self._refused(NO_EXPRESSION)
            return None
        before = self._snapshot()
        try:
            held = action(self.shapes)
        except _MISTAKES as why:
            self._restore(before)
            self._refused(str(why))
            return None
        viewer.session.shapes[self._expression] = list(held)
        self._remember(before)
        self._settled()
        self._refit()
        self._notify("plot", "study", "history")
        return held

    def _names(self) -> tuple[str, ...]:
        """Every name the picture's regions and shapes have taken, so that the next one is new.

        One list of named regions, so a shape cannot be called what a band is called: the region
        line names them all, and two rows of one name would act on whichever came first.
        """
        viewer = self.viewer
        if viewer is None:
            return ()
        bands = [one.name for marked in viewer.session.regions.values() for one in marked]
        return tuple(bands) + tuple(
            one.name for made in viewer.session.shapes.values() for one in made
        )

    def _marked(self, name: str) -> bool:
        """Whether a band of any marked column is called ``name``: the other way a region is.

        Every marked column and not only the ones on an axis, because the region line names them
        all: a band of an expression this picture does not draw is drawn over it in amber, and a
        reader who sees it there can rename it and take it off from here.
        """
        viewer = self.viewer
        if viewer is None:
            return False
        return any(
            one.name == str(name)
            for marked in viewer.session.regions.values()
            for one in marked
        )

    def _band_expression(self, name: str) -> str:
        """The expression the band called ``name`` is a region of, or the axis across with none.

        A move, a rename and a removal act on one expression's list of regions, and a picture of
        two expressions has two of them: the name is looked up in both. A name that is nowhere
        answers the axis across, which is the list a refusal about it is written against.
        """
        viewer = self.viewer
        marked = {} if viewer is None else viewer.session.regions
        return _shapes.expression_of(marked, name, self._band_key)

    def _unlike(self, name: str) -> tuple[str, ...]:
        """Every name the picture has taken apart from ``name``: what a rename may not use."""
        return tuple(one for one in self._names() if one != str(name))

    def _free_name(self) -> str:
        """The first ``band`` number the picture's regions and shapes have not taken."""
        return _regions.next_name(self.regions, self._names())

    def _named_shape(self, name: str) -> MarkedShape | None:
        """The shape called ``name``, when it is a shape the reader means and not a band."""
        return next((one for one in self.shapes if one.name == str(name)), None)

    def _settled(self) -> None:
        """Let the viewer read the session's polygons by name, as a ROOT session's ``TCutG`` is.

        A polygon's cut is its name, so a kept cut can only read back if the name stands for the
        polygon: the viewer is told, on every change to the shapes, every name the session holds -
        a rectangle marked on another picture is a region this one carries, and the polygon among
        them is named by the cut it writes there too.
        """
        viewer = self.viewer
        if viewer is not None:
            _shapes.register(viewer, _shapes.every(viewer.session.shapes))

    def _live_pairs(self) -> tuple[tuple[str, MarkedRegion], ...]:
        """Every region this picture answers for, each with the expression it was marked on."""
        viewer = self.viewer
        if viewer is None or not self._expression:
            return ()
        return _shapes.pairs_of(self.axes, viewer.session.regions)

    def _read(self, expressions: Sequence[str], shapes: Sequence[MarkedShape] = ()) -> Kept:
        """``expressions`` under the live cut, read once and kept: one pass, and then none.

        The cells a polygon is counted in are worked out here too when there is one to count:
        that is a reading of the entries and not a gesture, so it belongs to the pass that reads
        them, and what follows the mouse is then a lookup and not the making of the grid.

        The values kept are where the read is answered from, and they are handed in with the call
        rather than given to the cache once: a cache holding a method of this workbench would make
        the workbench refer to itself, and a dropped window would keep its file open until the
        collector ran.
        """
        held = self._held.kept(self.viewer, expressions, self._live_cut(), self._selected_values)
        _shapes.grids_of(held, shapes)
        return held

    @property
    def _band_key(self) -> str:
        """The expression a region dragged across this picture is marked on: the axis across."""
        axes = self.axes
        return axes[0] if axes else self._expression

    def set_overlay_scale(self, how: str) -> None:
        """How the entries inside a region are scaled when they are drawn over another picture.

        ``entries`` draws them as they are; ``area`` scales them to the area of everything shown,
        so that two pictures of two selections can be read one against the other. A way of
        looking and not a gesture that changed anything, so it is not part of the history.
        """
        if str(how) not in ("entries", "area"):
            self._refused(
                f"{how!r} is not a way of scaling an overlay · ask for 'entries', which draws "
                "the entries inside the regions as they are, or 'area', which scales them to the "
                "area of everything shown so that two can be compared"
            )
            return
        self._overlay_scale = str(how)
        self._notify("plot")

    def _peak_window(self, x: Any) -> tuple[float, float]:
        """The window a peak at ``x`` is fitted in, read off the bars the pad is showing."""
        bars = self._shown_bars()
        if bars is None:
            raise UnsupportedFeatureError(NO_EXPRESSION)
        centres = (bars.edges[:-1] + bars.edges[1:]) / 2
        return _fits.peak_window(centres, bars.values, float(x))

    def _shown_bars(self) -> Any:
        """The bars of the plotted expression, as the pad last drew them, or ``None``.

        The last of them, because :meth:`_bars_of` puts the distribution before the selection
        first and the one the selection drew last: the fit is of what the selection left.
        """
        bars = self._painted_bars()
        return None if bars is None else bars[-1]

    def _painted_bars(self) -> tuple[Any, ...] | None:
        """The bars the pad is painting, drawn afresh only when the state they were drawn from
        has moved on since: a read of the picture is the picture's own pass over the tree, and a
        gesture answered on every movement of the mouse must not cost one per movement.

        The picture a job is filling comes first, because it is the picture of the state asked
        about and the cache beside it may be one of its earlier tenths.
        """
        if self.viewer is None:
            return None
        filling = self._bars_of_painting()
        if filling is not None:
            return filling[0]
        if self._paint is not None and self._paint[0] == self._paint_state():
            return self._paint[1]
        bars = self.plot_data.bars
        return tuple(bars) if bars else None

    def _paint_state(self) -> tuple[Any, ...]:
        """Everything the bars are drawn from, as one value to compare: the expression, the cut
        it is drawn under, the binning the boxes gave, and which stored object is shown if one
        is. Two states that agree draw the same bars, so bars drawn under one answer for the
        other.
        """
        viewer = self.viewer
        return (self._current, self._expression, "" if viewer is None else viewer.cut,
                self._bins, self._low, self._high, id(self._shown))  # fmt: skip

    # -- studies ---------------------------------------------------------------------------

    def explore(self, stand: str = functions.DEFAULT_STAND,
                also: str = "") -> tuple[_fits.Attempt | _surfaces.Tile, ...]:  # fmt: skip
        """Every function of the explorer's table fitted to the bins inside the regions, or to
        what is shown when there are none: the tiles' answers, cheapest first.

        Nothing is recorded, nothing is notified and nothing is kept: a face may draw nine tiles
        on a turn of the event loop and throw the answers away, which is what makes a panel that
        is *already* fitted the thing a reader meets instead of a menu they must choose from. A
        function that cannot be trusted answers with its reason and no numbers, and the order is
        by how many parameters it has, so the cheap tiles arrive first however slow the rest are.

        A picture of two expressions answers with the two-variable tiles instead - the same idea,
        fitted to the cells - and a picture of three has no two axes for a function of two
        variables and says so in a sentence, which is its one tile. ``stand`` is what a peak is
        offered standing on, which is the panel's own *A peak stands on* menu: on a background
        that falls like an exponential a line cannot describe it, and the tiles then say so until
        the reader chooses the shape the background is. ``also`` is a formula a reader typed into
        the box instead of choosing a tile - ``[0]*exp(-x/[1])``, or a ``TF2``'s own for a flat
        picture - which is one more tile of its own, after the table's because it is not the
        table's.
        """
        return self.exploring(stand, also).run()

    def exploring(self, stand: str = functions.DEFAULT_STAND,
                  also: str = "") -> Exploring:  # fmt: skip
        """The same tiles as a job: one function's fit a step, so the panel fills in.

        What a face draws between the steps is :attr:`tiles` - the tiles made so far, each final,
        and one saying it is pending for every function not tried yet - which is the difference
        between a panel that is being fitted and one that found nothing.
        """
        return self._starting(Exploring(bench=self,
                                        plan=lambda: self._tile_plan(stand, str(also))))

    def _tile_plan(self, stand: str,
                   also: str) -> tuple[tuple[str, Callable[[], Any]], ...]:  # fmt: skip
        """Every tile as a callable of its own, in the order the panel shows them.

        The bins the tiles are fitted to are drawn here, once, and then handed to every fit: nine
        tiles are nine fits of one binning and not nine binnings of the same branch. That drawing
        is the one piece of an explore that cannot be a step of its own - a fit has nothing to
        fit until it is done - so it is the job's first step.
        """
        if self.viewer is None:
            return ()
        if len(self.axes) > 2:
            wrong = _surfaces.unfitted(NO_SURFACE_3D)
            return ((wrong.name, lambda: wrong),)
        if len(self.axes) == 2:
            return self._surface_plan(stand, also)
        return self._one_axis_plan(stand, also)

    def _one_axis_plan(self, stand: str,
                       also: str) -> tuple[tuple[str, Callable[[], Any]], ...]:  # fmt: skip
        """The one-variable tiles: the table fitted to the bins, and the spline last."""
        drawn = self._fit_bars()
        if drawn is None:  # a tree is current and no column is drawn yet
            return ()
        edges, values, occupied = drawn
        spans = _regions.fitted(self.regions) or None
        span_of = (float(edges[0]), float(edges[-1]))
        plan: list[tuple[str, Callable[[], Any]]] = []
        for shape in sorted(functions.FUNCTIONS, key=lambda one: one.npar):
            model = functions.formula(shape, stand)
            plan.append((shape.plain, _fit_of(self._expression, edges, values, span_of,
                                              spans, model, occupied)))  # fmt: skip
        plan.append((functions.SPLINE.plain,
                     lambda: self._spline_tile(edges, values, occupied)))  # fmt: skip
        if also.strip():
            typed = also.strip()
            plan.append((_tile_called(typed), _fit_of(self._expression, edges, values,
                                                      span_of, spans, typed,
                                                      occupied)))  # fmt: skip
        return tuple(plan)

    def _surface_plan(self, stand: str,
                      also: str) -> tuple[tuple[str, Callable[[], Any]], ...]:  # fmt: skip
        """The two-variable tiles: every function of the plane's table fitted to the cells.

        The cells are the picture's own - the same binning a face is painting - and the fits are
        made to the cells inside the marked shapes when there are any, which is the two-axis
        counterpart of fitting inside one-axis regions. They are ordered by how many parameters
        they carry, so that a plane arrives before a tilted Gaussian.
        """
        try:
            models = _surfaces.offered(stand)
        except ValueError as why:
            wrong = _surfaces.unfitted(str(why))
            return ((wrong.name, lambda: wrong),)
        cells = cells_of(self._surface_draw())
        box = self._surface_box(cells)
        marked = self.shapes
        plan: list[tuple[str, Callable[[], Any]]] = []
        for shape, model in sorted(models, key=lambda one: _surfaces.size(*one)):
            plan.append((_surfaces.tile_name(model, shape),
                         _surface_of(self._expression, cells, box, marked, model)))  # fmt: skip
        if also.strip():
            typed = also.strip()
            plan.append((_surfaces.tile_name(typed, _surfaces.shape_in(typed)),
                         _surface_of(self._expression, cells, box, marked, typed)))  # fmt: skip
        return tuple(plan)

    def _surface_draw(self) -> Any:
        """The picture's own cells, drawn at the binning the chart is painted with."""
        return self._draw(self._expression, bins=self._booked(bins_of(self._chosen_chart())))

    def _surface_box(self, cells: Cells) -> _surfaces.Box:
        """The box the cells cover, which is the box every two-variable fit is made over.

        All of it, and not the run each axis holds anything in: a flat picture's cells are what is
        shown, and a box cut back to the occupied ones pins a peak's centre against the edge of it
        as soon as the peak stands near that edge.
        """
        across, up = cells.x_edges, cells.y_edges
        return ((float(across[0]), float(across[-1])), (float(up[0]), float(up[-1])))

    def _spline_tile(self, edges: Any, values: Any,
                     occupied: tuple[float, float] | None) -> _fits.Attempt:  # fmt: skip
        """The spline tile, fitted to what the other tiles are fitted to.

        It is the tenth tile and the only one that is not a ``TFormula``: a spline stands for the
        whole distribution - it is not a peak on anything, so *A peak stands on* does not change
        it - and how many knots it has is the reader's answer, found from the bins until they
        move the slider.
        """
        return _splines.attempt(
            self._expression, edges, values, (float(edges[0]), float(edges[-1])),
            _regions.fitted(self.regions) or None, self.spline_knots,
            self._spline_order, occupied)  # fmt: skip

    @property
    def spline_knots(self) -> int:
        """How many knots the spline tile is fitted with.

        The reader's own number once they have chosen one, and until then the fewest that
        describe the bins: the smallest count from three upward whose fit has a chi-square
        probability above one per cent, never more than a knot per fitted bin, and - when no
        count reaches that - the count with the best probability. No fixed number is right: a
        dozen evenly spread knots draw a smooth background well and a narrow peak badly.
        """
        if self._spline_count is not None:
            return int(self._spline_count)
        return self._spline_picture()[0]

    def _spline_picture(self) -> tuple[int, int]:
        """How many knots the bins ask for, and how many bins there are, for this picture.

        Both are found together and remembered while the picture stands, because finding the
        count is a search - one linear solve for every count from three upward - and a slider
        asked for its ends, the tile asked for its curve and the reader asking how many knots
        there are are all the same question about the same bins.
        """
        here = (self._paint_state(), self._spline_order,
                _regions.fitted(self.regions))  # fmt: skip
        if self._spline_found is not None and self._spline_found[0] == here:
            return self._spline_found[1], self._spline_found[2]
        counts = _spline_counts(self._fit_bars(), self._spline_order,
                                _regions.fitted(self.regions))  # fmt: skip
        self._spline_found = (here, counts[0], counts[1])
        return counts

    @property
    def spline_kind(self) -> str:
        """The order the spline tile is fitted with, in the word a reader chooses it by.

        A face shows it beside the knot count - the tile's context menu's *cubic* or *quintic* -
        and a session saved with a quintic reopens showing a quintic.
        """
        return _splines.kind_of(self._spline_order)

    @property
    def spline_knot_limits(self) -> tuple[int, int]:
        """The fewest and the most knots a spline may be fitted with here, both ends included.

        Three at the low end, because a spline of one interval cannot bend anywhere, and one
        knot per fitted bin at the high end: more knots than bins would leave a knot standing on
        no bin at all, and a knot per bin is the spreadsheet's line through every point - a fit
        with nothing left over, which the tile says in words rather than with a ratio.
        """
        return (_splines.LEAST, max(_splines.LEAST, self._spline_picture()[1]))

    def set_spline_knots(self, count: int | None = None) -> None:
        """Fit the spline with ``count`` knots, or with as many as the bins ask for (``None``).

        Moving the slider refits as it moves: the tile beside it is drawn again by whoever listens
        for ``plot``, and a spline that is already kept is fitted again here - as a fit to what is
        shown, exactly as a typed cut fits a kept peak again. A count the bins cannot hold is a
        sentence and no change, because a slider that silently did nothing would be a control a
        reader cannot trust.
        """
        self.splining(count=count).run()

    def set_spline_kind(self, kind: str = "cubic") -> None:
        """Make the spline cubic (ROOT's ``TSpline3``) or quintic (``TSpline5``), and refit it.

        A cubic keeps three derivatives continuous between its knots and a quintic five, so a
        quintic follows a sharp turn in the bins more closely and a cubic of the same count is the
        gentler line a background is read with. The order is part of the fit and not of the
        picture, which is why it is kept beside the knot count and saved with the session.
        """
        self.splining(kind=kind).run()

    def splining(self, count: int | None = None, kind: str = "") -> Making[None]:
        """Choosing a spline's knots, or its order, as a job: the search, then the refit.

        The search for the fewest knots that describe the bins is one linear solve per count from
        three upward, and it is not cut into a step each: ``_splines.found`` answers the count it
        found and not the candidates it tried, so a step of this job is the whole search and the
        refit together - a millisecond on a picture of a hundred bins, which is why nothing here
        needs to be dropped halfway. A count the bins cannot hold is still a sentence at once.
        """
        if kind and count is not None:
            raise UnsupportedFeatureError(
                "a spline's order and its knot count are chosen one at a time · ask for 'kind' or "
                "for 'count', and the other follows from what is fitted"
            )
        if kind:
            return self._starting(Making(f"Fitting a {kind} spline", bench=self,
                                         make=lambda: self._kind_set(kind),
                                         expressions=self._read_for_the_plot,
                                         detail=str(kind)))
        label = "Choosing the spline's knots"
        return self._starting(Making(label, bench=self, make=lambda: self._knots_set(count),
                                     expressions=self._read_for_the_plot, detail=label))

    def _knots_set(self, count: int | None) -> None:
        """The knot count chosen: refused in a sentence, or fitted again at that many."""
        low, high = self.spline_knot_limits
        wanted = _splines.LEAST if count is None else self._whole(count, low, high)
        if wanted is None:
            return
        self._spline_count, self._spline_found = None if count is None else wanted, None
        self._refit_spline()
        self._notify("plot", "study")

    def _kind_set(self, kind: str) -> None:
        """The order chosen: refused in a sentence, or fitted again with that order."""
        try:
            order = _splines.order_of(kind)
        except ValueError as why:
            self._refused(str(why))
            return
        self._spline_order, self._spline_found = order, None
        self._refit_spline()
        self._notify("plot", "study")

    def _whole(self, count: Any, low: int, high: int) -> int | None:  # fmt: skip
        """``count`` as a whole number of knots inside ``low .. high``, or a sentence and nothing.

        A slider that silently did nothing would be a control a reader cannot trust, so a count
        the bins cannot hold is said in words and leaves the number that was there.
        """
        try:
            wanted = int(count)
        except (TypeError, ValueError):
            self._refused(
                f"a spline has a whole number of knots and {count!r} is not one · choose a "
                f"number between {low} and {high}"
            )
            return None
        if low <= wanted <= high:
            return wanted
        self._refused(
            f"a spline has between {low} and {high} knots here, one on every fitted bin at "
            f"most, and {wanted} was asked for · choose a number inside that range, or ask for "
            f"more bins"
        )
        return None

    def _refit_spline(self) -> None:
        """Fit a kept spline again, because how many knots it has or what order it is has moved."""
        if self._last_fit is not None and _splines.is_spline(self._last_fit[0]):
            self._refit()

    def fit(self, model: str) -> StudyResult:
        """*Fit*: ``model`` is a menu label or a ROOT formula; the range is the selection, else
        the axis. Recorded. A flat picture of two expressions fits a ``TF2`` to its cells."""
        return self.fitting(model).run()

    def fitting(self, model: str) -> Making[StudyResult]:
        """The same fit as a job: the values it needs read a chunk at a time, then the fit.

        The minimisation itself is one step, and it is the one step of this window that cannot be
        cut smaller: Minuit is called once and has no way to be asked for a slice of itself. It is
        bounded by the fitter's own clock - a quarter of a second and the tile says it does not
        fit - so what a face waits for is bounded, and ``detail`` names the function meanwhile.
        """
        return self._starting(Making(
            f"Fitting {model}", bench=self, make=lambda: self._studied(self._fit_made(model)),
            expressions=self._read_for_the_plot,
            detail=f"{model} of {self._expression or 'nothing'}"))  # fmt: skip

    def fitting_at(self, x: float, model: str = "gaus",
                   y: float | None = None) -> Making[StudyResult]:  # fmt: skip
        """*A Gaussian peak here* as a job: the reads, then the window found and fitted."""
        return self._starting(Making(
            f"Fitting {model} here", bench=self,
            make=lambda: self._studied(self._clicked_made(x, model, y)),
            expressions=self._read_for_the_plot,
            detail=f"{model} of {self._expression or 'nothing'}"))  # fmt: skip

    def _fit_made(self, model: str) -> Callable[[], StudyResult]:
        """What *Fit* does once its values are read: a ``TF2`` to the cells, else to the bars."""
        if self._two_axes:
            return lambda: self._fitted_surface(model, label=str(model))
        return lambda: self._fitted(model, self._fit_span(), label=str(model))

    def _clicked_made(self, x: Any, model: str, y: Any) -> Callable[[], StudyResult]:
        """What a click on the data does once its values are read."""
        if self._two_axes:
            return lambda: self._clicked_surface(x, y, model)
        return lambda: self._clicked_fit(x, model)

    def _read_for_the_plot(self) -> list[str]:
        """The expressions a study reads: the plot's axes and the branches its cut names."""
        return [*self.axes, *self._cut_branches()]

    def _read_for_the_picture(self) -> list[str]:
        """The expressions a picture reads: the one it is drawn as, and its cut's branches.

        The expression as the plot holds it and not its axes one by one, because that is the
        column the draw itself asks the kept values for - ``_ready`` read exactly this list before
        there were jobs, and a picture whose read had been split into its parts would keep columns
        under names no draw of it ever asks for.
        """
        return [self._expression, *self._cut_branches()]

    @property
    def _two_axes(self) -> bool:
        """Whether what is drawn is a flat picture of two expressions, whose cells a ``TF2``
        describes.

        A picture of three is a cloud in space and a profile is a mean per bin across: what is
        fitted on two axes is the cells of a heat map, of boxes, of contours, of a lego, of a
        surface or of a scatter, and a ``TF2`` describes the first five of those alike.
        """
        return self.viewer is not None and len(self.axes) == 2

    def _fitted_surface(self, model: str, record: bool = True, label: str | None = None,
                        bins: Any = None) -> StudyResult:  # fmt: skip
        """One function of two variables fitted to the cells, and kept.

        A fit that cannot be trusted is a refusal with its reason and no numbers anywhere; a fit
        that can is the surface's contours on the picture at the heights one, two and three sigma
        of a Gaussian hold, the pulls of what it leaves over as a map of cells, its figures in the
        statistics box, and a card that lists every parameter with its error under the shape's own
        name, the entries under the peak, and for a tilted Gaussian the correlation it found.
        ``bins`` re-draws the expression inside a clicked window, as a clicked peak's is re-drawn
        on one axis: a picture binned to show the whole plane holds four cells of a peak a
        three-hundredth of it wide, and no fit of a peak is made in four cells.
        """
        text = _surfaces.model_of(model)
        drawn, tried = self._attempted_surface(text, bins)
        if not tried.ok:
            raise UnsupportedFeatureError(
                f"{tried.name} does not fit {self._expression} here · {tried.reason}"
            )
        if record:
            self._record_surface(tried, drawn)
        self._last_fit = (text, (0.0, 0.0), bins)
        return self._kept_surface(tried, drawn, label)

    def _attempted_surface(self, text: str, bins: Any = None) -> tuple[Any, _surfaces.Tile]:
        """One try at a two-variable fit: the histogram it was made on, and what came of it.

        ``bins`` is a clicked window's own binning, x first, and a fit made at it is a fit of the
        entries inside that window - marked shapes still apply, as they do to a clicked peak on one
        axis, because a region a reader drew round a peak is a region of the same picture.
        """
        drawn = self._surface_draw() if bins is None else self._draw(self._expression, bins=bins)
        cells = cells_of(drawn)
        return drawn, _surfaces.attempt(self._expression, cells, self._surface_box(cells),
                                        self.shapes, text)  # fmt: skip

    def _kept_surface(self, tried: _surfaces.Tile, drawn: Any,
                      label: str | None) -> StudyResult:  # fmt: skip
        """The kept two-variable fit as the panel shows it: its card, and what the pad draws.

        There is no study plot: the pad is already the picture of the cells this fit describes, so
        the contours, the pull map and the figures go on to that picture (:meth:`_cells_picture`)
        and the panel is left with the rows a reader compares two studies by.
        """
        found = _surfaces.summary(tried)
        return StudyResult(
            kind="fit", title=f"{label or tried.name} of {self._expression}",
            rows=_surfaces.card(tried), summary=tuple(found.items()), surface_fit=tried,
        )  # fmt: skip

    def _record_surface(self, tried: _surfaces.Tile, drawn: Any) -> None:
        """The kept two-variable fit as the step the macro replays: what, where, and from where.

        The seed and the bounds are recorded because a fit's answer depends on both - ROOT's own
        initialisation of the same ``TF2`` is ``Init2DGaus``, which finds another minimum or
        none - and the box is the one the fit was really made over, so that the ``TH2`` the macro
        books and the cells on the pad are the same cells.
        """
        across, up = drawn.axes[0], drawn.axes[1]
        self.viewer.session.steps.append(
            SurfaceStep(
                expression=self._expression, cut=self.viewer.cut,
                xbins=int(across.nbins), xlow=float(across.low), xhigh=float(across.high),
                ybins=int(up.nbins), ylow=float(up.low), yhigh=float(up.high),
                model=tried.formula, option="B", fit_box=tried.box,
                parameters=tuple(one.value for one in tried.parameters),
                errors=tuple(one.error for one in tried.parameters),
                chi2=tried.chi2, ndf=tried.ndf, initial=tried.started, limits=tried.limits,
                entries=tried.entries, entries_error=tried.entries_error,
            )
        )  # fmt: skip

    def fit_at(self, x: float, model: str = "gaus", y: float | None = None) -> StudyResult:
        """*A Gaussian peak here*: the same fit, in the window a click on the data describes.

        The window is found from the bins and not from the click: the peak's own full width at
        half maximum, 2.6 of those either side. A click that is not on a peak is refused in a
        sentence rather than fitted to a window of noise, which is what a click on a plateau
        would otherwise be. The window is drawn afresh at :data:`CLICK_BINS` bins, because a
        window found on a picture binned three units to the bin holds four bins and no fit of a
        peak can be made in four bins: the click asks a question about sixteen units, and it is
        answered about those sixteen and not about the picture's own grid.

        A click on a flat picture says where it landed on *both* axes, so ``y`` is the second of
        them and the window is the two-variable one :func:`._surfaces.click_window` reads from the
        cells about the point - the note's "A 2-D Gaussian peak here" and "A tilted one here"
        are this call with the names :data:`._surfaces.HERE` carries.
        """
        return self.fitting_at(x, model, y).run()

    def _clicked_surface(self, x: Any, y: Any, model: str) -> StudyResult:
        """The clicked two-variable peak: its window read from the cells, then fitted inside it.

        The window is read from the picture's own cells and the fit is made on the same expression
        drawn again inside that window, as a clicked peak's fit is drawn again on one axis - so
        that the cells are fine enough to resolve the peak and the box is the window and not the
        picture. The formula is the shape standing on the plane (see :func:`._surfaces.clicked`),
        and the step records the window's own binning, which is what the macro replays.
        """
        if y is None:
            raise UnsupportedFeatureError(NO_SECOND_AXIS)
        cells = cells_of(self._surface_draw())
        box = _surfaces.click_window(cells, float(x), float(y))
        bins = tuple((CLICK_BINS, low, high) for low, high in box)
        return self._fitted_surface(_surfaces.clicked(model), label=str(model), bins=bins)

    def _clicked_fit(self, x: Any, model: str) -> StudyResult:
        """The clicked peak's fit, in a binning fine enough to see the peak in.

        A bare peak name is fitted standing on what the explorer says a peak stands on, because
        a peak in a window always has that window's background under it as well: a bare Gaussian
        asked about a peak on a falling background answers with a bell wide enough to cover the
        slope, which is a description of the window and not of the peak.
        """
        low, high = self._clicked(x)
        return self._fitted(model, (low, high), bins=(CLICK_BINS, low, high),
                            formula=functions.formula(model_of(model)),
                            label=str(model))  # fmt: skip

    def _clicked(self, x: Any) -> tuple[float, float]:
        """The window a click at ``x`` fits in, refused in a sentence when no peak is there."""
        return self._peak_window(x)

    def _fit_span(self) -> tuple[float, float]:
        """Where the fit looks: the dragged range, or the axis the picture was booked with."""
        if self._selection is not None:
            return self._selection
        bars = self._shown_bars()
        if bars is None:
            raise UnsupportedFeatureError(NO_EXPRESSION)
        return float(bars.edges[0]), float(bars.edges[-1])

    def _fit_bars(self) -> tuple[Any, Any, tuple[float, float] | None] | None:
        """The plotted expression's bins and where its entries are, or ``None`` for nothing drawn.

        The span the entries occupy is read once here and handed to the fitter, because an axis
        the automatic binning has rounded out is padded past the data and a fit made over the
        padding answers a question about a column that does not exist.

        A picture of two expressions has no one column to read - ``pt:m`` is two columns, and the
        engine's own read of it as one is a formula that does not parse - so that is "nothing to
        fit", the same answer as a picture nothing is drawn on, and the tile or the slider that
        asked says why in its own words instead of raising in a window.
        """
        if self.viewer is None or not self._expression:
            return None
        try:
            bars = self._painted_or_drawn()
            occupied = self._occupied(self._expression)
        except _MISTAKES:
            return None
        return (np.asarray(bars.edges, dtype=float), np.asarray(bars.values, dtype=float),
                occupied)  # fmt: skip

    def _painted_or_drawn(self) -> Bars:
        """The bars of the picture being looked at, without drawing it a second time.

        The explorer fits what is already drawn, and the pad is painting it: the bars it paints
        are the bars a fit is made to, and drawing them again would be a pass over the tree for
        a picture that is on the screen already.
        """
        shown = cast("Bars | None", self._shown_bars())
        if shown is not None:
            return shown
        return bars_of(self._draw(self._expression), "data", self._expression)

    def _occupied(self, expression: str) -> tuple[float, float] | None:
        """Where the drawn expression's entries actually are, or ``None`` for none of them.

        A fit is told this so that it is not asked to describe the padding an axis rounded out to
        round numbers has added. It is two numbers and not a column: they are read from the values
        kept, a slice at a time, and only a column the budget would not hold is read from the tree
        - which is the pass that made an explore of a large tree cost a copy of it.
        """
        viewer = self.viewer
        held = None if viewer is None else self._keep.column(viewer, str(expression))
        if held is not None and held.rows >= int(viewer.entries):
            return occupied(held)
        return _fits.occupied_span(self._columns([expression])[expression])

    def _fitted(self, model: str, span: tuple[float, float], record: bool = True,
                bins: Any = None, formula: str | None = None,
                label: str | None = None) -> StudyResult:  # fmt: skip
        """One function fitted to the bins inside the regions, or to ``span``, and kept.

        A fit that cannot be trusted is a refusal with its reason and no numbers anywhere; a fit
        that can is a curve solid where it was fitted and dashed where it is a prediction, the
        pulls of what it leaves over, its figures in the statistics box, and - over two regions
        and a smooth function - the side-band estimate each gap stands for. ``bins`` re-draws the
        expression finer than the picture shows it, which is what a clicked window needs, and a
        range whose own grid cannot hold the model is drawn again at a fitter's binning: a peak
        one and a half bins wide is not a peak, and a five-parameter sum has nothing to say
        about three bins. ``label`` is what the reader asked for and the card's title repeats -
        the menu's own words, since a card headed "Gaussian" for the menu's "Gaussian +
        exponential" would not say what was fitted.
        """
        text = model_of(model if formula is None else formula)
        spans = _regions.fitted(self.regions)
        if _splines.is_spline(text):
            return self._kept_spline(span, spans, record, bins, label)
        drawn, tried, shown = self._attempted(text, span, bins)
        if not tried.ok and tried.reason == _fits.TOO_FEW and bins is None:
            # The picture's grid cannot hold this model in this range: a window a thirty-fifth
            # of the axis has three bins in it, and three bins are no five-parameter sum. The
            # answer is about the range and not about the grid, so the range is drawn again at
            # a fitter's binning rather than the fit refused for a picture's sake.
            bins = (CLICK_BINS, span[0], span[1])
            drawn, tried, shown = self._attempted(text, span, bins)
        if not tried.ok:
            raise UnsupportedFeatureError(
                f"{tried.name} does not fit {self._expression} here · {tried.reason}"
            )
        if record:
            self._record_fit(tried, drawn, spans)
        self._last_fit = (model, span, bins)
        return self._kept_fit(tried, drawn, span, spans, shown, label)

    def _kept_spline(self, span: tuple[float, float],
                     spans: tuple[tuple[float, float], ...], record: bool,
                     bins: Any, label: str | None) -> StudyResult:  # fmt: skip
        """A spline kept as the fit the panel shows, recorded as the step the macro replays.

        A spline is fitted exactly and in one solve, so there is no finer binning to fall back on
        and no seed to record: what a replay needs is the knots' abscissas and the heights the fit
        found, which is why it is its own kind of step. Its knots stand only inside the regions,
        so across the gap between two side bands the curve is a prediction like any other smooth
        function's - and the estimate the card gives there is made from the knots' covariance.
        """
        drawn, tried, shown = self._attempted_spline(span, bins)
        if not tried.ok:
            raise UnsupportedFeatureError(
                f"{tried.name} does not fit {self._expression} here · {tried.reason}"
            )
        if record:
            self._record_spline(tried, drawn, spans)
        else:
            self._record_spline(tried, drawn, spans, record=False)
        self._last_fit = (functions.SPLINE.plain, span, bins)
        return self._kept_fit(tried, drawn, span, spans, shown, label)

    def _attempted_spline(self, span: tuple[float, float],
                          bins: Any) -> tuple[Any, _fits.Attempt, np.ndarray[Any, Any]]:
        """One try at a spline: the histogram it was made on, what came of it, and the entries."""
        drawn = self._draw(self._expression, bins=bins)
        shown = self._columns([self._expression])[self._expression]
        tried = _splines.attempt(
            self._expression, np.asarray(drawn.edges(), dtype=float),
            np.asarray(drawn.values(), dtype=float), span,
            _regions.fitted(self.regions) or None, self.spline_knots,
            self._spline_order, _fits.occupied_span(shown))  # fmt: skip
        return drawn, tried, shown

    def _attempted(self, text: str, span: tuple[float, float],
                   bins: Any) -> tuple[Any, _fits.Attempt, np.ndarray[Any, Any]]:
        """One try at a fit: the histogram it was made on, what came of it, and the entries."""
        drawn = self._draw(self._expression, bins=bins)
        shown = self._columns([self._expression])[self._expression]
        tried = _fits.attempt(
            self._expression, np.asarray(drawn.edges(), dtype=float),
            np.asarray(drawn.values(), dtype=float), span,
            _regions.fitted(self.regions) or None, text, _fits.occupied_span(shown),
        )
        return drawn, tried, shown

    def _kept_fit(self, tried: _fits.Attempt, drawn: Any, span: tuple[float, float],
                  spans: tuple[tuple[float, float], ...],
                  shown: np.ndarray[Any, Any],
                  label: str | None = None) -> StudyResult:  # fmt: skip
        """The kept fit as the panel shows it: its curve, its pulls, its figures, its estimate.

        The curve is solid where the fit was made and dashed between the regions, where it is
        the background the side bands predict; the pulls are what it leaves over, bin by bin,
        with the bins it was not made to marked so a face draws them hollow; the figures go into
        the statistics box as ``gStyle->SetOptFit`` puts them there, in red, after ROOT's own
        rows, each parameter beside the error the fit put on it, because a number without one
        cannot be compared with another study's; and over two regions and a smooth function each
        gap gets the estimate the study used to be a separate panel for, in the note's own words.
        A fit that is a poor description of its bins says so in a note of its own, which a face
        writes in ``region`` beside ``chi2/ndf`` rather than leaving a reader to judge a number.
        """
        summary = tried.summary()
        return StudyResult(
            kind="fit", title=f"{label or tried.name} of {self._expression}",
            rows=self._fit_card(tried, drawn, spans, shown),
            plot=self._kept_plot(tried, drawn, span, spans, summary),
            summary=tuple(summary.items()),
        )  # fmt: skip

    def _fit_card(self, tried: _fits.Attempt, drawn: Any,
                  spans: tuple[tuple[float, float], ...],
                  shown: np.ndarray[Any, Any]) -> tuple[tuple[str, str], ...]:  # fmt: skip
        """The result card's rows: the fit's parameters and figures, and each gap's estimate.

        A spline's parameters are its knots' heights, which are more of them than a card would
        read as parameters, so its rows are the ones :mod:`~. _splines` writes - a knot per row,
        where it stands and how high - and a formula's are the rows the statistics box has too,
        every parameter under the shape's own name for it and ROOT's number beside it in a sum.
        """
        if tried.spline:
            rows = list(_splines.rows(tried))
        else:
            rows = list(tried.rows())
        widths = (drawn.axes[0].high - drawn.axes[0].low) / drawn.axes[0].nbins
        rows += [(_between(one), _estimated(one))
                 for one in self._gaps(tried, spans, shown, widths)]  # fmt: skip
        return tuple(rows)

    def _kept_plot(self, tried: _fits.Attempt, drawn: Any, span: tuple[float, float],
                   spans: tuple[tuple[float, float], ...],
                   summary: dict[str, float]) -> PlotData:  # fmt: skip
        """The picture a kept fit is drawn on: the bars, the curve, the pulls and the figures.

        The statistics box gets the fit's figures and not its parameters' whole list - a spline's
        forty knot heights belong on the card under the tiles - and the notes keep the three
        numbers a peak study exists to produce, plus the word a poor description is given. Those
        three are repeated in the box's own colour because a reader looks for them first, and
        they carry the card's names so that the picture and the card say one word per number.
        """
        notes = _headlined(tried, summary)
        if tried.poor:
            notes += ((POOR, ""),)
        centres = (np.asarray(drawn.edges(), dtype=float)[:-1]
                   + np.asarray(drawn.edges(), dtype=float)[1:]) / 2  # fmt: skip
        values = np.asarray(drawn.values(), dtype=float)
        drawn_bins = _splines.pulled(tried, centres)
        fitted = tried.fitted if tried.fitted is not None else centres > 0
        return PlotData(
            title=self._expression, x_label=self._expression,
            bars=self._bars_of(drawn),
            curves=(_curved(tried, span, spans),),
            bands=self._selection_band() + self._region_bands(),
            pulls=pulls_of(
                centres[drawn_bins], values[drawn_bins], tried.function, fitted[drawn_bins]
            ),
            log_y=self._log_y, entries=int(drawn.selected), notes=notes,
            stats=self._stats() + _fit_boxed(tried),
            cut=self._live_cut(), chart=self._chosen_chart(),
        )

    def _gaps(self, tried: _fits.Attempt, spans: tuple[tuple[float, float], ...],
              shown: np.ndarray[Any, Any], width: float) -> tuple[_fits.Estimate, ...]:  # fmt: skip
        """The side-band estimate of each gap, for a smooth function fitted over two regions.

        Only a smooth function, because the estimate is what the regions say about the space
        between them: a peak fitted to the regions predicts a peak there and the difference of
        two predictions is not a signal. The observed count is a count of the entries already in
        hand, so the estimate costs no pass over the file.
        """
        if len(spans) < 2 or tried.peak:
            return ()
        return _fits.estimates(
            tried, spans, lambda low, high: int(((shown >= low) & (shown < high)).sum()), width
        )

    def _record_fit(self, tried: _fits.Attempt, drawn: Any,
                    spans: tuple[tuple[float, float], ...]) -> None:  # fmt: skip
        """The kept fit as the step the macro replays: what was fitted, where, and from where.

        The seed and the bounds are recorded because a fit's answer depends on both: a replay
        that let ROOT initialise the same sum would find another minimum and stop being a
        replay. The regions are recorded when there are any, because a ROOT fit takes one range
        and the macro then has to reject the bins between them by hand.

        The range is the one the fit was actually made over and not the axis the picture was
        booked with: an axis the automatic binning has rounded out is padded past the data, and
        the padding holds a handful of entries that the fit leaves out. Handing ROOT the whole
        axis instead answered a mean of 3.4 for a peak at 5.0 - the macro's own histogram had
        the padding the viewer's fit had thrown away - so the range is recorded as it was fitted.
        """
        axis = drawn.axes[0]
        self.viewer.session.steps.append(
            PeakStep(
                expression=self._expression, cut=self.viewer.cut,
                bins=int(axis.nbins), low=float(axis.low), high=float(axis.high),
                model=tried.formula, option="Q B", fit_range=tried.span,
                parameters=tuple(one.value for one in tried.parameters),
                errors=tuple(one.error for one in tried.parameters),
                chi2=tried.chi2, ndf=tried.ndf,
                initial=tried.started, regions=spans or None, limits=tried.bounds,
                body=functions.cpp_of(tried.formula) or "",
            )
        )  # fmt: skip

    def _record_spline(self, tried: _fits.Attempt, drawn: Any,
                       spans: tuple[tuple[float, float], ...],
                       record: bool = True) -> None:  # fmt: skip
        """The kept spline as the step the macro replays: where its knots stand and how high.

        A spline needs no seed and no bounds - the fit is one linear solve, and the heights are
        its whole answer - so what a replay needs is the knots themselves, at full precision, and
        the order of the polynomial between them. The covariance of those heights is recorded when
        there are regions, because the side-band estimate over the gap is a function of it and a
        macro that printed a background without its error would be printing half an estimate.

        A refit - the slider moved, or a cut that changed what is shown - *replaces* the step it
        refits rather than adding another: the reader adjusted a line they had already kept, and a
        macro that replayed the line they adjusted away would not be a replay of the window.
        """
        axis = drawn.axes[0]
        curve = tried.function
        covariance = None
        if len(spans) > 1 and tried.covariance is not None:
            covariance = tuple(tuple(float(one) for one in row) for row in tried.covariance)
        step = SplineStep(
            expression=self._expression, cut=self.viewer.cut,
            bins=int(axis.nbins), low=float(axis.low), high=float(axis.high),
            knots=tuple(float(one) for one in curve.xs),
            heights=tuple(float(one) for one in curve.heights),
            errors=tuple(one.error for one in tried.parameters),
            chi2=tried.chi2, ndf=tried.ndf, fit_range=tried.span, regions=spans or None,
            shape=_splines.kind_of(self._spline_order), covariance=covariance,
        )  # fmt: skip
        self._restepped(step, record)

    def _restepped(self, step: SplineStep, record: bool) -> None:
        """``step`` appended as a new gesture, or put in the place of the spline it refits."""
        steps = self.viewer.session.steps
        last = next((at for at in reversed(range(len(steps)))
                     if isinstance(steps[at], SplineStep)), None)  # fmt: skip
        if record or last is None:
            steps.append(step)
        else:
            steps[last] = step

    def _refit(self) -> None:
        """Fit the kept fit again, because a cut changed what is shown and it is a fit to that.

        A refusal here is not said: the reader is typing a cut character by character, and a
        fit that cannot be trusted halfway through a number would put a sentence in Messages for
        every keystroke. The picture says it instead - no curve, no numbers - and the next cut
        that makes sense brings both back.
        """
        if self._last_fit is None or self._study is None or self._study.kind != "fit":
            return
        model, span, bins = self._last_fit
        try:
            result = (
                self._fitted_surface(model, record=False, label=model, bins=bins)
                if self._two_axes
                else self._fitted(model, span, record=False, bins=bins, label=model)
            )
        except _MISTAKES:
            self._study = StudyResult(kind="none")
            self._overlaid = self._expression
            return
        self._study, self._overlaid = result, self._expression
    def sideband(self, model: str = "expo",
                 sidebands: tuple[tuple[float, float], ...] | None = None) -> StudyResult:
        """*Side band*: the window is the selection, refused in a sentence without one. Recorded."""
        return self.studying("sideband", model, sidebands=sidebands).run()

    def studying(self, kind: str = "sideband", model: str = "expo",
                 sidebands: tuple[tuple[float, float], ...] | None = None,
                 target: str = "") -> Making[StudyResult]:  # fmt: skip
        """One study as a job: the values it reads a chunk at a time, then the study itself.

        ``kind`` is ``sideband`` - the background fitted outside the window and read off it - or
        ``subtract``, which is the same estimate taken off another branch. Both are one read and
        one fit, so a step of either is a chunk of the read or the fitter's own quarter second.
        """
        studies: dict[str, Callable[[], StudyResult]] = {
            "sideband": lambda: self._studied(lambda: self._sided(model, sidebands)),
            "subtract": lambda: self._studied(lambda: self._subtracted(target, model)),
        }
        if kind not in studies:
            raise UnsupportedFeatureError(
                f"{kind!r} is not one of the studies this window makes · study a 'sideband', "
                "which fits the background outside the window, or 'subtract', which takes that "
                "background off another branch"
            )
        return self._starting(Making(
            f"Studying {self._expression or 'nothing'}", bench=self, make=studies[kind],
            expressions=self._read_for_the_plot,
            detail=f"{kind} of {self._expression or 'nothing'}"))  # fmt: skip

    def _sided(self, model: str, sidebands: tuple[tuple[float, float], ...] | None) -> StudyResult:
        """The side-band study itself: the background fitted outside the window, read off it."""
        window = self._window()
        made = self._needs_plot().sideband(
            self._expression, window, model_of(model),
            sidebands=None if sidebands is None else [tuple(one) for one in sidebands],
            bins=self._bins, low=self._low, high=self._high,
        )
        axis = made.histogram.axes[0]
        bands = (Band(window[0], window[1], "window"),
                 *side_bands(window, (float(axis.low), float(axis.high)), sidebands))
        notes = (("signal", number(made.signal)),)
        plot = PlotData(title=self._expression, x_label=self._expression,
                        bars=self._bars_of(made.histogram), bands=bands, log_y=self._log_y,
                        entries=int(made.histogram.selected), notes=notes)
        rows = (("observed", number(made.observed)), ("expected", number(made.expected)),
                ("signal", number(made.signal)), ("model", model_of(model)))
        return StudyResult(kind="sideband", title=f"side band of {self._expression}",
                           rows=rows, plot=plot)

    def subtract(self, target: str, model: str = "expo") -> StudyResult:
        """*Subtract*: ``target`` side-band subtracted in the selected window of the plotted
        expression. Recorded."""
        return self.studying("subtract", model, target=target).run()

    def _subtracted(self, target: str, model: str) -> StudyResult:
        """The subtraction itself: the target in the window, less the background's own share."""
        window = self._window()
        made = self._needs_plot().subtract(
            str(target), self._expression, window, model=model_of(model),
            bins=self._bins, low=self._low, high=self._high,
        )
        plot = PlotData(title=f"{target} in the window less {made.scale:.3g} times the side bands",
                        x_label=str(target),
                        bars=(bars_of(made.histogram, "subtracted", str(target)),),
                        log_y=self._log_y, notes=(("scale", number(made.scale)),))
        rows = (("target", str(target)), ("scale", number(made.scale)),
                ("window entries", number(float(made.signal_region.sum()))),
                ("side-band entries", number(float(made.sideband_region.sum()))))
        return StudyResult(kind="subtract", title=f"{target} with the background taken off",
                           rows=rows, plot=plot)

    def _window(self) -> tuple[float, float]:
        """The window a side-band study reads, refused in a sentence when nothing is dragged."""
        if self._selection is None:
            raise UnsupportedFeatureError(NO_SELECTION)
        return self._selection

    def _needs_plot(self) -> Any:
        """The viewer, refused in a sentence when nothing is drawn."""
        if not self._expression:
            raise UnsupportedFeatureError(NO_EXPRESSION)
        return self.viewer

    def _studied(self, make: Callable[[], StudyResult]) -> StudyResult:
        """One study: refused in a sentence, or made, recorded as a step and drawn over the bars."""
        if self.viewer is None:
            return self._study_refused(NO_FILE)
        before = self._snapshot()
        try:
            result = make()
        except _MISTAKES as why:
            self._restore(before)
            return self._study_refused(str(why))
        self._remember(before)
        self._study, self._overlaid = result, self._expression
        self._notify("plot", "study", "macro", "steps", "history")
        return result

    def compare(self, columns: list[str] | None = None) -> StudyResult:
        """*Compare*: every numeric branch (or ``columns``) before and after the selection,
        most changed first, as small plots."""
        return cast("StudyResult", self.comparing(columns).run())

    def comparing(self, columns: list[str] | None = None) -> Comparing:
        """The same comparison as a job: one branch a step, and the panel fills in.

        A branch's comparison is two draws of that branch, and eighty-one of them in one call is
        a panel that arrives after the window has stopped. One at a time, ``study`` holds the
        branches compared so far, most changed first - which is the order the finished panel is
        in - so a reader sees the branch that moved most before the last one is asked for.
        """
        names = self._compare_names(columns)
        refusal = "" if names else (NO_FILE if self.viewer is None else NO_NUMERIC)
        return self._starting(Comparing(bench=self, names=names, refusal=refusal,
                                        log_y=self._log_y))

    def _compare_names(self, columns: Any) -> list[str]:
        """The branches a comparison covers: those asked for, else every numeric one."""
        viewer = self.viewer
        if viewer is None:
            return []
        if columns is None:
            return numeric(viewer)
        if isinstance(columns, str):
            return [one for one in columns.split(":") if one]
        return [str(one) for one in columns]

    def _compared(self, found: dict[str, Any]) -> StudyResult:
        """A comparison as the study panel shows it: one row and one small plot per branch.

        A comparison records nothing - it is every branch looked at rather than one gesture
        pressed - but it is what the study panel is showing, so the panel reads it back from
        :attr:`study` like the three studies that do record.
        """
        # Most changed first, whatever order the branches were compared in: a comparison made
        # one branch at a time arrives in the tree's order and has to read like one call's.
        picked = sorted(found.items(), key=lambda one: one[1].distance,
                        reverse=True)[:MAX_PANELS]  # fmt: skip
        return StudyResult(
            kind="compare",
            title="before and after the selection",
            rows=tuple((name, number(one.distance)) for name, one in picked),
            panels=tuple(comparison_plot(name, one, self._log_y) for name, one in picked),
        )

    # -- rows, the macro, the session ------------------------------------------------------

    def rows(self, start: int = 0, count: int = 100) -> RowsPage:
        """A page of the entries that pass, numbered among the passing ones.

        The page is the rows it shows and nothing else: the entry numbers of the entries that
        pass come from the mask kept for the live selection, and only those entries' branches are
        read - fifty rows out of ten million cost fifty rows. A tree with nothing cut is a
        stretch of entry numbers, which is one read of the same size. ``passing`` is the mask's
        own count, so the table knows how long it is without reading it.
        """
        return cast("RowsPage", self.paging(start, count).run())

    def paging(self, start: int = 0, count: int = 100) -> Paging:
        """The same page as a job: the selection walked a slice a step, then the rows read.

        A page is bounded by the window's own height rather than by the tree - fifty rows are
        fifty rows - so the read of them is one step. What is not bounded by the page is the
        selection a page under a cut over a collection is read *from*: its entry numbers are
        found by walking it, and the walk is a slice of entries a step, so that a page of a tree
        of seventy-two million entries is a moving bar rather than a turning mark.
        """
        return self._starting(Paging(bench=self, start=start, count=count))

    def _walking(self, need: int) -> Slices | None:
        """The selection a page has to walk to know which entries to read, or nothing when not.

        A page under a selection a kept mask stands for costs no walk at all - the mask's own
        numbers are the page - and one under no cut is a stretch of entry numbers. What is walked
        is the selection whose answer is per element: it keeps no mask of the entries, so the
        entries it keeps at all are found by walking it a slice at a time, and then kept.
        """
        viewer = self.viewer
        if viewer is None or not self._live_texts() or not numeric(viewer):
            return None
        cut = self._live_cut()
        if self._keep.walked(viewer, cut) is not None:
            return None
        if self._keep.passing_held(viewer, self._live_texts()) is not None:
            return None
        return self._keep.sliced(viewer, cut, collect=True)

    def _rows_page(self, start: int, count: int, walk: Slices | None = None,
                   ) -> Generator[tuple[int, int], None, RowsPage]:  # fmt: skip
        """The page, a few of its columns read a step: the entry numbers, then the rows.

        A page shows every column of the table for a hundred entries, and the read of eighty-one
        branches is four tenths of a second however few entries it is of - one basket of each is
        opened and decoded whatever the page holds. So the columns are read a few at a time, a
        step each, and the page a face is shown after every step is the page so far: no step is
        longer than a handful of baskets, and the whole is the page one read of them makes.

        A page that has just been read is kept while nothing it was read under has changed, so a
        table asked for the same page again - the footer's own redraw, a second look at the top
        of a list - costs a lookup and not eighty-one baskets. It is one page and never more: a
        page is a hundred rows whatever the tree's length, and a cursor that walks down a list
        would otherwise keep every page it had shown.
        """
        viewer = self.viewer
        if viewer is None:
            return RowsPage(columns=(), rows=(), start=0, passing=0)
        columns = tuple(one.name for one in viewer.columns())
        begin = max(0, int(start))
        stop = begin + max(0, int(count))
        key = self._page_key(viewer, begin, stop, columns)
        if self._page_kept is not None and self._page_kept[0] == key:
            return self._page_kept[1]
        aimed = self._page_numbers(viewer, begin, stop, walk)
        if aimed.whole:
            # A selection no number of the tree can describe is the engine's own page of the whole
            # table, cut down to this one: a read no slice of the bench shortens, and the read it
            # always was, so it is left exactly as it was.
            read = dict(viewer.page(0, None, list(columns)))
            passing = len(next(iter(read.values()), ()))
            page = self._page(columns, {name: value[begin:min(stop, passing)]
                                        for name, value in read.items()},
                              begin, passing)  # fmt: skip
            self._page_kept = (key, page)
            return page
        held: dict[str, Any] = {}
        at = 0
        while True:
            held.update(self._page_read(viewer, columns[at : at + PAGE_COLUMNS], begin, stop,
                                        aimed))  # fmt: skip
            at += PAGE_COLUMNS
            if at >= len(columns):
                break
            yield (at, len(columns))
        page = self._page(columns, held, begin, aimed.passing)
        self._page_kept = (key, page)
        return page

    def _page_key(self, viewer: Any, begin: int, stop: int,
                  columns: Sequence[str]) -> tuple[Any, ...]:  # fmt: skip
        """Everything the page just read was read under, as one value to compare.

        The tree, the range, the columns, the selection, and the shapes the selection may name
        as polygons - a page is kept for the state that named it and not for a state that has
        moved on, because the rows of a page are an answer and not a cache of the file.
        """
        shapes = tuple(repr(one) for one in self.shapes)
        return (viewer, begin, stop, tuple(columns), self._live_cut(), int(viewer.entries),
                shapes)  # fmt: skip

    def _page_numbers(self, viewer: Any, begin: int, stop: int,
                      walk: Slices | None) -> _Aimed:  # fmt: skip
        """Which entries the page shows, how many of them there are, and how they are read.

        A page of nothing cut is a stretch of entry numbers; a page of a selection a mask stands
        for is the mask's own numbers, read with no selection at all because those numbers are
        already the entries it keeps; and a page of a selection that answers per element is the
        entries a walk of it found, read *with* the selection, so that a row of a collection is
        the elements the cut keeps of it. A selection no walk can describe - one whose values are
        not numbers - is the engine's own page of the whole table, cut down to the page, which is
        the page it always got.
        """
        if not self._live_texts():
            return _Aimed(passing=int(viewer.entries))
        found = self._rows_mask(viewer)
        if found is not None:
            passing, mask = found
            numbers = mask.numbers(min(stop, passing))[begin:min(stop, passing)]
            return _Aimed(numbers=numbers, passing=passing)
        walked = self._walked(viewer, self._live_cut(), walk)
        if walked is None:
            return _Aimed(whole=True)
        passing = walked.count
        numbers = walked.numbers(stop)[begin:min(stop, passing)]
        return _Aimed(numbers=numbers, passing=passing, selected=True)

    def _page_read(self, viewer: Any, group: Sequence[str], begin: int, stop: int,
                   aimed: _Aimed) -> dict[str, Any]:  # fmt: skip
        """One group of a page's columns, read: the rows the page shows of them.

        Three ways and no fourth: a stretch of entries, the numbers a mask found - read with no
        selection at all, because those numbers are already the entries it keeps - and the
        numbers a walk found, read *with* the selection, so that a row of a collection is the
        elements the cut keeps of it.
        """
        read: dict[str, Any]
        if aimed.numbers is None:
            read = dict(viewer.page(begin, stop, list(group)))
        elif aimed.selected:
            read = viewer.passing_at(aimed.numbers, list(group), self._live_cut())
        else:
            read = viewer.rows_at(aimed.numbers, list(group))
        return read

    def _rows_mask(self, viewer: Any) -> tuple[int, Mask] | None:
        """How many entries pass and the mask that says which, or ``None`` for the engine's page."""
        self._ensure_cut()
        mask = self._keep.passing(viewer, self._live_texts()) if numeric(viewer) else None
        return None if mask is None else (mask.count, mask)

    def _page(self, columns: Sequence[str], held: dict[str, Any], start: int,
              passing: int) -> RowsPage:  # fmt: skip
        """The rows of one read, as the table shows them: one cell of text per column."""
        first = held.get(columns[0]) if columns else None
        length = 0 if first is None else len(first)
        return RowsPage(
            columns=tuple(columns),
            rows=tuple(tuple(cell(held[name][at]) for name in columns) for at in range(length)),
            start=start, passing=passing,
        )

    def _walked(self, viewer: Any, cut: str, walk: Slices | None = None) -> Mask | None:
        """The entries a selection no mask describes keeps: walked once, and then kept.

        A page asks which entries to read, and a selection over a collection answers per element
        rather than per entry - so what the walk found is kept beside the masks a picture is
        drawn from, and the second page of the same selection is a lookup and not a walk.
        """
        if not cut.strip():
            return None
        found = self._keep.walked(viewer, cut)
        if found is not None:
            return found
        if walk is None:
            return None
        made = walk.entries_mask()
        return self._keep.keep_walk(viewer, cut, made) or made

    def macro(self, stem: str = "analysis") -> str:
        """The session as the ``.C`` text an export would write, the ROOT macro tab."""
        viewer = self.viewer
        if viewer is None:
            return ""
        try:
            return macro_text(viewer.session, str(stem))
        except UnsupportedFeatureError as why:
            self._say(str(why))
            return ""

    def steps(self) -> list[str]:
        """One line per recorded step, in order, as the Steps tab lists them."""
        viewer = self.viewer
        return [] if viewer is None else [step_line(one) for one in viewer.session.steps]

    def remove_step(self, index: int) -> None:
        """Forget a recorded step: the macro no longer replays it."""
        viewer = self.viewer
        if viewer is None:
            self._refused(NO_FILE)
            return
        before = self._snapshot()
        try:
            del viewer.session.steps[int(index)]
        except (IndexError, ValueError):
            self._restore(before)
            self._refused(
                f"there is no step {index} · the session holds "
                f"{count(len(viewer.session.steps))} steps, numbered from nought"
            )
            return
        self._remember(before)
        self._notify("steps", "macro", "history")

    def export_macro(self, path: Any) -> str | None:
        """Write the macro to ``path``; what was written, said in ``messages`` too."""
        return self.saving(path, "macro").run()

    def save_pass(self, path: Any) -> str | None:
        """Write the entries that pass to ``path`` as a tree; recorded."""
        return self.saving(path, "pass").run()

    def save_session(self, path: Any) -> str | None:
        """Save the session as JSON."""
        return self.saving(path, "session").run()

    def saving(self, path: Any, what: str = "pass") -> Making[str | None]:
        """Writing the pass, the macro or the session as a job: one write, and one step.

        A write is one call and there is nowhere inside it to stop - the engine's own ``CopyTree``
        for a pass, one text for a macro, one piece of JSON for a session - so ``detail`` names
        the file and the step lasts as long as the write does. A macro and a session are a file
        each and finish inside the step; a pass of ten million entries is the long one, and it is
        the one a reader waits for with a mark rather than a bar.
        """
        writes: dict[str, Callable[[Any], Any]] = {
            "pass": self._pass_written,
            "macro": self._macro_written,
            "session": self._session_written,
        }
        if what not in writes:
            raise UnsupportedFeatureError(
                f"{what!r} is not something this window writes · save the 'pass', the 'macro' or "
                "the 'session'"
            )
        where = self.viewer  # every file the window has open, so a write cannot land on one
        if where is not None:
            where.also_open = tuple(self.explorer.paths())
        return self._starting(Making(f"Writing the {what}", bench=self,
                                     make=lambda: writes[what](path),
                                     expressions=reads_nothing, detail=str(path)))

    def _pass_written(self, path: Any) -> str | None:
        """The pass written, or the sentence saying why it could not be; recorded."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        before = self._snapshot()
        try:
            written = viewer.save_pass(str(path))
        except _MISTAKES as why:
            self._restore(before)
            self._say(_sentence(why, "written"))
            return None
        self._remember(before)
        self._say(f"wrote the pass to {written}")
        self._notify("steps", "macro", "history")
        return str(written)

    def _macro_written(self, path: Any) -> str | None:
        """The macro written, or the sentence saying why it could not be."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        try:
            written = viewer.export_c(str(path))  # as spoken: a file:// URL is the file it wraps
        except _MISTAKES as why:
            self._say(_sentence(why, "written"))
            return None
        self._say(f"wrote the macro to {written}")
        return str(written)

    def _session_written(self, path: Any) -> str | None:
        """The session written, or the sentence saying why it could not be."""
        viewer = self.viewer
        if viewer is None:
            self._say(NO_FILE)
            return None
        try:
            written = viewer.save_session(str(path))
        except _MISTAKES as why:
            self._say(_sentence(why, "written"))
            return None
        self._say(f"wrote the session to {written}")
        return str(written)

    def open_session(self, path: Any) -> None:
        """Reopen a saved session: its file, its tree, its cuts and its steps."""
        self.opening_session(path).run()

    def opening_session(self, path: Any) -> Making[None]:
        """The same reopen as a job: the session read, then the file it names made current.

        One step, because the session file and the file it names are each read whole by the
        engine and by the explorer, and a reading of the tree's own entries is not what a reopen
        asks for.
        """
        return self._starting(
            Making(f"Reopening {pathlib.Path(str(path)).name}", bench=self,
                   make=lambda: self._session_opened(path), expressions=reads_nothing,
                   detail=str(path))
        )

    def _session_opened(self, path: Any) -> None:
        """The reopen itself: refused in a sentence, or the session's tree made current."""
        try:
            viewer = TTreeViewer.open_session(path)
            item = self.explorer.open(viewer.session.file)
        except _MISTAKES as why:
            self._refused(_sentence(why))
            return None
        self._viewers[f"{item.key}:{viewer.session.tree}"] = viewer
        self._current = f"{item.key}:{viewer.session.tree}"
        self._adopt_spline(viewer)
        self._forget_view()
        self._settled()  # the session's polygons are names a selection in it may write
        self._undo.clear()
        self._redo.clear()
        self._notify("files", "plot", "cuts", "rows", "status", "macro", "steps", "history")
        return None

    def _adopt_spline(self, viewer: Any) -> None:
        """Reopen with the spline the session kept: its knot count and what order it was.

        A spline's count and order are the reader's answer about this data and not part of the
        picture, so a session that kept one is reopened with them: the tile then offers the same
        line, and *Fit* fits it again with the count it was kept with rather than with whatever
        the search finds from today's bins.
        """
        for step in reversed(viewer.session.steps):
            if isinstance(step, SplineStep):
                self._spline_count = len(step.knots)
                self._spline_order = _splines.order_of(step.shape)
                self._spline_found = None
                return

    # -- history and the status line -------------------------------------------------------

    def undo(self) -> None:
        """Undo the last gesture that changed the cuts, the steps or the plot."""
        if not self._undo:
            self._refused(NOTHING_UNDONE)
            return
        here = self._snapshot()
        self._restore(self._undo.pop())
        self._redo.append(here)
        self._notify("plot", "cuts", "rows", "status", "macro", "steps", "history")

    def redo(self) -> None:
        """Redo what ``undo`` undid."""
        if not self._redo:
            self._refused(NOTHING_REDONE)
            return
        here = self._snapshot()
        self._restore(self._redo.pop())
        self._undo.append(here)
        self._notify("plot", "cuts", "rows", "status", "macro", "steps", "history")

    @property
    def can_undo(self) -> bool:
        """Whether a gesture is there to undo."""
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        """Whether an undone gesture is there to redo."""
        return bool(self._redo)

    def status(self) -> str:
        """The status bar: file · tree · entries · how many pass (share) · the live cut.

        The share passing is a sentence about a check, and a tree nothing can be counted on - one
        whose branches are all objects or words, so there is no column to fill a histogram with -
        has no share to report. Saying ``0 pass (0.0%)`` about it would be a failure invented by
        the sentence rather than found in the file, so the line stops at the entries.
        """
        viewer = self.viewer
        if viewer is None or self._current is None:
            return NO_FILE
        file_key, _, tree = self._current.partition(":")
        shown = next((one.name for one in self.explorer.roots() if one.key == file_key), file_key)
        check = self.check()
        said = f"{shown} · {tree} · {count(viewer.entries)} entries"
        if check.ok:
            said += f" · {count(check.passed)} pass ({check.fraction:.1%})"
        return f"{said} · cut {viewer.cut}" if viewer.cut else said

    def choose_tree(self, file_key: str, name: Any) -> None:
        """Make the tree ``--tree`` named current: by its path inside the file, or by its bare
        name when one tree of the file, at any depth, is called that.

        A command line names a tree the way the reader was told it - ``--tree DecayTree`` - and
        an analysis file keeps that tree in a folder. Two trees of one name are refused with
        their paths, because picking one of them is how a session starts on the wrong tree.
        """
        try:
            key = self.explorer.tree_key(file_key, name)
        except _MISTAKES as why:
            self._refused(_sentence(why))
            return
        self.activate(key)

    # -- the private machinery every gesture shares ----------------------------------------

    def _choose(self, key: str) -> tuple[Topic, ...]:
        """Make a tree current and forget what was shown of the last one: the plot, the
        selection and the history all belong to the tree they were made on."""
        if key == self._current:
            return ()
        self._release(self._current)
        self._current = key
        self._forget_view()
        self._undo.clear()
        self._redo.clear()
        return ("plot", "cuts", "rows", "macro", "steps", "history")

    def _release(self, key: str | None) -> None:
        """Drop every value and mask kept for one tree, and its ends and sparklines with them.

        A tree that is no longer shown - because another file was opened, or because this one was
        closed - has nothing left to answer: its values would go on spending the budget and would
        keep its viewer, its tree and the file handle under them alive for as long as the window
        is. What a reopened tree reads again is a read like any other.
        """
        if key is None:
            return
        held = self._viewers.get(key)
        if held is not None:
            self._keep.forget(held)
        self._spans = {one: value for one, value in self._spans.items() if one[0] != key}
        self._sparklines = {one: value for one, value in self._sparklines.items()
                            if one[0] != key}  # fmt: skip
        self._held.forget()

    def _forget_view(self) -> None:
        """Clear the plot's own state: what was drawn, how it was binned, and what was studied."""
        self._expression, self._bins, self._low, self._high = "", None, None, None
        self._log_y, self._selection = False, None
        self._boxed, self._across_up = "", None
        self._shown, self._study, self._overlaid = None, None, ""
        self._spans.clear()  # the tree's own numbers, and this is no longer that tree's view
        self._paint = None  # nor are these bars that tree's bars

    def _stored(self, item: Item) -> None:
        """Show a histogram or a graph as the file stores it, with nothing cut and nothing
        fitted."""
        held = self.explorer.object(item.key)
        if item.kind == "graph":
            self._shown = PlotData(title=item.name, x_label=item.name,
                                   curves=(graph_curve(held, item.name),),
                                   log_y=self._log_y, entries=len(held))
            return
        self._shown = PlotData(title=item.detail, x_label=held.axes[0].label,
                               bars=(bars_of(held, "data", item.name),), log_y=self._log_y,
                               entries=int(held.entries))

    def _snapshot(self) -> _Snapshot:
        """What the workbench holds now, as the plain data undo puts back."""
        viewer = self.viewer
        return _Snapshot(
            current=self._current,
            session="" if viewer is None else viewer.session.to_json(),
            scratch="" if viewer is None else viewer.scratch,
            expression=self._expression, bins=self._bins, low=self._low, high=self._high,
            log_y=self._log_y, selection=self._selection, boxed=self._boxed,
            across_up=self._across_up,
        )

    def _restore(self, snapshot: _Snapshot) -> None:
        """Put one snapshot back: the session, the scratch, and what was drawn."""
        self._current = snapshot.current
        viewer = None if snapshot.current is None else self._viewers.get(snapshot.current)
        if viewer is not None:
            viewer.session = Session.from_json(snapshot.session)
            viewer.cuts = viewer.session.cuts
            viewer.scratch = snapshot.scratch
        self._expression, self._bins = snapshot.expression, snapshot.bins
        self._low, self._high = snapshot.low, snapshot.high
        self._log_y, self._selection = snapshot.log_y, snapshot.selection
        self._boxed, self._across_up = snapshot.boxed, snapshot.across_up
        self._settled()  # what came back may hold polygons, and their names go with them
        self._shown, self._study, self._overlaid = None, None, ""

    def _remember(self, before: _Snapshot) -> None:
        """Keep what a gesture changed from, and drop any redo it made obsolete."""
        self._undo.append(before)
        del self._undo[:-HISTORY]
        self._redo.clear()

    # -- one job at a time -----------------------------------------------------------------

    @property
    def job(self) -> Job | None:
        """The job in hand, or ``None``: the one thing that writes into this workbench."""
        return self._live()

    @property
    def tiles(self) -> tuple[Any, ...]:
        """The explorer's tiles as they stand, which is what a panel draws.

        While an explore is running this is the job's own answer - each fitted tile final, and one
        saying :data:`~. _jobs.PENDING` for every function not tried yet - and between explores it
        is what the last one left. A face reads this instead of fitting anything itself, which is
        what makes a tile arrive while the window goes on answering the mouse.
        """
        job = self._live()
        if isinstance(job, Exploring) and not (job.done or job.cancelled):
            return job.partial
        return self._tiles

    def _live(self) -> Job | None:
        """The job in hand while something still holds it, and the workbench put back if not.

        The handle the workbench keeps on its job is weak (:attr:`_job`), so a job that everybody
        has let go of is a job nothing can step again: what it had changed is put back from the
        moment it found, exactly as :meth:`Job.cancel` would have put it back, and the workbench
        is free for the next one. A window's worker asks this every turn it takes, so moving on
        from a gesture is never a wait and never a leak.
        """
        held = self._job
        if held is None:
            return None
        reference, moment = held
        live = reference()
        if live is not None:
            return live
        self._job = None
        self._painting = None  # the picture it was filling was nobody's once it was nobody's job
        self._thawed(moment)
        return None

    def _entered(self) -> None:
        """Say that a job's step is running: a verb a listener asks for is part of that step."""
        self._stepping += 1

    def _left(self) -> None:
        """Say that a step is over: what the workbench may be asked for between steps is a job."""
        self._stepping -= 1

    def _job_ended(self, job: Job) -> None:
        """Let go of a job that is over: a finished job is not one the workbench is working on.

        A verb a listener asks for inside a step is a job that was never registered - it runs to
        its own end before the step that told the listener does - and it leaves the job in hand
        alone.
        """
        held = self._job
        if held is not None and held[0]() is job:
            self._job = None

    def _starting(self, job: _Job) -> _Job:
        """Take this workbench for one job, refusing a second while the first is unfinished.

        The rule the window's worker lives by. A job writes into the kept values, the viewer and
        the session, and none of those take two writers, so a job that is still going owns all
        three; a cancelled job has put back what it found and owns nothing, which is why a reader
        who moves on and then clicks again is answered at once.
        """
        live = self._live()
        if live is not None and not (live.done or live.cancelled):
            if self._stepping:
                # A listener told what changed at the end of a job answers at once - the window
                # redraws its table, its macro, its tiles - and that verb is part of the step
                # that told it rather than a second job beside it. It runs to its own end before
                # this step does, so nothing of the two is interleaved.
                return job
            raise UnsupportedFeatureError(
                f"{live.label} is still being worked on, and one job at a time touches this "
                "workbench · let it finish, or cancel it, and then start the next"
            )
        self._job = (weakref.ref(job), cast("_Stepped[Any]", job).moment)
        return job

    def _frozen(self) -> Frozen:
        """What this workbench holds now, as plain data a cancelled job puts back whole."""
        return Frozen(self._snapshot(), tuple(self._undo), tuple(self._redo),
                      tuple(getattr(self, name) for name in _A_JOB_MOVES))  # fmt: skip

    def _thawed(self, moment: Frozen) -> None:
        """Put back exactly what a cancelled job found: the session, the picture, the history.

        A job that recorded a gesture recorded it in a step that is about to be thrown away, so
        the undo history is a part of what is put back and not only the state the gesture made.
        """
        self._restore(moment.snapshot)
        self._undo, self._redo = list(moment.undo), list(moment.redo)
        for name, held in zip(_A_JOB_MOVES, moment.picture, strict=True):
            setattr(self, name, held)

    def _tiles_kept(self, tiles: tuple[Any, ...]) -> tuple[Any, ...]:
        """Keep the tiles an explore made, and answer them: what a panel draws once it is over."""
        self._tiles = tiles
        return tiles

    def _pending_tile(self, name: str) -> Any:
        """A tile that says its own fit has not been made yet, of the kind this picture fits."""
        if self._two_axes:
            return _surfaces.Tile(name=str(name), formula="", ok=False, reason=PENDING)
        return _fits.Attempt(name=str(name), formula="", ok=False, reason=PENDING)

    def _study_shown(self, result: StudyResult) -> StudyResult:
        """Show a study as what the panel is looking at, telling no listener.

        A comparison is one call per branch and the panel is drawn between them, so what it shows
        while a job runs is the study as far as it has got - and a cancel puts back the study the
        reader had, because the study in hand is part of what a job found.
        """
        self._study, self._overlaid = result, self._expression
        return result

    def _notify(self, *topics: Topic) -> None:
        """Tell every listener what changed, each topic once per gesture."""
        for topic in dict.fromkeys(topics):
            for listener in self.listeners:
                listener(topic)

    def _say(self, sentence: str) -> None:
        """Add a sentence to Messages, which is where every refusal and every export ends up."""
        self.messages.append(sentence)
        self._notify("messages")

    def say(self, sentence: str) -> None:
        """Put one sentence in Messages, for a refusal the workbench never saw.

        A face refuses things too - a window dropped something that is not a file - and Messages
        is where a reader looks for what happened. The sentence arrives by the same topic every
        other message does, so a panel of Messages stays one panel.
        """
        self._say(str(sentence))

    def _refused(self, sentence: str) -> None:
        """Say why a gesture did nothing, and hand back nothing: the path-returning gestures."""
        self._say(sentence)

    def _empty(self, sentence: str) -> PlotData:
        """An empty plot saying why, and the same sentence in Messages."""
        self._say(sentence)
        return PlotData(message=sentence)

    def _check_refused(self, sentence: str) -> CutCheck:
        """A cut that could not be counted at all, saying why in its own sentence."""
        self._say(sentence)
        return CutCheck(ok=False, message=sentence)

    def _study_refused(self, sentence: str) -> StudyResult:
        """A study that could not be made, saying why instead of drawing something wrong."""
        self._say(sentence)
        return StudyResult(kind="none", message=sentence)
