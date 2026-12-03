"""Fitting two axes: ROOT's ``TF2`` on the cells of a flat picture, seeded from the cells.

The function explorer is the same idea on two axes as on one - every function fitted already, as a
tile - and the two things a one-variable fit needs are needed here twice over. The engine's own
start for ``xygaus``, ``bigaus`` and ``xylandau`` is ``HFitImpl::Init2DGaus``, which multiplies the
height along x by the height along y (a height squared) and reads the spread along x from steps
that are all nought: a likelihood fit begun there leaves a constant of minus tens of millions, in
ROOT and so, faithfully, in this engine. The workbench therefore sets its own start, from
:func:`xrdroot.fit.guesses.peak_seed_2d` over the cells being fitted, and fits with ROOT's option
``B`` - keep the parameters you were given - so that the exported macro, which writes the same
``SetParameters`` and the same ``"B"``, replays the fit that is on the screen.

The second thing is the refusal. A two-variable fit of a flat picture has more ways to be nonsense
than a peak on a histogram has: a width wider than the box, a centre outside it, a height of
nought, a covariance that is not one. Every one is a sentence here, and a fit that cannot be
trusted carries no numbers anywhere - the same rule, in the same words, as :mod:`~. _fits`.

What a kept fit leaves is drawn as a :class:`~.plotdata.Surface` - the fitted heights on a grid,
with the contour levels a face cuts them at: the heights one, two and three sigma of a Gaussian
hold 39%, 86% and 99% of it, and a function that is no Gaussian peak is cut at five even heights.
The pulls are a second, smaller :class:`~.plotdata.Cells` of ``(cell - surface) / error``, which
is where a two-variable fit that is wrong in shape is seen first, and both axes' projections of
the fitted surface go into the margins beside the data's - so that a ridge the model misses is a
red line beside the bars it should be lying on.

A click on the picture is the same question about a rectangle of it: :func:`click_window` reads
the box the way a click on one axis reads a window, and :func:`clicked` says which formula the
two entries of the note's menu fit there. Nothing here records a step, draws anything, or knows
what a widget is.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np

from ...fit import guesses
from ...function import Function as Model
from ...hist import Histogram
from ...viewsession import MarkedShape
from . import _fits, _format, functions
from ._shapes import inside
from .plotdata import Bars, Cells, Curve, Surface

__all__ = [
    "BUDGET",
    "CONTOURS",
    "Box",
    "HERE",
    "OFFERED",
    "OUTSIDE",
    "PLANE",
    "SIGMA_HEIGHTS",
    "TILES",
    "WIDER",
    "Shape",
    "Tile",
    "attempt",
    "card",
    "click_window",
    "clicked",
    "fitted_cells",
    "formula",
    "model_of",
    "offered",
    "projected",
    "projections",
    "shape_in",
    "shape_of",
    "size",
    "stands_on_a_plane",
    "summary",
    "unfitted",
]

#: How much of this thread's CPU time one two-variable fit may take: a second and a half.
#:
#: The one-variable rule - a quarter of a second, or ``does not fit`` - has the right shape here
#: and the wrong number. A ``bigaus`` over the sixteen hundred cells of a flat picture is a hundred
#: times the arithmetic of a Gaussian over a hundred bins, and measured on a machine with a hundred
#: other builds on it one such fit takes a fifth of a second before anything is added to it;
#: refusing every tile at a quarter of a second would tell a reader that no function describes a
#: picture this window had just drawn. What must not hold the window is the exploration, and one
#: tile's worth of that is this.
BUDGET = 1.5

#: The halves of the chi-square one, two and three sigma of a Gaussian stand for: its height at
#: ``k`` sigma is ``exp(-k^2 / 2)`` of its peak, and the ellipse there holds 39%, 86% and 99% of
#: what the peak is made of.
SIGMA_HEIGHTS = (0.5, 2.0, 4.5)

#: How many even heights a function that is no Gaussian peak is cut at, the note's five.
EVEN_LEVELS = 5

#: How many points a side the fitted surface is sampled on, for a face to cut contours through.
CONTOURS = 61

#: How many Gauss nodes a cell is integrated with on each axis when the peak's integral is read.
NODES = 2

#: Gauss's nodes and weights on ``[-1, 1]``, which is all :data:`NODES` needs.
GAUSS_NODES = (-0.5773502691896257, 0.5773502691896257)
GAUSS_WEIGHTS = (1.0, 1.0)

#: How far a peak's height or yield may reach above nought: ten times everything the cells the
#: fit was made of hold. One bound serves both because ROOT's own two-variable shapes count the
#: first parameter in the shape's units and not in the picture's - ``xygaus``'s is its height at
#: the peak, ``bigaus``'s is what the peak encloses - so a bound read off the tallest cell alone
#: would cap a Gaussian's yield at a height's worth and pin it there.
HEIGHT_SHARE = 10.0

#: The share of the box a peak's centre may stand in and still be inside it, for the arithmetic's
#: last digits: a centre a millionth of the box outside is on the edge of the picture.
ON_A_BOUND = _fits.ON_A_BOUND

#: How wide an error may be before the fit is saying nothing: the whole box it was fitted over.
ERROR_SHARE = _fits.ERROR_SHARE

#: A width wider than the box it was fitted in is not a peak in that box, and no contour of it
#: could be drawn there.
WIDER = (
    "a width came out wider than the box · the cells do not show a peak that wide · mark a region "
    "round it, or fit a function that describes the whole picture"
)

#: A centre outside the box is the padded-axis failure of one axis carried to two: a peak booked
#: half off the picture.
OUTSIDE = (
    "a peak came out at a centre outside the box · mark a region round the peak, or widen the "
    "range the picture is drawn over"
)

#: The box a two-variable fit is made over: the ``(low, high)`` of each axis, x first.
Box = tuple[tuple[float, float], tuple[float, float]]

#: Whether a shape is a peak to be found on top of the plane, or a description of the whole picture.
Kind = Literal["peak", "smooth"]

#: A plane in two variables, as ``TF2`` writes one: what a peak stands on in this picture.
PLANE = "[0]+[1]*x+[2]*y"

#: ROOT's own names for a two-variable Gaussian's parameters, in ROOT's order and in the note's
#: spelling: the card is where a reader meets them, and "Mean x" is how the note writes the number
#: ROOT calls ``MeanX``.
GAUSS = ("Constant", "Mean x", "Sigma x", "Mean y", "Sigma y")

#: The same with the correlation a tilted Gaussian carries: ``bigaus`` is a Gaussian whose axes
#: need not be the picture's, how far from them they are is the correlation, and ROOT calls it
#: ``Rho`` - the name the note uses for it, so the name the card lists it under.
TILTED = (*GAUSS, "Rho")

#: A two-variable Landau's parameters: ROOT numbers these ones rather than naming them, so the card
#: says what each is in the note's voice instead of ``p1``.
LANDAU2 = ("Constant", "MPV x", "Sigma x", "MPV y", "Sigma y")

#: The paraboloid's formula: a plane plus a general quadratic in two variables, which is ROOT's
#: ``pol2`` carried to two axes.
PARABOLOID = "[0]+[1]*x+[2]*y+[3]*x*x+[4]*x*y+[5]*y*y"

#: The parameter names a polynomial has, which ROOT numbers.
POLY3, POLY6 = ("p0", "p1", "p2"), tuple(f"p{at}" for at in range(6))


@dataclass(frozen=True)
class Shape:
    """One function the two-variable explorer offers, as a tile is made of it."""

    #: The plain name a reader is shown above the tile.
    plain: str
    #: ROOT's own name for the shape, as ``TF2``'s formula spells it.
    root: str
    kind: Kind
    #: The card's names for its parameters, in ROOT's order.
    parameters: tuple[str, ...]
    #: Whether its contours are the ones a Gaussian's are - one, two and three sigma - rather than
    #: five even heights.
    gaussian: bool = False

    @property
    def npar(self) -> int:
        """How many parameters the shape itself has, which is what makes one tile cheaper."""
        return len(self.parameters)


#: Every function the explorer offers on two axes: the peaks first - the three shapes a
#: two-variable bump is read with, which the note names - and then what describes the whole plane.
TILES: tuple[Shape, ...] = (
    Shape("2-D Gaussian", "xygaus", "peak", GAUSS, gaussian=True),
    Shape("Tilted Gaussian", "bigaus", "peak", TILTED, gaussian=True),
    Shape("2-D Landau", "xylandau", "peak", LANDAU2),
    Shape("Plane", PLANE, "smooth", POLY3),
    Shape("Paraboloid", PARABOLOID, "smooth", POLY6),
    Shape("2-D exponential", "xyexpo", "smooth", POLY3),
)  # fmt: skip


@dataclass(frozen=True)
class Tile:
    """One two-variable function fitted to the cells: the answer, or why there is none.

    It carries the four things a tile needs and that must agree - the plain name, the formula the
    macro replays, the numbers, and the contours a face draws - and it repeats the field names a
    face reads off a one-variable tile, so that the explorer makes a tile the same way whichever
    number of axes a picture has.
    """

    #: The plain name a tile carries.
    name: str
    #: The ROOT formula that was fitted, as ROOT writes it.
    formula: str
    ok: bool
    reason: str = ""
    chi2: float = 0.0
    ndf: int = 0
    #: ``TMath::Prob``: the chance of a chi-square this large or larger, on this model.
    prob: float = 0.0
    #: Every fitted number under the name the card gives it.
    parameters: tuple[_fits.Parameter, ...] = ()
    #: The fitted function itself, as a ``TF2``; ``None`` when nothing was fitted.
    function: Any = None
    #: The surface a face cuts contours through: the fitted heights on a grid, with the levels they
    #: are cut at. A tile's is a preview, and the same grid undashed is what a kept fit draws.
    surface: Surface | None = None
    #: What the fit leaves over, cell by cell: ``(content - surface) / error``. The cells it was
    #: not made to are ``nan``, which is how a face leaves them out rather than drawing a pull of
    #: nothing where the fit was never asked to describe anything.
    pulls: Cells | None = None
    covariance: np.ndarray[Any, Any] | None = None
    #: Whether the model is a peak standing on something, and whether its contours are a
    #: Gaussian's; and how many cells it was fitted to.
    peak: bool = False
    gaussian: bool = False
    count: int = 0
    #: The box the fit was made over, ``(x low, x high, y low, y high)``.
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    #: The width and height of one cell, which is what turns an area under the surface into a count.
    cell: tuple[float, float] = (1.0, 1.0)
    #: The entries the peak is made of: the surface's integral over the box in cells' worth.
    entries: float = 0.0
    entries_error: float = 0.0
    #: Where the minimiser started and the bounds it kept each parameter in, when it was seeded:
    #: both are part of what made the answer, so a replay that let ROOT choose either would find
    #: another minimum and stop being a replay.
    started: tuple[float, ...] | None = None
    limits: tuple[tuple[float, float] | None, ...] | None = None

    @property
    def curve(self) -> Curve | None:
        """A function of two variables is no curve: a face draws :attr:`surface` instead."""
        return None

    def value(self, name: str) -> float:
        """One parameter by the name the card gives it, or ``nan`` when there is no such name."""
        return next((one.value for one in self.parameters if one.name == name), math.nan)

    def error(self, name: str) -> float:
        """The error on one parameter by that name, or ``nan``."""
        return next((one.error for one in self.parameters if one.name == name), math.nan)

    @property
    def poor(self) -> bool:
        """Whether the fit is a bad description of the cells, at ROOT's own threshold of three."""
        return bool(self.ndf) and self.chi2 / self.ndf > 3.0


def shape_of(name: object) -> Shape | None:
    """The two-variable shape called ``name``, or ``None`` for one the table does not hold."""
    if isinstance(name, Shape):
        return name
    text = str(name).strip()
    return next((one for one in TILES if text in (one.root, one.plain)), None)


def unfitted(sentence: str) -> Tile:
    """A tile that offers nothing and says why in a sentence.

    A picture of three expressions has no two axes for a function of two variables, and the tile
    is where a reader is looking when they wonder why the panel is empty: a row saying it in
    words is what the nine tiles' own refusals are made of, so it is the same shape of answer.
    """
    return Tile(name="two axes", formula="", ok=False, reason=sentence)


def shape_in(model: object) -> Shape | None:
    """The table's shape a *formula* is made of, whether it stands alone or on a plane.

    ``shape_of`` reads the two names a shape has; a formula is neither of those once it is a sum,
    and ``xygaus(0)+[5]+[6]*x+[7]*y`` is a Gaussian all the same - which is what says how to seed
    it, how many parameters come before the plane's, and whether its contours are Gaussian ones.
    """
    text = str(model).strip()
    return shape_of(text) or next(
        (one for one in TILES if text.startswith(f"{one.root}(")), None
    )


def model_of(name: object) -> str:
    """The ``TF2`` formula a menu's *words* stand for, or the text exactly as it was typed.

    The explorer's plain words are what a caller says by name - "2-D Gaussian" - and they become
    the formula a peak is fitted by when the stand menu is where the window left it, the peak on a
    plane, as the one-axis table's own plain names become ``gaus(0)+pol1(3)``. ROOT's own name for
    a shape, ``xygaus``, is already a formula a ``TF2`` takes, and it is what a tile carries when
    *A peak stands on* says nothing: a tile is kept by the formula it carries, so that one is left
    exactly as it is.
    """
    text = str(name).strip()
    found = next((one for one in TILES if text == one.plain), None)
    return text if found is None else formula(found)


def size(shape: object, model: str) -> int:
    """How many parameters a tile's formula has, which is what makes one tile cheaper than another.

    A peak's own count is not its formula's once it stands on a plane: ROOT numbers the plane's
    three after the peak's five, so it is eight parameters to MIGRAD and not five, and a tile that
    sorted by the five would arrive before a paraboloid that costs less.
    """
    found = shape_of(shape)
    if found is None:
        return 0
    return found.npar + (3 if _summed(model, found) else 0)


def stands_on_a_plane(stand: object) -> bool:
    """Whether a peak is offered standing on a plane rather than alone.

    The one-axis menu is offered here unchanged, because a window has one menu and not two, and
    what a line through two variables is, is a plane: *an exponential* and *a parabola* are the same
    answer - the peak stands on the plane - since neither is a two-variable background ROOT's
    ``TF2`` offers as a shape. *Nothing* is a peak fitted on its own.
    """
    about = functions.stand_of(stand)
    if about is None:
        raise ValueError(
            f"a peak stands on nothing, a line, an exponential or a parabola, and {stand!r} is "
            "none of those · choose one of the four the menu offers"
        )
    return bool(about.root)


def formula(shape: object, stand: object = functions.DEFAULT_STAND) -> str:
    """The ROOT formula a tile fits for ``shape``, as ROOT writes it.

    A peak stands on the plane the menu asks for, and the plane's terms start at the peak's own
    parameter count - five for a Gaussian, which is why the note's formula reads
    ``xygaus(0)+[5]+[6]*x+[7]*y`` and not ``xygaus(0)+[0]…``: ROOT's unnumbered sum would give
    both terms the same parameters, and there would be no peak on a background at all.
    """
    found = shape_of(shape)
    if found is None:
        return str(shape).strip()
    if found.kind != "peak" or not stands_on_a_plane(stand):
        return found.root
    first = found.npar
    return f"{found.root}(0)+[{first}]+[{first + 1}]*x+[{first + 2}]*y"


def offered(stand: object = functions.DEFAULT_STAND) -> tuple[tuple[Shape, str], ...]:
    """Every function as the tiles offer it: the shape, and the formula that makes it.

    Each peak is offered twice - alone, and standing on the plane the menu asks for - because
    which of the two describes the picture is exactly what a reader is looking through the tiles to
    find, and a peak whose background is left out answers with a width that is the background's.
    When the menu says *nothing* only the bare ones are offered: there is no plane to stand on, and
    a tile of a plane that was not asked for would be a function nobody chose.
    """
    found: list[tuple[Shape, str]] = []
    for one in TILES:
        found.append((one, one.root))
        if one.kind == "peak" and stands_on_a_plane(stand):
            found.append((one, formula(one, stand)))
    return tuple(found)



#: Every function as the tiles offer it when *A peak stands on* is left where it is: each peak
#: alone and each peak on the plane, because that is what a line through two variables is.
OFFERED = offered()

#: What a click on a flat picture offers, in the note's words with ROOT's own name for the shape
#: beside each: the peak the click landed on, and the same peak tilted - which is the one pair of
#: tiles a reader is deciding between when they are looking at one bump in a heat map. A face
#: builds its menu from this list exactly as it builds the one-axis menu from
#: :data:`~.functions.FUNCTIONS`, so that the words on the menu are the words of the note.
HERE: tuple[tuple[str, str], ...] = (
    ("A 2-D Gaussian peak here", "xygaus"),
    ("A tilted one here", "bigaus"),
)


def clicked(model: object) -> str:
    """The formula a clicked peak is fitted by: the shape, standing on the plane.

    A peak in a window has that window's background under it, which is why a click on one axis
    fits the peak on whatever *A peak stands on* says - and in two variables that background is a
    plane, whose three parameters ROOT numbers after the peak's own. A formula a reader typed is
    left exactly as it was typed, because it is theirs to know what it describes.
    """
    return formula(model)


# -- the fit itself ------------------------------------------------------------------------


def attempt(
    expression: str,
    cells: Cells,
    span: Box,
    marked: Sequence[MarkedShape] = (),
    model: str = "xygaus",
) -> Tile:
    """``model`` fitted to ``cells`` inside the box ``span`` and inside the shapes ``marked``.

    The box is the picture's own: each is fitted to the cells shown, which is the note's rule - to
    the cells whose centre is inside a marked region when anything is marked, which is the two-axis
    counterpart of a fit inside one-axis regions - and not to the run of cells that happen to hold
    something. A distribution is narrowed to its entries because a padded axis of one number has
    nowhere else to put a model's width; a flat picture has a background term to describe the
    padding with, and a box cut back to the occupied cells pins a peak's centre against the edge of
    it the moment the peak stands near that edge, which is the answer ``a parameter ran to the edge
    of what it may be`` and no fit at all. The seed is read from the cells being fitted.
    """
    values = np.asarray(cells.values, dtype=float)
    across, up = _centres(cells.x_edges), _centres(cells.y_edges)
    box = span
    cell = (float(np.mean(np.diff(cells.x_edges))), float(np.mean(np.diff(cells.y_edges))))
    shape = shape_in(model)
    usable = fitted_cells(across, up, box, marked)
    doubt = _hopeless(model, usable)
    if doubt:
        return _refused(model, shape, doubt)
    grid_x, grid_y = np.meshgrid(across, up, indexing="ij")
    try:
        seeds, limits = _started(shape, model, values, usable, box, cell, (grid_x, grid_y))
    except ValueError as why:
        return _refused(model, shape, str(why))
    found = _minimised(expression, cells, model, box, seeds, limits, shape, usable, values, cell)
    return found if not found.ok else _drawn(found, values, usable, cells, box, shape)


def _minimised(expression: str, cells: Cells, model: str, box: Any, seeds: Any, limits: Any,
               shape: Shape | None, usable: np.ndarray[Any, Any],
               values: np.ndarray[Any, Any], cell: tuple[float, float]) -> Tile:  # fmt: skip
    """The engine's fit, timed, and the checks that decide whether its answer may be shown.

    The cells outside what is fitted are set to nothing, which is how ROOT's own fit is told to
    leave a cell out - an empty cell takes no part in a chi-square - and is therefore exactly what
    the exported macro's own binning of the same picture says.
    """
    masked = Histogram.new(f"{expression}_fit", (cells.x_edges, cells.y_edges),
                           np.where(usable, values, 0.0))  # fmt: skip
    started = _fits.CLOCK()
    try:
        found = masked.fit(model, "Q B", box, parameters=seeds, limits=limits)
    except np.linalg.LinAlgError:
        return _refused(model, shape, _fits.NO_SETTLE, seeds)
    except (ValueError, TypeError) as why:
        return _refused(model, shape, str(why), seeds)
    if _fits.CLOCK() - started > BUDGET:
        return _refused(model, shape, _fits.TOO_SLOW, seeds)
    reason = _doubted(found, box, cell, shape, limits)
    if reason:
        return _refused(model, shape, reason, seeds)
    named = _named(found, shape, model)
    return Tile(
        name=tile_name(model, shape), formula=model, ok=True,
        chi2=float(found.chi2), ndf=int(found.ndf), prob=float(found.prob),
        parameters=named, function=found.function,
        covariance=np.asarray(found.covariance, dtype=float),
        peak=bool(shape is not None and shape.kind == "peak"),
        gaussian=bool(shape is not None and shape.gaussian),
        count=int(usable.sum()), box=(box[0][0], box[0][1], box[1][0], box[1][1]), cell=cell,
        started=seeds, limits=None if limits is None else tuple(limits),
    )  # fmt: skip


def tile_name(model: str, shape: Shape | None) -> str:
    """The plain name a tile carries: the shape's own, or the formula a reader typed.

    A peak on a plane says so, because it is one of a pair of tiles that differ in nothing else:
    "2-D Gaussian" and "2-D Gaussian on a plane" are two functions a reader chooses between.
    """
    if shape is None:
        return str(model)
    return f"{shape.plain} on a plane" if _summed(model, shape) else shape.plain


def _drawn(tried: Tile, values: np.ndarray[Any, Any], usable: np.ndarray[Any, Any],
           cells: Cells, box: Any, shape: Shape | None) -> Tile:  # fmt: skip
    """The fit with what is drawn from it: contours, pulls, and the entries under its peak."""
    drawn = replace(tried, surface=_surface(tried, box, preview=True),
                    pulls=_pulls(tried, values, usable, cells))  # fmt: skip
    if not tried.peak or shape is None:
        return drawn
    term = _peak_term(tried.function, shape)
    entries, error = _integral(term, cells, usable, tried.cell, tried.covariance)
    return replace(drawn, entries=entries, entries_error=error)


def _refused(model: str, shape: Shape | None, reason: str,
             started: tuple[float, ...] | None = None) -> Tile:  # fmt: skip
    """A fit that is not shown, with the one plain reason a reader can act on.

    ``started`` is where the minimiser was set down before it ran, and it is recorded even here:
    it is not a number the fit found, so a refusal that carried it would still show no answer - and
    a reader comparing a refusal with the ROOT macro that reproduces it is comparing two seeds.
    """
    return Tile(name=tile_name(model, shape), formula=model, ok=False, reason=reason,
                started=started)  # fmt: skip


# -- what the cells are --------------------------------------------------------------------


def _centres(edges: Any) -> np.ndarray[Any, Any]:
    """The middle of each bin of one axis, which is where a cell is asked about."""
    held = np.asarray(edges, dtype=float)
    return (held[:-1] + held[1:]) / 2


def fitted_cells(
    across: np.ndarray[Any, Any],
    up: np.ndarray[Any, Any],
    box: Box,
    marked: Sequence[MarkedShape] = (),
) -> np.ndarray[Any, Any]:
    """Which cells take part: those inside the box, and inside a marked shape when any is marked.

    A cell is in or out by its centre, which is ROOT's own rule for a bin under a range, so that
    the cut a region writes - ``5300 <= mass && mass < 5420 && …`` - passes exactly the cells the
    fit was made to.
    """
    (x_low, x_high), (y_low, y_high) = box
    found = (across >= x_low) & (across < x_high)
    inside_box = found[:, None] & ((up >= y_low) & (up < y_high))[None, :]
    return inside_box if not marked else inside_box & _inside(marked, across, up)


def _inside(marked: Sequence[MarkedShape], across: np.ndarray[Any, Any],
            up: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:  # fmt: skip
    """The cells inside any of the marked shapes, by the edge rules each shape's cut is read by."""
    grid_x, grid_y = np.meshgrid(across, up, indexing="ij")
    taken = np.zeros(grid_x.shape, dtype=bool)
    for one in marked:
        taken |= inside(one, grid_x, grid_y)
    return taken


# -- where the fit starts ------------------------------------------------------------------


def _hopeless(model: str, usable: np.ndarray[Any, Any]) -> str:
    """Why these cells cannot carry ``model``, or nothing at all when they can.

    Two questions, in the order a reader would ask them: is there a cell in the box at all, and has
    the model more parameters than there are cells to determine them with.
    """
    if not usable.any():
        return _fits.NOTHING
    enough = _counted(model)
    if isinstance(enough, str):
        return enough
    return _fits.TOO_FEW if int(usable.sum()) <= enough else ""


def _counted(model: str) -> int | str:
    """How many parameters a formula takes, or the sentence the engine refused it with."""
    try:
        return Model(model, model, range=((0.0, 1.0), (0.0, 1.0))).npar
    except (ValueError, TypeError) as why:
        return str(why)


def _started(shape: Shape | None, model: str, values: np.ndarray[Any, Any],
             usable: np.ndarray[Any, Any], box: Any, cell: tuple[float, float],
             grids: tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]
             ) -> tuple[tuple[float, ...] | None, list[Any] | None]:  # fmt: skip
    """The numbers to start from and the bounds to keep them in.

    A plane, a paraboloid and an exponential are linear in their parameters and ROOT solves them
    exactly from wherever they start, so they are handed nothing: the engine's own initialisation
    of them is the answer. A peak is seeded, because a two-variable fit of five or six parameters
    begun at ``Init2DGaus`` answers with a height squared and never arrives - and a formula a
    reader typed is theirs to know, so it is fitted the way ROOT fits it.
    """
    if shape is None or shape.kind != "peak":
        return None, None
    grid_x, grid_y = grids
    filled = usable & (values > 0)
    measured = guesses.peak_seed_2d(grid_x[filled], grid_y[filled], values[filled])
    peak = [measured["constant"], measured["mean_x"], measured["sigma_x"],
            measured["mean_y"], measured["sigma_y"]]  # fmt: skip
    behind = _plane(values, usable, grids, peak) if _summed(model, shape) else []
    seeds = (*peak, *([measured["rho"]] if _tilted(shape) else ()), *behind)
    return seeds, _limits(shape, model, values[usable], box, cell)


def _summed(model: str, shape: Shape) -> bool:
    """Whether the formula is the shape *plus a plane*, and so is a sum of two terms."""
    return shape.kind == "peak" and str(model).strip() != shape.root


def _tilted(shape: Shape) -> bool:
    """Whether the shape carries a correlation, which is ``bigaus``'s sixth parameter."""
    return shape.parameters[-1] == TILTED[-1]


def _plane(values: np.ndarray[Any, Any], usable: np.ndarray[Any, Any],
           grids: tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]],
           peak: Sequence[float]) -> list[float]:  # fmt: skip
    """The plane's start: the least-squares plane through the cells the peak does not reach.

    It is the two-axis counterpart of the one-variable background fitted to the outer fifth of the
    bins: a plane fitted to *every* cell is fitted mostly to the peak, and a peak asked to stand on
    its own shoulder starts somewhere it has to climb out of. The cells within three sigma of the
    seed's centre are therefore left out, and a box so full of peak that none is left falls back to
    every cell it has.
    """
    grid_x, grid_y = grids
    far = (np.abs(grid_x - peak[1]) >= 3 * peak[2]) | (np.abs(grid_y - peak[3]) >= 3 * peak[4])
    chosen = usable & far & (values > 0)
    if int(chosen.sum()) < 4:
        chosen = usable & (values > 0)
    design = np.column_stack([np.ones(int(chosen.sum())), grid_x[chosen], grid_y[chosen]])
    solved, *_ = np.linalg.lstsq(design, values[chosen], rcond=None)
    return [float(one) for one in solved]


def _limits(shape: Shape, model: str, held: np.ndarray[Any, Any], box: Any,
            cell: tuple[float, float]) -> list[Any]:  # fmt: skip
    """The bounds each parameter is kept in, where a bound is a statement about what a number means.

    A peak's height is at or above nought and below ten times everything the fit was made of - the
    height of a peak in a picture of twenty thousand entries is not two hundred thousand of them -
    and a peak's yield is bounded by the same number because the two shapes ROOT writes as a
    normalised density, ``bigaus`` above all, count their first parameter in entries and not in
    height: bounding it by ten times the tallest cell bounds an entries' worth by a height's, which
    is a thousand cells' worth of factors out for a peak three cells wide. Its centres are inside
    the box it was fitted in, and each width lies between half a cell - a peak the picture cannot
    resolve - and the box, since a width wider than the box is no peak in it. A correlation is
    inside plus or minus one by its own definition. The plane's parameters are bounded by nothing:
    a background may fall, and its fall is a slope.
    """
    bounds: list[Any] = [
        (0.0, HEIGHT_SHARE * float(np.sum(held))),
        (box[0][0], box[0][1]), (cell[0] / 2, _size(box, 0)),
        (box[1][0], box[1][1]), (cell[1] / 2, _size(box, 1)),
    ]  # fmt: skip
    if _tilted(shape):
        bounds.append((-0.9, 0.9))
    count = shape.npar + (3 if _summed(model, shape) else 0)
    return bounds + [None] * (count - len(bounds))


def _size(box: Any, axis: int) -> float:
    """How wide one axis of the box is."""
    return float(box[axis][1] - box[axis][0])


# -- what the fit is worth -----------------------------------------------------------------


def _doubted(found: Any, box: Any, cell: tuple[float, float], shape: Shape | None,
             limits: Sequence[Any] | None = None) -> str:  # fmt: skip
    """Why the fit found nothing that may be shown, or nothing at all when it may be.

    The questions are asked in the order a reader would put them: did it settle; does the peak have
    a height and two widths at all; are its centres inside the box and its widths narrower than it;
    is any number pinned against a bound; and is any error wider than the box it is an error about.
    """
    if not found.valid or int(found.status) != 0:
        return _fits.NO_SETTLE
    values = np.asarray(found.parameters, dtype=float)
    errors = np.asarray(found.errors, dtype=float)
    if shape is None or shape.kind != "peak":
        return _spread(errors, box, ())
    return (_peak_doubt(values, box, cell) or _bound(values, box, limits)
            or _spread(errors, box, (1, 2, 3, 4)))  # fmt: skip


def _peak_doubt(values: np.ndarray[Any, Any], box: Any, cell: tuple[float, float]) -> str:
    """Whether a peak came out with nothing to show, off the box, or wider than it.

    A height or a width of nought is a fit that found no bump; a centre outside the box is a peak
    booked half off the picture, which a two-axis fit reaches exactly as a one-axis fit did on an
    axis the automatic binning had padded; a width below half a cell is a peak the picture cannot
    resolve; and a width wider than the box is a bell whose flanks are outside the picture.
    """
    if not (values[0] > 0 and values[2] > 0 and values[4] > 0):
        return _fits.NO_PEAK
    low, high = min(values[2], values[4]), max(values[2], values[4])
    if low < min(cell) / 2:
        return _fits.NARROW
    return _centre_doubt(values, box) or (WIDER if high > max(_size(box, 0), _size(box, 1)) else "")


def _centre_doubt(values: np.ndarray[Any, Any], box: Any) -> str:
    """Whether a peak's two centres lie inside the box it was fitted in."""
    inside_x = box[0][0] <= values[1] <= box[0][1]
    inside_y = box[1][0] <= values[3] <= box[1][1]
    return "" if inside_x and inside_y else OUTSIDE


def _bound(values: np.ndarray[Any, Any], box: Any, limits: Sequence[Any] | None) -> str:
    """Whether any parameter ended on one of the limits the fit was given.

    A value a millionth of the box away from one of them is on it. A width on its lower bound is a
    peak narrower than the picture's cells and is told in its own words, because "draw it in more
    bins" is the advice and "mark a region" is not. A formula a reader typed was given no limits at
    all, and then there is no bound for anything to have ended on.
    """
    if limits is None:
        return ""
    for at, value in enumerate(values):
        pair = limits[at] if at < len(limits) else None
        low, high = (None, None) if pair is None else (pair[0], pair[1])
        if _stuck(value, box, low, high):
            return _fits.NARROW if at in (2, 4) else _fits.ON_A_LIMIT
    return ""


def _stuck(value: float, box: Any, low: float | None, high: float | None) -> bool:
    """Whether ``value`` sits on one of its bounds, within a millionth of the box."""
    slack = ON_A_BOUND * max(_size(box, 0), _size(box, 1))
    return bool(low is not None and abs(value - low) <= slack) or bool(
        high is not None and abs(value - high) <= slack
    )


def _spread(errors: np.ndarray[Any, Any], box: Any, where: Sequence[int]) -> str:
    """Whether any error is not a number, or is wider than the box it is an error about.

    Only the parameters that are lengths are held against the box - a peak's centres and widths -
    because a height is in cells' worth of entries and comparing a count with a length is not a
    comparison at all.
    """
    if not np.isfinite(errors).all():
        return _fits.BAD_ERROR
    room = ERROR_SHARE * max(_size(box, 0), _size(box, 1))
    return _fits.BAD_ERROR if any(abs(float(errors[at])) > room for at in where) else ""


# -- the clicked peak ---------------------------------------------------------------------


def click_window(cells: Cells, x: float, y: float) -> Box:
    """The box a clicked two-variable peak is fitted in, found from the cells about the click.

    A click on one axis reads the peak it landed on - the tallest bin a climb reaches, that peak's
    full width at half maximum, 2.6 of those widths either side - and a click on two reads the
    same peak twice. The climb is over the cells in both directions at once, because it is a
    cell and not a column the click landed in; each width is then read off the profile through the
    peak on its own axis, so that a picture whose axes are measured in different units - a mass in
    GeV and a lifetime in picoseconds - is given a window in each of its own.

    A click with no peak under it is refused in the sentence the one-axis window refuses it in,
    and for the same reason: a window drawn round a fluctuation is a window fitted to nothing.

    The second width is read through the middle of the first: a peak whose axes are not the
    picture's - a tilted Gaussian, which is one of the two shapes a click offers - has a ridge that
    runs across the picture, and the profile through the cell that was climbed to would be a
    profile of that ridge's flank rather than of the peak.
    """
    values = np.asarray(cells.values, dtype=float)
    across, up = _centres(cells.x_edges), _centres(cells.y_edges)
    top_x, top_y = _summit(values, _landed(across, up, x, y))
    low, high = _fits.peak_window(across, values[:, top_y], float(across[top_x]))
    middle = int(np.argmin(np.abs(across - (low + high) / 2)))
    return (low, high), _fits.peak_window(up, values[middle, :], float(up[top_y]))


def _landed(across: np.ndarray[Any, Any], up: np.ndarray[Any, Any], x: float,
            y: float) -> tuple[int, int]:  # fmt: skip
    """The cell a click landed in: the one nearest it on each axis, as a bin under a value is."""
    return (int(np.argmin(np.abs(across - float(x)))), int(np.argmin(np.abs(up - float(y)))))


def _summit(values: np.ndarray[Any, Any], at: tuple[int, int]) -> tuple[int, int]:
    """The tallest cell a climb from ``at`` reaches, one cell at a time in four directions.

    The two-axis counterpart of the one-axis climb: step to a taller neighbour and stop when there
    is none, so that what is read is the peak the reader pointed at and not the tallest cell of
    the picture. The steps are bounded by the share of the axis a click may climb, as they are on
    one axis, so that a click on a plain slope walks up it and a click on a plateau stops at once.
    """
    here = at
    for _ in range(max(int(_fits.REACH * max(values.shape)), 1)):
        taller = _taller(values, here)
        if taller is None:
            break
        here = taller
    return here


def _taller(values: np.ndarray[Any, Any], at: tuple[int, int]) -> tuple[int, int] | None:
    """The tallest of the four cells beside ``at`` that is taller than it, or ``None``.

    The four and not the eight: a diagonal step crosses a cell's corner, and a peak standing
    beside a lower one shares only an edge with it - so stepping diagonally would let the climb
    cross the col between two bumps and call the taller bump's flank its own.
    """
    across, up = values.shape
    steps = ((1, 0), (-1, 0), (0, 1), (0, -1))
    beside = [(at[0] + step_x, at[1] + step_y) for step_x, step_y in steps]
    here = [one for one in beside
            if 0 <= one[0] < across and 0 <= one[1] < up and values[one] > values[at]]  # fmt: skip
    return max(here, key=lambda one: float(values[one])) if here else None


# -- what is drawn and what is read off ----------------------------------------------------


def _surface(tried: Tile, box: Any, preview: bool) -> Surface:
    """The fitted heights on a grid, with the levels a face cuts its contours at."""
    across = np.linspace(box[0][0], box[0][1], CONTOURS)
    up = np.linspace(box[1][0], box[1][1], CONTOURS)
    grid_x, grid_y = np.meshgrid(across, up, indexing="ij")
    z = np.asarray(tried.function(grid_x.ravel(), grid_y.ravel()), dtype=float)
    return Surface(x=across, y=up, z=z.reshape(grid_x.shape), levels=_levels(tried, z),
                   label=tried.name, preview=preview)  # fmt: skip


def _levels(tried: Tile, z: np.ndarray[Any, Any]) -> tuple[float, ...]:
    """The heights the surface is cut at: a Gaussian's three sigmas, or five even heights.

    One, two and three sigma of a two-variable Gaussian hold 39%, 86% and 99% of what it is made
    of, and its height at each is ``exp(-k^2 / 2)`` of the peak's - so the ellipses a face draws are
    the ones a reader counts sigma in, and they stand *above* whatever the peak stands on. A
    function that is no Gaussian peak is cut at five even heights between what it reaches, because
    a Landau's flanks and a polynomial's bowl have no sigmas to speak of.
    """
    if not (tried.peak and tried.gaussian):
        return _even(z)
    base = float(np.min(z))
    top = max(float(np.max(z)), base + 1e-12)
    return tuple(base + (top - base) * math.exp(-half) for half in SIGMA_HEIGHTS)


def _even(z: np.ndarray[Any, Any]) -> tuple[float, ...]:
    """Five heights between what a surface reaches, inside its own least and greatest."""
    low, high = float(np.min(z)), float(np.max(z))
    if not high > low:
        return (low,)
    edges = np.linspace(low, high, EVEN_LEVELS + 2)
    return tuple(float(one) for one in edges[1:-1])


def projected(cells: Cells, axes: Sequence[str]) -> tuple[tuple[Bars, ...], tuple[Bars, ...]]:
    """The cells' own projections, one strip an axis: the data over a kept fit, projected.

    A flat picture with regions projects the entries it read onto the picture's binning; a picture
    with a kept fit on it and no region marked needs the same two strips, and its cells are in
    hand already - so a column of the heat map is summed here rather than the file read a second
    time. What a strip holds is what the heat map's column holds, which is the projection
    ``ProjectionX`` and ``ProjectionY`` make of the same bins.
    """
    values = np.asarray(cells.values, dtype=float)
    return ((_strip(cells.x_edges, values.sum(axis=1), f"{axes[0]} shown"),),
            (_strip(cells.y_edges, values.sum(axis=0), f"{axes[1]} shown"),))


def _strip(edges: Any, heights: np.ndarray[Any, Any], label: str) -> Bars:
    """One strip's bars: the counts a heat map's column or row holds, with Poisson errors.

    A cell holding a negative weight has no Poisson error to speak of, so the error of a strip
    that sums to less than nothing is taken from nought rather than from a square root of one.
    """
    counts = np.asarray(heights, dtype=float)
    return Bars(edges=np.asarray(edges, dtype=float), values=counts,
                errors=np.sqrt(np.clip(counts, 0.0, None)), label=label)  # fmt: skip


def projections(tried: Tile, cells: Cells) -> tuple[Curve, ...]:
    """The fitted surface's own projections, one strip an axis, x first.

    The strips beside a flat picture draw the data's projections, and the fit's own drawn over
    them is where a two-variable fit that is wrong in shape is seen first: a ridge the model
    misses is a red line beside the bars it should be lying on. A cell's fitted height is what the
    fit says that cell holds, so a column's projection is the heights down it summed - the number
    the strip above the frame counts from the data, on the same bins, which is what makes the two
    comparable at all.
    """
    assert tried.function is not None  # a tile with numbers to project is a tile that was fitted
    across, up = _centres(cells.x_edges), _centres(cells.y_edges)
    grid_x, grid_y = np.meshgrid(across, up, indexing="ij")
    heights = _evaluated(tried.function, np.column_stack([grid_x.ravel(), grid_y.ravel()]))
    below = heights.reshape(grid_x.shape)
    return (Curve(x=across, y=below.sum(axis=1), label=tried.name),
            Curve(x=up, y=below.sum(axis=0), label=tried.name))


def _pulls(tried: Tile, values: np.ndarray[Any, Any], usable: np.ndarray[Any, Any],
           cells: Cells) -> Cells:  # fmt: skip
    """``(cell - surface) / error`` for every cell the fit was made to, and nothing elsewhere.

    The error is the cell's own Poisson one, with an empty cell given one rather than nought - the
    map a ROOT user draws by hand beside a fitted pad, and the fastest way to see that a
    two-variable fit is wrong in shape where a chi-square per cell is only wrong on average.
    """
    grid_x, grid_y = np.meshgrid(_centres(cells.x_edges), _centres(cells.y_edges), indexing="ij")
    heights = np.asarray(tried.function(grid_x.ravel(), grid_y.ravel()), dtype=float)
    errors = np.sqrt(np.where(values > 0, values, 1.0))
    pulls = (values - heights.reshape(values.shape)) / errors
    return Cells(x_edges=cells.x_edges, y_edges=cells.y_edges,
                 values=np.where(usable, pulls, np.nan))  # fmt: skip


def _peak_term(function: Any, shape: Shape) -> Any:
    """The peak's own term of a fitted function, which is the bump and not the plane under it.

    The entries a peak is made of are the area under the peak and not under what it stands on, so
    the term is built again from the shape's own formula at the parameters the fit found: a
    Gaussian's height and widths, and none of the plane's.
    """
    term = Model("peak", shape.root, range=((0.0, 1.0), (0.0, 1.0)))
    term.set_parameters(*[float(one) for one in function.parameters[: shape.npar]])
    return term


def _integral(function: Any, cells: Cells, usable: np.ndarray[Any, Any],
              cell: tuple[float, float], covariance: Any) -> tuple[float, float]:  # fmt: skip
    """The entries under the peak: its integral over the fitted cells, in counts, and its error.

    Two Gauss nodes an axis in each cell is exact to a Gaussian's twelfth figure across a cell, and
    cells are what the fit is made of - so the number is what is under the peak in the cells that
    were fitted, which is what a reader means by the entries. The error is that integral's gradient
    against the fit's own covariance, which is how a yield's error is read off a fit whose
    parameters are correlated with one another.
    """
    asked, weights = _quadrature(cells, np.argwhere(usable))
    area = float(cell[0] * cell[1])
    total = float(np.sum(weights * _evaluated(function, asked)))
    gradient = _gradient(function, asked, weights)
    return total / area, _propagated(gradient, np.asarray(covariance, dtype=float)) / area


def _quadrature(cells: Cells,
                which: np.ndarray[Any, Any]) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """The points and the weights of every fitted cell's integral, four points to a cell.

    ``which`` is the ``(ix, iy)`` of each cell that takes part, so the arrays are four times that
    long and one cell's four points are its two nodes on each axis. The weights carry the cell's own
    width and height, so that the sum of them is the area of the cells an area is divided by.
    """
    across, up = np.asarray(cells.x_edges, dtype=float), np.asarray(cells.y_edges, dtype=float)
    x_low, x_high = across[which[:, 0]], across[which[:, 0] + 1]
    y_low, y_high = up[which[:, 1]], up[which[:, 1] + 1]
    x_mid, x_half = (x_low + x_high) / 2, (x_high - x_low) / 2
    y_mid, y_half = (y_low + y_high) / 2, (y_high - y_low) / 2
    node = np.asarray(GAUSS_NODES, dtype=float)
    weight = np.asarray(GAUSS_WEIGHTS, dtype=float)
    points_x = np.repeat(x_mid[:, None] + x_half[:, None] * node[None, :], 2, axis=1)
    points_y = np.tile(y_mid[:, None] + y_half[:, None] * node[None, :], 2)
    scale = (x_half * y_half)[:, None] * np.repeat(weight, 2) * np.tile(weight, 2)
    return np.column_stack([points_x.ravel(), points_y.ravel()]), scale.ravel()


def _evaluated(function: Any, asked: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """The function at every quadrature point, as an array of heights."""
    return np.asarray(function(asked[:, 0], asked[:, 1]), dtype=float)


def _gradient(function: Any, asked: np.ndarray[Any, Any],
              weights: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:  # fmt: skip
    """How the integral moves when each parameter moves, and the parameters put back."""
    best = np.array(function.parameters, dtype=float)
    slopes = np.zeros(len(best), dtype=float)
    for at in range(len(best)):
        step = max(abs(best[at]), 1.0) * 1e-6
        slopes[at] = _moved(function, best, at, step, asked, weights)
    function.parameters = best
    return slopes


def _moved(function: Any, best: np.ndarray[Any, Any], at: int, step: float,
           asked: np.ndarray[Any, Any], weights: np.ndarray[Any, Any]) -> float:  # fmt: skip
    """The integral with one parameter moved up and then down, halved over the step."""
    above, below = best.copy(), best.copy()
    above[at], below[at] = best[at] + step, best[at] - step
    function.parameters = above
    up = float(np.sum(weights * _evaluated(function, asked)))
    function.parameters = below
    down = float(np.sum(weights * _evaluated(function, asked)))
    return (up - down) / (2 * step)


def _propagated(gradient: np.ndarray[Any, Any], covariance: np.ndarray[Any, Any]) -> float:
    """The error an integral carries, from the fit's own covariance: ``sqrt(g C g)``."""
    if not covariance.size:
        return 0.0
    kept = covariance[: len(gradient), : len(gradient)]
    return math.sqrt(max(float(np.asarray(gradient) @ kept @ np.asarray(gradient)), 0.0))


# -- the tile's names, its card and its summary --------------------------------------------


def _named(found: Any, shape: Shape | None, model: str) -> tuple[_fits.Parameter, ...]:
    """The fitted numbers under the names the result card lists them by.

    ROOT *names* a single shape's parameters and *numbers* the parameters of a sum, which is why a
    peak on a plane answers ``p0``…``p7``: the card then says which of them is the Gaussian's mean
    and which the plane's slope - "Mean x (p1)" - so that ROOT's ``[5]`` in the macro is
    recognisably the same number as the card's row. A formula the table does not hold has no names
    but the engine's own.
    """
    names = _card_names(shape, model, len(found.parameters)) or tuple(
        str(one) for one in found.parameter_names
    )
    return tuple(
        _fits.Parameter(name, float(value), float(error))
        for name, value, error in zip(names, found.parameters, found.errors, strict=False)
    )


def _card_names(shape: Shape | None, model: str, count: int) -> tuple[str, ...]:
    """What the card calls each parameter: the shape's own names, ROOT's beside them in a sum."""
    if shape is None:
        return ()
    if not _summed(model, shape):
        return shape.parameters
    own = tuple(f"{name} (p{at})" for at, name in enumerate(shape.parameters))
    return own + tuple(f"p{at}" for at in range(shape.npar, count))


def card(tried: Tile) -> tuple[tuple[str, str], ...]:
    """A kept two-variable fit as the result card lists it: every number with its error.

    A reader deciding whether two studies agree needs the error beside each number, and the peak's
    area is written in the note's own words for it - "Entries in the peak" - because a count is what
    the number is. The figures of merit follow, in the order the one-variable card gives them.
    """
    rows = [(one.name, _format.with_error(one.value, one.error)) for one in tried.parameters]
    if tried.peak:
        rows.append((_format.ENTRIES,
                     _format.with_error(tried.entries, tried.entries_error)))  # fmt: skip
    figures = summary(tried)
    rows += [(name, _format.number(figures[name]))
             for name in ("chi2/ndf", "prob") if name in figures]  # fmt: skip
    return tuple(rows)


def summary(tried: Tile) -> dict[str, float]:
    """A kept fit's answer as named numbers, for a card, a table, or a caller that checks it.

    Every parameter is here under its card's name, then the two numbers a two-variable study exists
    to produce - what the peak is made of, and how far its axes are from the picture's - and then
    the figures of merit, because a reader shown a number is entitled to know what the fit thought
    of the cells it came from.
    """
    answer = {one.name: one.value for one in tried.parameters}
    if tried.peak:
        answer[_format.ENTRIES] = tried.entries
    answer["correlation"] = correlation(tried)
    answer["chi2"] = tried.chi2
    answer["ndf"] = float(tried.ndf)
    if tried.ndf > 0:
        answer["chi2/ndf"] = tried.chi2 / tried.ndf
    answer["prob"] = tried.prob
    return answer


def correlation(tried: Tile) -> float:
    """The correlation the fit found between its two widths, ``nan`` where it found none.

    A tilted Gaussian has one of its own and it is that parameter: its sixth answer *is* how far
    the picture's axes are from the peak's. Any other peak's is read off the covariance - how the
    two widths' errors move together - which is nought for a fit that has nothing to say about it,
    and ``nan`` where there is no covariance at all.
    """
    if not tried.peak or tried.covariance is None:
        return math.nan
    if _tilted_shape(tried):
        return tried.parameters[5].value
    covariance = np.asarray(tried.covariance, dtype=float)
    if covariance.shape[0] < 5:
        return math.nan
    spread = math.sqrt(max(covariance[2, 2] * covariance[4, 4], 0.0))
    return float(covariance[2, 4] / spread) if spread else math.nan


def _tilted_shape(tried: Tile) -> bool:
    """Whether the fitted model is a tilted Gaussian, whose sixth parameter is its correlation."""
    return bool(tried.gaussian and len(tried.parameters) >= 6
                and tried.parameters[5].name.startswith("Rho"))  # fmt: skip
