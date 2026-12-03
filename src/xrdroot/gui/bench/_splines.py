"""The spline tile: ROOT's ``TSpline3`` through knots whose heights a linear solve found.

A spline is the smooth line a spreadsheet draws through a chart's points, and here it is a fit
like any other tile: ROOT's own ``TSpline3`` - the same coefficients, so a macro replaying it
draws the same curve - through knots standing evenly among the bins being fitted, with the
heights at those knots as the parameters. Because a spline is *linear* in the heights of its
knots, the whole fit is one weighted least-squares solve: exact, with no minimiser to converge,
and with the covariance of the heights falling out of the same solve. That is why this module
has no seeds, bounds or refusals of the kind :mod:`~. _fits` needs - only two: fewer than three
bins to place three knots on, and a solve that does not answer.

Two things here are not about fitting at all, and both exist for the sake of the *search*. How
many knots a spline should have is a question about the bins, and the answer is "the fewest that
describe them": the smallest count, from three upward, whose fit has a chi-square probability
above one per cent. Finding that answer means trying 3, 4, 5 … and stopping, which on a hundred
bins is forty-odd solves - so the design matrix is built once per count and sampled in one
NumPy pass rather than column by column, and the fit for each count is solved with
``lstsq``. The answer itself is then fitted again by :func:`~xrdroot.spline.fit_spline`, which
is the one place the heights and their covariance come from.

The third thing here is the side-band estimate. A spline fitted to the bins inside two regions
predicts across the gap between them like any other smooth function, and the error on that
prediction is exact rather than numerical: the integral over the gap is linear in the knot
heights, so its gradient is the integral of each knot's unit spline, and the variance is that
gradient contracted with the covariance.
"""

from __future__ import annotations

import itertools
from dataclasses import replace
from typing import Any

import numpy as np

from ...spline import CUBIC, QUINTIC, Spline, fit_spline, knot_positions
from ...stats import prob
from . import _fits, functions
from ._format import THROUGH, fit_rows, with_error
from ._picture import curve_of
from .plotdata import Curve

__all__ = [
    "CUBIC",
    "HOPELESS",
    "LEAST",
    "PROBABILITY",
    "QUINTIC",
    "SplineCurve",
    "boxed",
    "counted",
    "found",
    "is_spline",
    "kind_of",
    "order_of",
    "attempt",
]

#: The probability a knot count's fit has to reach to count as describing the bins: one per cent,
#: the note's own threshold. A spline that misses the bins by more than chance allows is not a
#: description of them, and a reader asked to start at such a count would be reading a line that
#: is too stiff for the data.
PROBABILITY = 0.01

#: The fewest knots a spline is offered with: three, because two are a single cubic and a
#: "spline" of one interval is a curve with no freedom to bend anywhere.
LEAST = 3

#: What a spline says when the bins cannot carry it: fewer than :data:`LEAST` of them, which is
#: fewer knots than a spline has. The sentence says what to do, like every other refusal here.
HOPELESS = (
    "a spline needs three knots and therefore three bins · widen the range, or draw the "
    "expression in more bins"
)

#: What a spline says when the solve gave nothing a reader could use: a height that is not a
#: number is a fit that did not happen, and a fit that did not happen shows no numbers at all.
UNSOLVED = (
    "the knots could not be solved for · these bins do not determine a spline · widen the "
    "range, or ask for fewer knots"
)

#: The words a reader chooses the order of a spline with, and ROOT's own class for each: a cubic
#: keeps three derivatives continuous between the knots, a quintic five.
KINDS: dict[str, int] = {"cubic": CUBIC, "quintic": QUINTIC}

#: ROOT's class for each order, which is what the macro declares and the tile is drawn from.
CLASSES: dict[int, str] = {CUBIC: "TSpline3", QUINTIC: "TSpline5"}

#: The four-point Gauss-Legendre rule's nodes and weights on ``[-1, 1]``, or half of them: a
#: spline is a polynomial of degree three or five between each pair of knots, and this rule
#: integrates a polynomial of degree seven exactly, so an integral over one piece is exact.
NODES = (-0.8611363115940526, -0.3399810435848563, 0.3399810435848563, 0.8611363115940526)
WEIGHTS = (0.3478548451374538, 0.6521451548625461, 0.6521451548625461, 0.3478548451374538)


def is_spline(model: object) -> bool:
    """Whether a menu label or a formula names the spline tile, in either of the words it has."""
    text = str(model).strip()
    return text in (functions.SPLINE.plain, functions.SPLINE.root, *CLASSES.values())


def order_of(kind: object) -> int:
    """ROOT's order for the word a reader chooses or the class a macro declares, or a sentence."""
    text = str(kind).strip().lower()
    declared = {name.lower(): order for order, name in CLASSES.items()}
    order = KINDS.get(text, declared.get(text))
    if order is None:
        raise ValueError(
            f"a spline is cubic or quintic and {kind!r} is neither · choose "
            f"{' or '.join(repr(one) for one in KINDS)}, which are ROOT's TSpline3 and TSpline5"
        )
    return order


def kind_of(order: int) -> str:
    """The word for ROOT's order, which is what the tile and the session call it."""
    return next((name for name, one in KINDS.items() if one == order), "cubic")


class SplineCurve:
    """A spline through fitted knots, as the callable a fit result carries.

    A face draws it and a side band integrates it, so it answers at points and over a range, and
    its integral over a range comes with the gradient of that integral in the knot heights - which
    is what turns the covariance into the error on a background.
    """

    __slots__ = ("heights", "order", "xs", "_table")

    def __init__(self, order: int, xs: Any, heights: Any) -> None:
        self.order = order
        self.xs = np.asarray(xs, dtype=float)
        self.heights = np.asarray(heights, dtype=float)
        self._table: np.ndarray[Any, Any] | None = None

    @property
    def knots(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Where the spline was free to bend, and how high it is there: what a face circles."""
        return (self.xs, self.heights)

    def __call__(self, x: Any) -> np.ndarray[Any, Any]:
        """Its value at every ``x``, by the arithmetic of the spline itself."""
        points = np.asarray(x, dtype=float).ravel()
        return Spline(self.order, self.xs, self.heights).values(points)

    def integral(self, low: float, high: float) -> float:
        """Its integral between two ends, in the units the fitted bins are in counts per bin.

        A range given backwards is an integral backwards, as ``TF1::Integral`` answers it: two
        ends are a direction, and a caller that mixed them up should not be given a positive
        number to hide it.
        """
        if high < low:
            return -self.integral(high, low)
        points, mass = self._quadrature(low, high)
        return float(mass @ (self._sampled(points) @ self.heights))

    def gradient(self, low: float, high: float) -> np.ndarray[Any, Any]:
        """How that integral moves as each knot's height moves: the spline is linear in them."""
        if high < low:
            return -self.gradient(high, low)
        points, mass = self._quadrature(low, high)
        return np.asarray(mass @ self._sampled(points), dtype=float)

    def _quadrature(self, low: float, high: float,
                    ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:  # fmt: skip
        """The points and weights that integrate the spline exactly from ``low`` to ``high``.

        A spline is one polynomial per pair of knots, so the range is cut at every knot it
        crosses and :data:`NODES` is applied to each piece: ROOT's own ``Eval`` answers on either
        side of a knot, and outside the knots it extrapolates the end polynomial exactly as
        ``Eval`` does, so a gap that runs past the last knot is answered the same way ROOT
        answers it.
        """
        ends = sorted({float(low), float(high), *[float(one) for one in self.xs
                                                  if low < one < high]})  # fmt: skip
        points, mass = [], []
        for first, second in itertools.pairwise(ends):
            half, middle = (second - first) / 2.0, (first + second) / 2.0
            points.append(middle + half * np.asarray(NODES, dtype=float))
            mass.append(half * np.asarray(WEIGHTS, dtype=float))
        return np.concatenate(points), np.concatenate(mass)

    def _sampled(self, points: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """The value each knot's unit height gives at ``points``, as one row per point."""
        if self._table is None:
            self._table = _table(self.xs, self.order)
        return _sampled(points, self.xs, self._table, self.order)


# -- the fit's matrix, and what it costs ------------------------------------------------------


def _table(xs: np.ndarray[Any, Any], order: int) -> np.ndarray[Any, Any]:
    """The coefficients each knot's unit height produces: ``table[knot, height]``.

    ROOT builds a spline's coefficients by solving one linear system, so the coefficients of the
    spline through any heights are those of the unit splines summed in the same proportion - and
    the unit splines are one build each, which is the only per-column work left. Sampling *that*
    table with NumPy instead of asking each spline for its values one bin at a time is what keeps
    the search for a knot count to a tenth of a second rather than a minute.
    """
    count = len(xs)
    kept = 7 if order == QUINTIC else 5
    table = np.empty((count, count, kept - 1))
    for column in range(count):
        heights = np.zeros(count)
        heights[column] = 1.0
        built = Spline(order, xs, heights)
        for at, knot in enumerate(built.knots):
            table[at, column] = knot.coefficients()[1:kept]
    return table


def _sampled(points: np.ndarray[Any, Any], xs: np.ndarray[Any, Any],
             table: np.ndarray[Any, Any], order: int) -> np.ndarray[Any, Any]:  # fmt: skip
    """``table`` taken to ``points``: the polynomial each point falls in, by Horner's rule.

    The knot a point belongs to is found as ROOT finds it - the last knot the point lies past, a
    cubic answering from the interval before the last - so what is sampled is ROOT's spline and
    not an approximation of it.
    """
    at = np.clip(np.searchsorted(xs, points, side="left") - 1, 0, len(xs) - 1)
    if order == CUBIC:
        at = np.minimum(at, len(xs) - 2)
    positioned = points - xs[at]
    coefficients = table[at]
    total = coefficients[..., -1]
    for power in range(coefficients.shape[-1] - 2, -1, -1):
        total = coefficients[..., power] + positioned[:, None] * total
    return np.asarray(total, dtype=float)


def _chi2(centres: np.ndarray[Any, Any], counts: np.ndarray[Any, Any],
          errors: np.ndarray[Any, Any], xs: np.ndarray[Any, Any],
          order: int) -> tuple[float, int]:  # fmt: skip
    """The chi-square of the best spline through ``xs``, and the degrees of freedom it leaves."""
    design = _sampled(centres, xs, _table(xs, order), order)
    weight = 1.0 / errors
    heights = np.linalg.lstsq(design * weight[:, None], counts * weight, rcond=None)[0]
    residual = (counts - design @ heights) * weight
    return float(residual @ residual), len(centres) - len(xs)


def found(centres: Any, counts: Any, errors: Any, order: int = CUBIC,
          regions: tuple[tuple[float, float], ...] | None = None) -> int:  # fmt: skip
    """The fewest knots that describe these bins.

    The smallest count, from :data:`LEAST` upward, whose fit has a chi-square probability above
    :data:`PROBABILITY` - because no fixed number is right: a dozen evenly spread knots draw a
    smooth background well and a narrow peak badly, and a knot per bin draws anything at all and
    leaves nothing over to judge it by. When no count reaches the threshold the one with the best
    probability is the answer, since a reader asking for the fewest that describe the bins is
    owed the closest there is rather than the fewest there are.
    """
    x = np.asarray(centres, dtype=float).ravel()
    y = np.asarray(counts, dtype=float).ravel()
    sigma = np.asarray(errors, dtype=float).ravel()
    best, chance = LEAST, -1.0
    for count in range(LEAST, len(x) + 1):
        chi2, ndf = _chi2(x, y, sigma, _placed(x, count, regions), order)
        here = prob(chi2, ndf)
        if here > PROBABILITY:
            return count
        best, chance = (count, here) if here > chance else (best, chance)
    return best


def counted(edges: Any, values: Any, span: tuple[float, float],
            regions: tuple[tuple[float, float], ...] | None,
            occupied: tuple[float, float] | None = None) -> int:  # fmt: skip
    """How many bins a spline would be fitted to here: one knot each is as many as there are."""
    return int(counted_bins(edges, values, span, regions, occupied)[2].sum())


def counted_bins(edges: Any, values: Any, span: tuple[float, float],
                 regions: tuple[tuple[float, float], ...] | None,
                 occupied: tuple[float, float] | None = None,
                 ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any],
                            np.ndarray[Any, Any]]:  # fmt: skip
    """The bins the spline is fitted to, with their centres and contents.

    Those holding content, inside the regions or the range: a bin holding nothing is left out for
    the reason ROOT leaves it out of any fit - an empty bin has no error to weigh it by - and a
    spline is fitted to what the picture shows and not to the padding a rounded axis has given it.
    """
    ends = np.asarray(edges, dtype=float)
    centres = (ends[:-1] + ends[1:]) / 2.0
    counts = np.asarray(values, dtype=float)
    kept = _fits.fitted_bins(centres, _fits.fitted_span(span, occupied), regions,
                             occupied) & (counts > 0)  # fmt: skip
    return centres[kept], counts[kept], kept


# -- where the knots stand --------------------------------------------------------------------


def _placed(centres: Any, count: int,
            regions: tuple[tuple[float, float], ...] | None) -> np.ndarray[Any, Any]:  # fmt: skip
    """Where the knots stand: evenly among the bins being fitted, and only inside the regions.

    With no regions the knots are :func:`~xrdroot.spline.knot_positions`' own - as many as asked
    for, spread evenly among the bins, one on a bin at most - which is the spreadsheet's line
    through every point when there are as many knots as bins. With regions the same is done
    *within each region*, the count shared out in proportion to the bins each holds: a knot
    standing in the gap between two side bands would be a knot fitted to no bin at all, and the
    gap is left to the spline's own interpolation, which is exactly what a prediction there is.
    """
    x = np.asarray(centres, dtype=float).ravel()
    if not regions:
        return knot_positions(x, count)
    inside = [(x >= float(one[0])) & (x <= float(one[1])) for one in regions]
    shares = _shared(count, [int(one.sum()) for one in inside])
    return np.concatenate([knot_positions(x[one], many)
                           for one, many in zip(inside, shares, strict=True) if many])  # fmt: skip


def _shared(count: int, sizes: list[int]) -> list[int]:
    """How ``count`` knots are shared among regions holding ``sizes`` bins each.

    Each knot goes to the region furthest below its share of the count, so that the knots are
    spread in proportion to the bins each region holds; no region takes more knots than it has
    bins, since a second knot on one bin would be one knot, and none takes fewer than nought.
    """
    shares = [0] * len(sizes)
    total = sum(sizes)
    for _ in range(int(count) if total else 0):
        room = [at for at, size in enumerate(sizes) if shares[at] < size]
        if not room:
            break
        shares[max(room, key=lambda at: count * sizes[at] / total - shares[at])] += 1
    return shares


# -- the tile's answer ------------------------------------------------------------------------


def attempt(expression: str, edges: Any, values: Any, span: tuple[float, float],
            regions: tuple[tuple[float, float], ...] | None, count: int | None = None,
            order: int = CUBIC, occupied: tuple[float, float] | None = None,
            ) -> _fits.Attempt:  # fmt: skip
    """The spline fitted to bins ``edges`` and ``values``, or the sentence saying why not.

    ``count`` is how many knots to fit with, and ``None`` asks for the fewest that describe the
    bins (:func:`found`): a reader who has not moved the slider gets the count the data asks for,
    and a reader who has moved it gets theirs. A count the bins cannot hold is cut to one knot per
    bin rather than refused, because the bins are what changed and not the reader's choice.
    """
    centres, counts, kept = counted_bins(edges, values, span, regions, occupied)
    bins = len(counts)
    if bins < LEAST:
        return _refused(HOPELESS)
    width = float(np.asarray(edges, dtype=float)[1] - np.asarray(edges, dtype=float)[0])
    knots = _placed(centres, min(max(count or bins, LEAST), bins), regions)
    return _solved(centres, counts, np.sqrt(counts), knots, order,
                   _fits.fitted_span(span, occupied), regions, kept, width)  # fmt: skip


def _refused(reason: str) -> _fits.Attempt:
    """A spline that is not shown, with the one sentence a reader can act on."""
    return _fits.Attempt(name=functions.SPLINE.plain, formula=functions.SPLINE.root, ok=False,
                         reason=reason, spline=True)  # fmt: skip


def _solved(centres: np.ndarray[Any, Any], counts: np.ndarray[Any, Any],
            errors: np.ndarray[Any, Any], knots: np.ndarray[Any, Any], order: int,
            span: tuple[float, float], regions: tuple[tuple[float, float], ...] | None,
            kept: np.ndarray[Any, Any], width: float) -> _fits.Attempt:  # fmt: skip
    """The solve itself: the heights, their covariance, the figures and the curve a tile draws."""
    try:
        fitted = fit_spline(centres, counts, errors, knots, order)
    except (ValueError, TypeError, np.linalg.LinAlgError) as why:
        return _refused(str(why))
    if not np.all(np.isfinite(fitted.heights)):
        return _refused(UNSOLVED)
    curve = SplineCurve(order, knots, fitted.heights)
    return _fits.Attempt(
        name=functions.SPLINE.plain, formula=CLASSES[order], ok=True,
        chi2=float(fitted.chi2), ndf=int(fitted.ndf), prob=prob(fitted.chi2, fitted.ndf),
        parameters=_heights(knots, fitted.heights, fitted.covariance),
        function=curve, curve=_drawn(curve, span, order, regions), fitted=kept,
        covariance=np.asarray(fitted.covariance, dtype=float), spline=True, width=width,
        span=span, gradient=curve.gradient,
    )  # fmt: skip


def _heights(knots: np.ndarray[Any, Any], heights: np.ndarray[Any, Any],
             covariance: np.ndarray[Any, Any]) -> tuple[_fits.Parameter, ...]:  # fmt: skip
    """Each knot as a reader reads it on the card: where it stands, how high, and to what error.

    The name is the knot's own abscissa, because a spline's parameters are not numbered - what a
    reader wants to know is where the curve was free to bend - and the error is the square root of
    the covariance's diagonal, which is the one number the fit puts on that height.
    """
    return tuple(
        _fits.Parameter(f"knot at {one:.6g}", float(height), float(np.sqrt(abs(step))))
        for one, height, step in zip(knots, heights, np.diag(covariance), strict=True)
    )


def _drawn(curve: SplineCurve, span: tuple[float, float], order: int,
           regions: tuple[tuple[float, float], ...] | None) -> Curve:  # fmt: skip
    """The preview a tile is drawn from: the curve, with the knots a face circles on it."""
    made = curve_of(curve, span, CLASSES[order], regions or (), preview=True)
    return replace(made, knots=curve.knots)


# -- what the result card and the statistics box read ------------------------------------------


def boxed(tried: _fits.Attempt) -> tuple[tuple[str, str], ...]:
    """The statistics box's rows for a fitted spline: its figures and how many knots it has.

    The knots' own heights are left out on purpose, because a box meant for three numbers is not
    the place for forty: ``Knots 39`` says how many there are and the card under the tiles lists
    them with their errors.
    """
    figures = {name: value for name, value in tried.summary().items()
               if name in ("chi2", "ndf", "chi2/ndf", "prob")}  # fmt: skip
    count = ("Knots", str(len(tried.parameters)))
    return (*fit_rows(figures), *_through(tried), count)


def _through(tried: _fits.Attempt) -> tuple[tuple[str, str], ...]:
    """The row a spline with a knot per bin carries where the others carry ``chi2/ndf``."""
    return ((THROUGH, ""),) if tried.through else ()


def rows(tried: _fits.Attempt) -> tuple[tuple[str, str], ...]:
    """The result card's rows: the figures, the sentence a spline through every bin carries, and
    one row per knot - where it stands, how high the fit put it, and the error on that height."""
    figures = {name: value for name, value in tried.summary().items()
               if name in ("chi2", "ndf", "chi2/ndf", "prob")}  # fmt: skip
    knots = tuple((one.name, with_error(one.value, one.error)) for one in tried.parameters)
    return (*fit_rows(figures), *_through(tried), *knots)
