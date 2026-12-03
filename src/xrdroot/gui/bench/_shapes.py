"""Regions marked on a picture of two expressions: the cut each one writes, and what it holds.

A picture of two expressions takes the same regions as one: shaded shapes, any number of them,
each with a name and a close mark, and a region line that says what they hold and writes the cut
they stand for. The cut is the point of the whole thing - a rectangle and an ellipse are plain
formulas any ROOT reads, a polygon is ROOT's own graphical cut, named - so each one's spelling
lives here, once, where the region line, the kept cut and the exported macro all read it.

So does the counting. Every count here is answered from the arrays the picture has already read
(see :mod:`. _columns`) and never from a new pass over the file, and each is *exact*: the entries a
cut passes, by the same edge rules the engine's own reading of the cut uses, so that
``region_entries`` and ROOT's ``GetEntries`` are the same number. A rectangle is half-open at its
top the way ``low <= x && x < high`` is, an ellipse is the quadratic form's strict inequality, and
a polygon is ``TCutG::IsInside``'s crossing count, in ROOT's own order of arithmetic.

Nothing here knows what a widget is, and nothing here reads a file.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any, cast

import numpy as np

from ...formula.functions import FUNCTIONS, Function
from ...viewsession import MarkedRegion, MarkedShape
from ._columns import Grid, Kept, in_ranges
from ._format import cut_text, trimmed
from .plotdata import Band, Bars, BarsStyle, Shape, ShapeKind

__all__ = [
    "ELLIPSE",
    "REGION",
    "KINDS",
    "POLYGON",
    "RECTANGLE",
    "bands_of",
    "carried",
    "count",
    "counts_in",
    "cut_of",
    "drawn",
    "every",
    "expression_of",
    "found",
    "grids_of",
    "identifier",
    "inside",
    "made",
    "margins",
    "mask",
    "moved",
    "needed",
    "next_name",
    "overlaid",
    "pairs_of",
    "region_cut",
    "register",
    "renamed",
    "shape_of",
    "text_of",
    "without",
]

#: The kinds of region a picture of two expressions takes, as the note's gesture table names them.
RECTANGLE = "rectangle"
ELLIPSE = "ellipse"
POLYGON = "polygon"
KINDS = (RECTANGLE, ELLIPSE, POLYGON)

#: What a selection calls the polygon test this module installs in the formula language's table of
#: user functions: a polygon's name stands for a call of it, so that a cut naming ``cutg1`` reads
#: back here exactly as ROOT reads a ``TCutG``. The engine has its own spelling of the same rule -
#: ``pyroot/graphics/cutg.is_inside``, which ``TCutG::IsInside`` is - and the two are held to each
#: other by the tests and by the macro this window exports: one rule, written twice, never once
#: for the window and once for ROOT.
REGION = "xrdroot_region"

#: The fewest and the most corners a polygon may be called with: the point's two values, then the
#: corners two numbers each. The ceiling is past any polygon a person clicks, as the engine's is.
FEWEST, MOST = 4, 4098

#: What a polygon is called before a reader renames it. A polygon's name is not only a label: it is
#: the name of the ``TCutG`` the macro declares and of the cut the region line writes, so it is
#: named the way ROOT's own tutorials name one.
CUTG = "cutg"

#: What a rectangle or an ellipse is called: ``shape 1``, ``shape 2`` …, which is not a name any
#: selection can write because these two are drawn by their formulas and never by a name.
SHAPE = "shape"

#: Everything a name may not carry where it becomes a C++ identifier and a ROOT object name.
_NOT_AN_IDENTIFIER = re.compile(r"[^0-9A-Za-z_]")

#: How many points one call counts on one core before the crossing count is shared out among the
#: machine's others: below it a pool costs more than the arithmetic it divides, and above it a
#: twelve-corner polygon is more compares than a hand waiting on a drag will sit through.
SPLIT = 250_000

#: How many slices the count is cut into at most: the cores, and never more than the points feed.
SLICES = 8



def next_name(shapes: Sequence[MarkedShape], kind: str, taken: Sequence[str] = ()) -> str:
    """The first name no marked region has taken: ``shape 1``, or ``cutg1`` for a polygon.

    Counting from what is marked rather than from a counter means a rename frees the number it
    left, which is the number a reader would say next. A region of one axis counts too, because
    the region line names them all in one list and two rows called ``peak`` would be one row.
    """
    stem, gap = (CUTG, "") if str(kind) == POLYGON else (SHAPE, " ")
    names = {one.name for one in shapes} | {str(one) for one in taken}
    found = 1
    while f"{stem}{gap}{found}" in names:
        found += 1
    return f"{stem}{gap}{found}"


def identifier(name: Any) -> str:
    """A region's name as a C++ identifier and a ROOT object name: ``low band`` is ``low_band``.

    A polygon's name is written into a macro as the ``TCutG``'s own name and into a cut as the
    name a selection reads, and neither takes a space or a dash. What is kept is the reader's
    name; what a macro can compile of it is this, and the two are one name wherever a name has to
    be a word.
    """
    flat = _NOT_AN_IDENTIFIER.sub("_", str(name).strip())
    if not flat or flat[0].isdigit():
        return f"{CUTG}{flat}"
    return flat


def made(
    shapes: Sequence[MarkedShape],
    kind: str,
    x: Any,
    y: Any,
    x_expression: str,
    y_expression: str,
    name: Any = None,
    taken: Sequence[str] = (),
) -> MarkedShape:
    """One more shape, marked on the two expressions the picture is drawn over.

    A rectangle and an ellipse are the two opposite corners of the box they are drawn in, and are
    kept with the low corner first whatever order the drag went in, so that what a face draws and
    what the cut says are the same rectangle. A polygon is every corner in the order clicked, and
    it is closed by the reading rather than by a repeated corner, as ``TCutG::IsInside`` closes it.
    """
    if str(kind) not in KINDS:
        raise ValueError(
            f"{kind!r} is not a region a picture of two expressions takes · mark a 'rectangle', "
            "an 'ellipse', or a 'polygon' of clicked corners"
        )
    corners_x, corners_y = _corners(x, y)
    _enough(str(kind), corners_x)
    if str(kind) != POLYGON:
        corners_x, corners_y = (np.sort(one) for one in (corners_x, corners_y))
    wanted = str(name or "").strip() or next_name(shapes, str(kind), taken)
    _unused(shapes, wanted, taken)
    return MarkedShape(wanted, str(kind), str(x_expression), str(y_expression),
                       tuple(float(one) for one in corners_x),
                       tuple(float(one) for one in corners_y))  # fmt: skip


def moved(shapes: Sequence[MarkedShape], name: Any, x: Any, y: Any) -> tuple[MarkedShape, ...]:
    """The shape called ``name`` with its corners moved to ``x`` and ``y``.

    A shape that is being dragged keeps its name: a name that changed under the mouse would be a
    different region from the one being dragged, and the region line would read a cut of something
    the reader is no longer holding.
    """
    held = found(shapes, name)
    corners_x, corners_y = _corners(x, y)
    _enough(held.kind, corners_x)
    if held.kind != POLYGON:
        corners_x, corners_y = (np.sort(one) for one in (corners_x, corners_y))
    corners = (
        tuple(float(value) for value in corners_x),
        tuple(float(value) for value in corners_y),
    )
    return tuple(
        MarkedShape(one.name, one.kind, one.x_expression, one.y_expression, *corners)
        if one is held else one
        for one in shapes
    )


def renamed(shapes: Sequence[MarkedShape], name: Any, new_name: Any,
            taken: Sequence[str] = ()) -> tuple[MarkedShape, ...]:  # fmt: skip
    """The shape called ``name`` called ``new_name``: a label is a label, not an identity."""
    held = found(shapes, name)
    wanted = str(new_name or "").strip() or held.name
    _unused(shapes, wanted, taken, held)
    return tuple(
        MarkedShape(wanted, one.kind, one.x_expression, one.y_expression, one.x, one.y)
        if one is held else one
        for one in shapes
    )


def without(shapes: Sequence[MarkedShape], name: Any) -> tuple[MarkedShape, ...]:
    """``shapes`` with the shape called ``name`` taken off."""
    held = found(shapes, name)
    return tuple(one for one in shapes if one is not held)


def every(marked: Mapping[str, Sequence[MarkedShape]]) -> tuple[MarkedShape, ...]:
    """Every shape a session holds, whatever picture drew it: the names a selection may write.

    A polygon is ROOT's ``TCutG`` and ``gROOT`` keeps all of them, not only the ones of the picture
    in front of a reader; the names a cut may write are the session's, so a region kept on one
    picture reads back on another and the name in the macro is declared once and everywhere.
    """
    return tuple(one for made in marked.values() for one in made)


def carried(
    marked: Mapping[str, Sequence[MarkedShape]], expression: str
) -> tuple[MarkedShape, ...]:
    """The shapes marked on another picture, whose entries this one draws over itself in amber.

    A rectangle on ``time`` against ``mass`` is a region of those two columns and of nothing that
    picture of the lifetime shows, yet its entries are what a reader marked and are still a
    selection: they are counted, written into the region line's cut, projected into the margins
    and drawn over the picture - which is a shape following from picture to picture, the same
    promise a band of one axis already keeps. The one picture that is not another is the one the
    shape was drawn on, whose own shapes a face draws as outlines where the reader put them.
    """
    return tuple(
        one
        for key, made in marked.items()
        if key != str(expression)
        for one in made
    )


def found(shapes: Sequence[MarkedShape], name: Any) -> MarkedShape:
    """The shape called ``name``, refused in a sentence naming the ones that are marked."""
    for one in shapes:
        if one.name == str(name):
            return one
    raise ValueError(
        f"no shape called {name!r} is marked; the shapes marked are "
        f"{', '.join(repr(one.name) for one in shapes) or 'none yet'}"
    )


def expression_of(
    marked: Mapping[str, Sequence[MarkedRegion]], name: Any, otherwise: str
) -> str:
    """The expression the region called ``name`` is a region of, or ``otherwise`` with none.

    A picture of two expressions is marked by dragging along either scale, so a region's name says
    nothing about which column it belongs to - and a move, a rename and a removal act on the list
    of one expression and not on the picture. ``otherwise`` is the axis across, which is where a
    band no reader named belongs and where a refusal about an unknown name is written: a name
    that is nowhere is answered by the list of the picture's own regions, as it always was.
    """
    for expression, ones in marked.items():
        if any(one.name == str(name) for one in ones):
            return str(expression)
    return str(otherwise)


def grids_of(kept: Kept, shapes: Sequence[MarkedShape]) -> None:
    """Work out now the cells each polygon's two columns fall in, and not on the first drag.

    A grid is a reading of the entries - two columns of them, with the cell each entry is in - and
    a reading is not a gesture that follows the mouse. Working it out when the picture is read
    leaves the count itself a lookup into what is kept, which is the tenth of a second the note
    gives a drag; worked out on the first count instead, it would be the one thing on that path
    that a repeat does not pay for and a reader does.
    """
    for one in shapes:
        if one.kind == POLYGON:
            kept.grid(one.x_expression, one.y_expression)


def shape_of(one: MarkedShape) -> Shape:
    """One shape as the pad is handed it: its kind, its corners, and the label it is drawn by."""
    return Shape(
        kind=cast(ShapeKind, one.kind),
        x=np.asarray(one.x, dtype=float),
        y=np.asarray(one.y, dtype=float),
        label=one.name,
    )


def cut_of(one: MarkedShape) -> str:
    """The cut one shape stands for, character for character as the note spells it.

    A rectangle is two half-open ranges joined by ``&&``, an ellipse the quadratic form of the box
    it was drawn in, and a polygon the name of the ``TCutG`` it is - which is why a polygon's name
    has to be a word a selection can write.
    """
    if one.kind == RECTANGLE:
        band = cut_text(one.x_expression, one.x[0], one.x[1])
        return f"{band} && {cut_text(one.y_expression, one.y[0], one.y[1])}"
    if one.kind == ELLIPSE:
        (centre_x, radius_x), (centre_y, radius_y) = _ellipse(one)
        return (f"pow(({one.x_expression}-{trimmed(centre_x)})/{trimmed(radius_x)}, 2) + "
                f"pow(({one.y_expression}-{trimmed(centre_y)})/{trimmed(radius_y)}, 2) < 1")
    return identifier(one.name)


def text_of(one: MarkedShape) -> str:
    """The expression a polygon's name stands for: the crossing test called on its two axes.

    This is the same text the engine binds a real ``TCutG``'s name to, corner for corner, so a
    selection that writes ``cutg1`` here and the same selection in ROOT's own hands are one cut.
    """
    corners = [number for point in zip(one.x, one.y, strict=True) for number in point]
    written = ", ".join(repr(float(number)) for number in corners)
    return f"{REGION}({one.x_expression}, {one.y_expression}, {written})"


def register(viewer: Any, shapes: Sequence[MarkedShape]) -> None:
    """Let the viewer read every polygon of the picture by its own name, as ROOT reads a ``TCutG``.

    ROOT keeps a graphical cut among ``gROOT``'s specials and a selection may write its name; the
    viewer here keeps the same names, bound to the expression that polygon stands for. So a cut
    kept with a polygon in it reads back as the entries inside it, and what the window counts and
    what the macro's own ``TCutG`` counts are one number.
    """
    polygons = {identifier(one.name): text_of(one) for one in shapes if one.kind == POLYGON}
    if polygons and REGION not in FUNCTIONS:
        FUNCTIONS[REGION] = Function(FEWEST, MOST, _tested)
    viewer.polygons = polygons


def bands_of(
    axes: Sequence[str], marked: Mapping[str, Sequence[MarkedRegion]]
) -> tuple[MarkedRegion, ...]:
    """Every region whose expression is one of the picture's axes, in the order the axes read.

    The regions of an axis keep the order they lie along it, which is the order their cut reads
    in; the two axes come across first, because that is where a reader's eye starts.
    """
    return tuple(one for expression in axes[:2] for one in marked.get(expression, ()))


def drawn(axes: Sequence[str], marked: Mapping[str, Sequence[MarkedRegion]]) -> tuple[Band, ...]:
    """Every region the picture draws as a band, each with the axis its expression lies on.

    A region belongs to its expression, so when that expression is up the page the region is a
    stripe across the picture and not a band beside it: the same region, drawn where its column is.
    """
    return tuple(
        Band(one.low, one.high, "region", one.name, "x" if at == 0 else "y")
        for at, expression in enumerate(axes[:2])
        for one in marked.get(expression, ())
    )


def pairs_of(
    axes: Sequence[str], marked: Mapping[str, Sequence[MarkedRegion]]
) -> tuple[tuple[str, MarkedRegion], ...]:
    """Every region this picture answers for, with the expression it was marked on.

    The axes' own come first, because they are drawn where they are; then those of an expression
    that is on no axis, whose entries are drawn over the picture in amber - the side-band study of
    any other branch without a study, which is what a region that follows from picture to picture
    is for. Each comes with its expression because a cut is ``(4 <= m && m < 6)`` about a named
    column, and a region on its own does not say which.
    """
    live = tuple(
        (expression, one) for expression in axes[:2] for one in marked.get(expression, ())
    )
    return live + tuple(
        (expression, one)
        for expression, ones in marked.items()
        if expression not in axes[:2]
        for one in ones
    )


def needed(
    axes: Sequence[str],
    pairs: Sequence[tuple[str, MarkedRegion]],
    shapes: Sequence[MarkedShape],
) -> tuple[str, ...]:
    """The expressions one read of the picture has to hold: its axes, and every region's own.

    One read and not several, because a gesture that overlays the regions of another expression
    must not cost a second pass over the file: what the picture shows and what the regions were
    marked on are read together, under the one live cut.
    """
    return tuple(
        dict.fromkeys(
            [*axes, *(expression for expression, _ in pairs)]
            + [one.x_expression for one in shapes]
            + [one.y_expression for one in shapes]
        )
    )


def region_cut(
    pairs: Sequence[tuple[str, MarkedRegion]], shapes: Sequence[MarkedShape]
) -> str:
    """The cut the regions and the shapes stand for, joined with ``||`` as the region line shows it.

    Every term is parenthesised, exactly as :func:`._regions.cut_of` parenthesises its own, so
    that a cut of shapes and bands is one expression with no precedence to get wrong.
    """
    terms = [f"({cut_text(expression, one.low, one.high)})" for expression, one in pairs]
    terms += [f"({cut_of(one)})" for one in shapes]
    return " || ".join(terms)


def count(
    kept: Kept,
    pairs: Sequence[tuple[str, MarkedRegion]],
    shapes: Sequence[MarkedShape],
) -> int:
    """How many of ``kept``'s entries the regions and shapes pass, which is the cut's own count.

    A region on one axis is two binary searches into that column's sorted copy, because an
    interval's count is where its ends fall in the order and nothing else; anything else - two
    expressions, a shape, a region drawn where its expression is not - is one pass of comparisons
    over arrays already in memory. Both are exact. Neither reads the tree.
    """
    if not pairs and not shapes:
        return 0
    expressions = {expression for expression, _ in pairs}
    if not shapes and len(expressions) == 1:
        only = expressions.pop()
        return in_ranges(kept.sorted(only), [(one.low, one.high) for _, one in pairs])
    return int(np.count_nonzero(mask(kept, pairs, shapes)))


def mask(
    kept: Kept,
    pairs: Sequence[tuple[str, MarkedRegion]],
    shapes: Sequence[MarkedShape],
) -> np.ndarray[Any, Any]:
    """The entries inside any of the regions or shapes, as a mask over the entries kept.

    A mask of nothing at all when nothing is marked, which no caller counts: a picture with no
    region on it has nothing to overlay and nothing to project.
    """
    taken: np.ndarray[Any, Any] | None = None
    for expression, band in pairs:
        column = kept.column(expression)
        within_one = (column >= float(band.low)) & (column < float(band.high))
        taken = within_one if taken is None else (taken | within_one)
    for shape in shapes:
        within = inside(shape, kept.column(shape.x_expression), kept.column(shape.y_expression),
                        kept.grid(shape.x_expression, shape.y_expression))  # fmt: skip
        taken = within if taken is None else (taken | within)
    return np.zeros(0, dtype=bool) if taken is None else taken


def inside(one: MarkedShape, x: Any, y: Any,
           grid: Grid | None = None) -> np.ndarray[Any, Any]:  # fmt: skip
    """The entries inside one shape, by the same edge rules the cut it writes is read by.

    A rectangle is half-open at its top, as ``low <= x && x < high`` is; an ellipse is the
    quadratic form, which a drag of no width holds nothing of; and a polygon is
    ``TCutG::IsInside``'s crossing count, whose arithmetic is reproduced in :func:`_crossings`.
    ``grid`` is the cells those two columns were put into when they were read (:func:`_gridded`);
    without one - a caller with arrays in its hand and no kept read behind them - the polygon is
    asked about every point, which is the same answer by the slower road.
    """
    across = np.asarray(x, dtype=float)
    up = np.asarray(y, dtype=float)
    corners_x = np.asarray(one.x, dtype=float)
    corners_y = np.asarray(one.y, dtype=float)
    if one.kind == RECTANGLE:
        return ((across >= corners_x[0]) & (across < corners_x[1])
                & (up >= corners_y[0]) & (up < corners_y[1]))  # fmt: skip
    if one.kind == ELLIPSE:
        (centre_x, radius_x), (centre_y, radius_y) = _ellipse(one)
        with np.errstate(divide="ignore", invalid="ignore"):
            return ((across - centre_x) / radius_x) ** 2 + ((up - centre_y) / radius_y) ** 2 < 1
    if grid is not None and across.size >= SPLIT:
        return _gridded(corners_x, corners_y, across, up, grid,
                        _table(corners_x, corners_y, grid))  # fmt: skip
    return _crossings(corners_x, corners_y, across, up)


def overlaid(
    kept: Kept,
    plotted: str,
    pairs: Sequence[tuple[str, MarkedRegion]],
    shapes: Sequence[MarkedShape],
    edges: Any,
    scale: str = "entries",
) -> Bars | None:
    """The entries inside the regions, binned as the picture is: the amber histogram over it.

    A scale of ``"area"`` draws the same entries multiplied by the ratio of everything shown to
    what is inside, so that the two histograms have one area and their *shapes* can be read one
    against the other - which is what a reader comparing two selections is doing.
    """
    if not pairs and not shapes:
        return None
    taken = mask(kept, pairs, shapes)
    edges = np.asarray(edges, dtype=float)
    column = kept.column(plotted)
    counts = np.histogram(column[taken], bins=edges)[0].astype(float)
    if str(scale) == "area" and taken.size:
        counts = counts * (float(taken.size) / max(float(np.count_nonzero(taken)), 1.0))
    return Bars(edges=edges, values=counts, errors=np.sqrt(counts),
                label=f"{plotted} in the regions", style="regions")  # fmt: skip


def margins(
    kept: Kept,
    axes: Sequence[str],
    pairs: Sequence[tuple[str, MarkedRegion]],
    shapes: Sequence[MarkedShape],
    ends: Sequence[tuple[float, float]],
    counts: Sequence[int],
) -> tuple[tuple[Bars, ...], tuple[Bars, ...]]:
    """The two strips beside a flat picture that has regions: its own entries, projected.

    ``ProjectionX`` above the frame and ``ProjectionY`` turned on its side, as a ROOT user draws
    them under a ``TCutG``: the whole as an outline and the part inside the regions filled, on the
    picture's own binning so that a bin of a strip is a column of the heat map. Both are cut from
    the arrays the picture has already read, so a shape dragged across it costs no pass over the
    tree - which is what lets the margins follow the hand.
    """
    taken = mask(kept, pairs, shapes)
    strip = []
    for at, expression in enumerate(axes[:2]):
        edges = np.linspace(float(ends[at][0]), float(ends[at][1]), int(counts[at]) + 1)
        column = kept.column(expression)
        strip.append((
            _projected(column, None, edges, "data", f"{expression} shown"),
            _projected(column, taken, edges, "regions", f"{expression} in the regions"),
        ))
    return (strip[0], strip[1])


def _projected(
    values: np.ndarray[Any, Any],
    taken: np.ndarray[Any, Any] | None,
    edges: np.ndarray[Any, Any],
    style: BarsStyle,
    label: str,
) -> Bars:
    """One strip's bars: how many of the entries - all of them, or those inside - each bin holds."""
    chosen = values if taken is None else values[taken]
    heights = counts_in(chosen, edges)
    return Bars(edges=edges, values=heights, errors=np.sqrt(heights),
                label=label, style=style)  # fmt: skip


def counts_in(values: Any, edges: Any) -> np.ndarray[Any, Any]:
    """How many of ``values`` fall in each bin of ``edges``: the answer ``np.histogram`` gives.

    A strip beside a picture is re-counted on every movement of the mouse while a shape is being
    dragged, and ``np.histogram`` handed an array of edges sorts the column it is given - two
    milliseconds of order for fifty thousand entries, four times a movement, which is most of the
    sixteenth of a second the note gives a drag. Asked for the same bins as a count between two
    ends it takes a tenth of that and gives the same bars to the last entry, because the edges are
    evenly spaced and numpy's own ``linspace`` of the two ends is the array it would have been
    given. A picture whose axis spans nothing is counted on its edges themselves, where the two
    are not the same thing at all.
    """
    edges = np.asarray(edges, dtype=float)
    count = int(edges.size) - 1
    if float(edges[0]) == float(edges[-1]):
        return np.histogram(values, bins=edges)[0].astype(float)
    return np.histogram(values, bins=count,
                        range=(float(edges[0]), float(edges[-1])))[0].astype(float)  # fmt: skip


def _tested(across: Any, up: Any, *corners: Any) -> Any:
    """The polygon test a selection calls by :data:`REGION`'s name: the corners, then the points."""
    points = np.array([float(np.asarray(value).reshape(-1)[0]) for value in corners])
    return _crossings(points[0::2], points[1::2],
                      np.asarray(across, dtype=float), np.asarray(up, dtype=float))  # fmt: skip


def _crossings(
    corners_x: np.ndarray[Any, Any],
    corners_y: np.ndarray[Any, Any],
    across: np.ndarray[Any, Any],
    up: np.ndarray[Any, Any],
) -> np.ndarray[Any, Any]:
    """``TMath::IsInside`` over a batch of points: the sides a ray crosses, counted and made odd.

    ``TMath::IsInside`` counts the sides a ray along ``+x`` from the point crosses and calls the
    point inside when the count is odd. A side is in the ray's way when one of its ends is below
    the point and the other is level with it or above, which is what puts a point on the left edge
    of a square out and one on its right edge in. Every side is worked out over the whole batch at
    once, in ROOT's own order of arithmetic - the height divided by the side's rise, then scaled -
    because a point a hair off a side has to fall where ROOT puts it.
    """
    across, up = np.atleast_1d(across), np.atleast_1d(up)
    flat = _parity(corners_x, corners_y, across.ravel(), up.ravel())
    return flat.reshape(np.shape(across))


def _parity(
    corners_x: np.ndarray[Any, Any],
    corners_y: np.ndarray[Any, Any],
    across: np.ndarray[Any, Any],
    up: np.ndarray[Any, Any],
) -> np.ndarray[Any, Any]:
    """The crossing count of every point, made odd: one core for a few, all of them for many."""
    odd = np.zeros(across.shape, dtype=bool)

    def crossed(low: int, high: int) -> None:
        _crossed(corners_x, corners_y, across[low:high], up[low:high], odd[low:high])

    _shared(crossed, across.size)
    return odd


def _shared(work: Callable[[int, int], None], size: int) -> None:
    """Run ``work`` over a run of the points as each of the machine's cores can take one.

    A numpy universal function lets the interpreter go while it runs, so slices handed to threads
    really are worked at once. Every slice owns its own stretch of the answer and no two touch one
    element, so a count is the same number whichever core arrives first - which is the one thing a
    reader's number may never depend on. Below :data:`SPLIT` points one core is the faster road.
    """
    if size < SPLIT:
        work(0, size)
        return
    slices = min(SLICES, -(-size // SPLIT))
    step = -(-size // slices)
    bounds = [(low, min(low + step, size)) for low in range(0, size, step)]
    with ThreadPoolExecutor(max_workers=len(bounds)) as pool:
        list(pool.map(lambda bound: work(*bound), bounds))


def _gridded(
    corners_x: np.ndarray[Any, Any],
    corners_y: np.ndarray[Any, Any],
    across: np.ndarray[Any, Any],
    up: np.ndarray[Any, Any],
    grid: Grid,
    table: np.ndarray[Any, Any],
) -> np.ndarray[Any, Any]:
    """The points inside a polygon, answered a cell at a time: one lookup, and the edges by hand.

    A cell the polygon's boundary never crosses holds points that are all inside it or all outside,
    and the table says which; those are read out of the grid's own index, which was made once and
    is kept. What is left is the entries of the cells the boundary crosses - a few per cent of a
    picture's entries - and each of those is asked the polygon's own question, so the answer is the
    crossing count's to the last point and not an approximation of it.
    """
    odd = np.zeros(across.shape, dtype=bool)

    def decided(low: int, high: int) -> None:
        verdict = np.take(table, grid.ids[low:high])
        np.equal(verdict, 1, out=odd[low:high])
        at = np.flatnonzero(verdict == 2)
        if at.size:
            within = np.zeros(at.size, dtype=bool)
            _crossed(corners_x, corners_y, across[low:high][at], up[low:high][at], within)
            odd[low + at] = within

    _shared(decided, across.size)
    return odd


def _table(
    corners_x: np.ndarray[Any, Any], corners_y: np.ndarray[Any, Any], grid: Grid
) -> np.ndarray[Any, Any]:
    """Each cell of a grid as inside the polygon, outside it, or too near its edge to say.

    The cells are decided from their middles, which is exact for every cell the polygon's boundary
    misses: a cell with no side through it has every point of it on one side of the whole polygon,
    so the middle's answer is the cell's. A cell the boundary crosses is marked uncertain, and a
    side is taken to cross every cell whose middle is within half a cell's diagonal of it - a
    margin that is generous and never short, because a cell the ray or the side touches has its
    middle no further than that away. A side of no length is a corner written twice, which no ray
    crosses and no cell can be uncertain for.
    """
    centres_x, centres_y = grid.centres()
    across, up = np.meshgrid(centres_x, centres_y)
    table = _crossings(corners_x, corners_y, across, up).astype(np.int8)
    reach = grid.reach
    for i in range(len(corners_x)):
        j = i - 1
        run, rise = corners_x[i] - corners_x[j], corners_y[i] - corners_y[j]
        length = float(np.hypot(run, rise))
        if length:
            _crossed_cells(table, (corners_x[j], corners_y[j]), (run, rise), length,
                           grid, reach)  # fmt: skip
    return table


def _crossed_cells(
    table: np.ndarray[Any, Any],
    corner: tuple[float, float],
    side: tuple[float, float],
    length: float,
    grid: Grid,
    reach: float,
) -> None:
    """Mark uncertain every cell of ``table`` that one side of the polygon may pass through.

    Only the cells around the side's own corners can be in its way, so the table is marked a block
    at a time: the block is the side's extent in cells, and within it a cell is uncertain when its
    middle lies closer to the side's line than half a diagonal. That is conservative - it marks a
    cell the line passes near as well as one it crosses, and the far side of the line's extension
    too - because an uncertain cell costs one exact test and a wrong one costs the answer.
    """
    run, rise = side
    columns = grid.span(min(corner[0], corner[0] + run), max(corner[0], corner[0] + run), 0)
    rows = grid.span(min(corner[1], corner[1] + rise), max(corner[1], corner[1] + rise), 1)
    centres_x, centres_y = grid.centres()
    across = centres_x[columns[0]: columns[1] + 1][None, :] - corner[0]
    up = centres_y[rows[0]: rows[1] + 1][:, None] - corner[1]
    across, up = np.broadcast_arrays(across, up)
    distance = np.abs(across * rise - up * run) / length
    block = table[rows[0]: rows[1] + 1, columns[0]: columns[1] + 1]
    block[distance <= reach] = 2


def _crossed(
    corners_x: np.ndarray[Any, Any],
    corners_y: np.ndarray[Any, Any],
    across: np.ndarray[Any, Any],
    up: np.ndarray[Any, Any],
    odd: np.ndarray[Any, Any],
) -> None:
    """``odd`` toggled for every side the point's ray crosses, in ROOT's own arithmetic.

    A buffer and a mask are made once and written over, because the arithmetic is what a drag
    waits for: every side is four passes of it and two of logic, and a temporary per pass would
    be a third of the work again.
    """
    below = [np.less(corners_y[i], up) for i in range(len(corners_x))]
    crossing = np.empty(across.shape, dtype=np.float64)
    taken = np.empty(across.shape, dtype=bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        for i in range(len(corners_x)):
            j = i - 1
            np.subtract(up, corners_y[i], out=crossing)
            crossing /= corners_y[j] - corners_y[i]
            crossing *= corners_x[j] - corners_x[i]
            crossing += corners_x[i]
            np.less(crossing, across, out=taken)
            taken &= below[i] ^ below[j]
            odd ^= taken


def _ellipse(one: MarkedShape) -> tuple[tuple[float, float], tuple[float, float]]:
    """An ellipse as the centre and the semi-axis of each direction, off its two corners."""
    return (
        ((one.x[0] + one.x[1]) / 2.0, (one.x[1] - one.x[0]) / 2.0),
        ((one.y[0] + one.y[1]) / 2.0, (one.y[1] - one.y[0]) / 2.0),
    )


def _corners(x: Any, y: Any) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """A drag's corners as two runs of numbers, refused in a sentence when they are not."""
    across = np.atleast_1d(np.asarray(x, dtype=float)).reshape(-1)
    up = np.atleast_1d(np.asarray(y, dtype=float)).reshape(-1)
    if across.shape != up.shape:
        raise ValueError(
            f"a shape's corners are as many across as up and this one has {across.size} of one "
            f"and {up.size} of the other · give one x and one y for every corner"
        )
    if not (np.all(np.isfinite(across)) and np.all(np.isfinite(up))):
        raise ValueError(
            "a shape's corners are numbers and one of these is not · mark it with the mouse, or "
            "give the corners as plain numbers"
        )
    return across, up


def _enough(kind: str, across: np.ndarray[Any, Any]) -> None:
    """Refuse a polygon of fewer corners than a region can be drawn from."""
    fewest = 3 if kind == POLYGON else 2
    if across.size < fewest:
        raise ValueError(
            f"a {kind} is at least {fewest} corners and this one has {across.size} · drag the "
            "shape across the picture, or click its corners"
        )


def _unused(shapes: Sequence[MarkedShape], wanted: str, taken: Sequence[str],
            itself: MarkedShape | None = None) -> None:  # fmt: skip
    """Refuse a name another region already has, naming it: one list cannot hold two of a name."""
    others = {one.name for one in shapes if one is not itself} | {str(one) for one in taken}
    if wanted in others:
        raise ValueError(
            f"a region called {wanted!r} is already marked, so this one cannot be called that · "
            "choose another name, which the label is editable for"
        )
