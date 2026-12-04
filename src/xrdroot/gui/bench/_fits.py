"""Fitting a function to a histogram's bins the way a newcomer needs it done: seeded from the
data, bounded where a number has a meaning, and refused rather than reported when it cannot be
trusted.

The engine's fit is ROOT's, statement for statement, and that is the problem this module
answers. ROOT's own fit of ``gaus(0)+expo(3)`` - a ``TF1`` handed to ``TH1::Fit``, which is the
only form ROOT 6.40.04 runs a sum in - starts a five-parameter sum from the histogram's
moments and wherever its own first step reaches; on a peak on a falling background it lands on
the background's shoulder, and on an axis the automatic binning has padded past the data it
answers with a mean outside the axis and a yield of minus twelve million. Real ROOT does the
same thing on the same histogram - the measurement is in the notes beside this - so what is
here is not a fault in the engine but the three things a fit needs before it is asked:

* **a seed read from the data.** The background term is fitted alone first, to the outer fifth
  of the bins at each end or to the regions; the peak is then looked for in what stands above
  it, its width taken from where that excess falls to half its height. A seed read from the
  moments describes the background, which is most of the histogram and none of the peak.
* **bounds where a number has a meaning.** A peak's position stays inside the range it is
  fitted in, its width between half a bin and the range, its height at or above nought.
* **a refusal instead of an answer nobody can trust.** A fit that did not settle, that ended on
  a bound, that had no degrees of freedom left, whose width came out at nothing or whose error
  came out wider than the range is ``does not fit`` with one plain reason and no numbers, and
  it is not given to the macro. A number a reader cannot check is worse than no number.

Two more decisions belong here. The bins a fit is made to are the bins **inside the range and
inside the span the entries occupy**: the automatic binning rounds an axis out to round numbers,
so a histogram of a column with a hard edge at 1.0 is booked from 0.0, and the one bin that
straddles that edge holds a handful of entries where the model says thousands. Fitting it is
what gives a mean of 3.4 for a peak at 5.0. And every fit is timed: a fit that takes more than a
quarter of a second of this process's own CPU time is abandoned as ``does not fit``, because a
panel of nine tiles that holds the window for three seconds is the fault it was built to
remove.
"""

from __future__ import annotations

import itertools
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ...function import Function as Shape
from ...function import shapes
from ...graph import Graph
from ...hist import Histogram
from . import functions
from ._format import ENTRIES, fit_rows, row_name
from ._picture import curve_of
from .plotdata import Curve

__all__ = [
    "BUDGET",
    "Attempt",
    "Estimate",
    "Parameter",
    "attempt",
    "estimates",
    "fitted_bins",
    "fitted_span",
    "measured",
    "occupied_span",
    "peak_window",
]

#: How much of this process's CPU time one fit may take: a quarter of a second. The tiles are
#: fitted when the picture is drawn, and a fit that holds the window for longer than this is
#: worth less than the picture it is drawn over.
BUDGET = 0.25

#: The clock the budget is measured with, as a name so that a test can make a fit appear slow
#: without making one. It is the *thread*'s CPU time and not the process's: a fit is made on the
#: thread that asked for it, and a host process that has other threads - a test runner's, a
#: window's - would otherwise charge their work to the fit and abandon a fit that took a
#: fortieth of a second.
CLOCK: Callable[[], float] = time.thread_time

#: A bin holding no content takes no part in a fit, which is ROOT's own rule: an empty bin has
#: no error to weigh it with. A *seed* is different, and the background is seeded from bins
#: holding at least this many entries, because a bin of one says nothing about a shape and a
#: bin of one has an error of one, which would weigh more than a bin of a thousand.
SEED_ENTRIES = 3.0

#: The share of the fit's bins at each end the background is seeded from when nothing is marked:
#: a fifth, far enough from the peak to be the background and near enough to hold entries.
SEED_SHARE = 0.2

#: How many bins a background seed may take from each end at fewest: three, the most parameters
#: any offered background term carries.
SEED_BINS = 3

#: How many bins either side of a bin the excess is averaged over before the peak is looked
#: for: five in all, enough that one bin's own fluctuation cannot carry the average over the
#: background and few enough to leave a peak two bins wide standing.
SMOOTH_HALF = 2

#: How many sigmas half a full width at half maximum is, ``sqrt(2 ln 2)``.
HALF_MAXIMUM = math.sqrt(2.0 * math.log(2.0))

#: How far either side of a clicked peak's centre its window reaches, in full widths at half
#: maximum: the note's 2.6, which leaves room for the tails without reaching the next peak.
WINDOW = 2.6

#: The share of the axis a click may climb, either side of where it landed: a click near the
#: foot of a peak walks up it, and a click on a plain hill climbs to that hill.
REACH = 0.25

#: How near a limit a value has to be to have ended on it: a millionth of the range the
#: parameter was allowed, far tighter than a fit's answer is worth and far looser than the
#: arithmetic's last digits.
ON_A_BOUND = 1e-6

#: How wide a parameter's error may be before the fit is saying nothing: the whole range it was
#: fitted over. An error wider than that is a number the bins do not determine.
ERROR_SHARE = 1.0

#: The error a bin holding no content is given when a fit is *started* from it: the Poisson
#: error of one entry, which is the smallest honest weight, since a zero error is an infinite
#: one.
EMPTY_ERROR = 1.0

# -- why a fit is not shown ----------------------------------------------------------------

#: The reasons a fit is refused, each a short sentence that ends in what to do about it. A
#: reader told "does not fit" and nothing else has been told a machine's answer.
TOO_FEW = "fewer bins than parameters · widen the range or draw more bins"
NO_SETTLE = (
    "the fit did not settle on an answer · mark a region around the peak, or fit the "
    "background alone"
)
ON_A_LIMIT = "a parameter ran to the edge of what it may be · mark a region around the peak"
NO_PEAK = "the peak came out with no height or no width · mark a region around the peak"
NARROW = (
    "the peak is narrower than a bin · draw the expression in more bins, or mark a region "
    "around it"
)
BAD_ERROR = (
    "an error came out wider than the range · these bins do not determine it · narrow the "
    "range"
)
TOO_SLOW = "the fit took longer than a quarter of a second · mark a region around the peak"
NOTHING = "there are no bins to fit in this range · widen it, or draw the expression in more bins"
NO_PEAK_HERE = "no peak stands there · click on the top of a peak, or drag a region round it"


@dataclass(frozen=True)
class Parameter:
    """One fitted number under ROOT's own name for it, with the error the fit put on it."""

    name: str
    value: float
    error: float


@dataclass(frozen=True)
class Attempt:
    """One function tried against a histogram's bins: the answer, or why there is none.

    ``fitted`` marks the bins the fit was made to, which is what says which bin a face draws a
    pull for and which it leaves hollow - between two side bands the pull of a bin measures the
    signal and not the fit.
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
    parameters: tuple[Parameter, ...] = ()
    #: The fitted function itself, sampled for a curve; ``None`` when nothing was fitted.
    function: Any = None
    #: That function as the tile draws it: a preview ``Curve`` over the range it was fitted in,
    #: with those ranges on it so that a reader of two side bands sees the curve dashed across the
    #: gap where it is a prediction. ``None`` when the fit was refused, because a refused fit
    #: shows no numbers and no curve.
    curve: Curve | None = None
    fitted: np.ndarray[Any, Any] | None = None
    #: The covariance of the parameters, which is what a side-band estimate's error is made of.
    covariance: np.ndarray[Any, Any] | None = None
    #: Whether the model is a peak standing on something, and how wide a bin it was fitted on.
    peak: bool = False
    width: float = 1.0
    #: Whether the model is a spline through knots, whose parameters are the heights at those
    #: knots: a spline is the one tile whose numbers are read off a curve rather than off a
    #: formula, and the card that lists them says where each knot stands.
    spline: bool = False
    #: The gradient of the fitted function's integral with respect to its parameters, when it is
    #: known exactly: a spline is linear in its knot heights and so is its integral, so the
    #: side-band estimate's error is that gradient contracted with the covariance rather than a
    #: numeric derivative that would differ from it in the last digits. ``None`` for a formula.
    gradient: Callable[[float, float], np.ndarray[Any, Any]] | None = None
    #: The entries the peak is made of: the area under the peak's own term, in counts.
    entries: float = 0.0
    #: The range the fit was made in, which is what a poor chi-square is a poor chi-square of.
    span: tuple[float, float] = (0.0, 0.0)
    #: Where the minimiser started and the bounds it kept each parameter in, when the fit was
    #: seeded: a fit's answer depends on both, so a replay that let ROOT choose either would
    #: find another minimum and stop being a replay.
    started: tuple[float, ...] | None = None
    bounds: tuple[tuple[float, float] | None, ...] | None = None

    def value(self, name: str) -> float:
        """One parameter by ROOT's name for it, or ``nan`` when the fit has no such name."""
        return next((one.value for one in self.parameters if one.name == name), math.nan)

    def error(self, name: str) -> float:
        """The error on one parameter by name, or ``nan``."""
        return next((one.error for one in self.parameters if one.name == name), math.nan)

    def summary(self) -> dict[str, float]:
        """The fit's answer as named numbers, for a table or a log line.

        Every parameter is here, in ROOT's order and under ROOT's own name for it - a sum is
        numbered p0… because that is what its printout and its macro say - and the figures of
        merit follow, because a reader who is shown a number is entitled to know what the fit
        thought of the bins it came from. A peak adds the entries it is made of, which is the
        number a peak study exists to produce and is the integral of a formula rather than one
        of its parameters, so it is written in the words the note's result card uses for it.
        """
        answer = {one.name: one.value for one in self.parameters}
        answer["chi2"] = self.chi2
        answer["ndf"] = float(self.ndf)
        if self.ndf > 0:
            answer["chi2/ndf"] = self.chi2 / self.ndf
        answer["prob"] = self.prob
        if self.peak:
            answer[ENTRIES] = self.entries
        return answer

    def errors(self) -> dict[str, float]:
        """The error the fit put on each parameter in :meth:`summary`.

        A card that lists a parameter without its error leaves the reader unable to say whether
        two studies agree, so the two dictionaries are keyed alike for every parameter the
        formula has. The peak's area is not one of them - it is the integral of a formula, and
        no fit gives it an error here - so it is simply absent and is written as the count it
        is.
        """
        return {one.name: one.error for one in self.parameters}

    def labels(self) -> dict[str, str]:
        """What the result card calls each parameter, keyed by ROOT's own name for it.

        The word is the shape's own - ``Constant``, ``MPV``, ``Slope``, and ``p0`` for the
        shapes ROOT only ever numbers - because a card that took it from anywhere else could
        list a Breit-Wigner's mass under a name ROOT never uses. The number beside it is the
        slot the parameter keeps in ROOT's numbering of the whole formula, which is what the
        macro and ROOT's own printout say - and that slot is where the term started, not where
        the row stands: ``gaus(0)+pol2(5)`` numbers its parabola ``p5``, ``p6`` and ``p7``
        because ROOT numbers a sum as one formula and a term written at five starts at five. A
        formula the table cannot read term by term - one a reader typed - is absent here, and
        its rows keep whatever names ``TF1`` gave its parameters.
        """
        terms = functions.terms_of(self.formula)
        if terms is None:
            return {}
        summed = len(terms) > 1
        return {root: row_name(own, number, summed)
                for own, root, number in _slotted(terms)}  # fmt: skip

    def rows(self) -> tuple[tuple[str, str], ...]:
        """The fit's answer as the result card and the statistics box both list it.

        One method and not two, because the picture and the card have to say the same word for
        the same number: every parameter with the error the fit put on it, under the shape's own
        name for it and ROOT's number beside that name in a sum, then the figures of merit, then
        the entries a peak is made of.
        """
        return fit_rows(self.summary(), self.errors(), self.labels())

    @property
    def poor(self) -> bool:
        """Whether the fit is a bad description of the bins, at ROOT's own threshold of three."""
        return bool(self.ndf) and self.chi2 / self.ndf > 3.0

    @property
    def through(self) -> bool:
        """Whether the curve passes through every bin it was fitted to, leaving nothing over.

        A spline with a knot per bin is the spreadsheet's line through every point: it has no
        degrees of freedom left, so a chi-square per degree of freedom is not a number there is,
        and the tile and the card say "through the points" where the others say ``chi2/ndf``.
        That is a fact about the knot count and not a refusal - the curve is exactly what it is.
        """
        return bool(self.spline and self.ok and self.ndf == 0)


@dataclass(frozen=True)
class Estimate:
    """What one gap between two regions holds, and what the background fitted to the regions
    says should be there: the side-band estimate a first window had a separate panel for."""

    low: float
    high: float
    observed: int
    background: float
    background_error: float
    signal: float
    signal_error: float


def occupied_span(values: np.ndarray[Any, Any]) -> tuple[float, float] | None:
    """Where the shown entries actually are, or ``None`` for none of them.

    An axis the automatic binning has rounded out is padded past the data at both ends, and the
    bins in that padding hold either nothing at all or a handful of entries that belong to the
    first real bin. A model fitted to them is being asked to describe a span the data cannot
    reach, and the bin that straddles the edge is the one bin that can ruin the whole answer.
    """
    kept = values[np.isfinite(values)]
    if not kept.size:
        return None
    return float(kept.min()), float(kept.max())


def fitted_span(span: tuple[float, float],
                occupied: tuple[float, float] | None) -> tuple[float, float]:  # fmt: skip
    """The range a fit is actually made over: ``span`` narrowed to where the entries are.

    The range is narrowed in one place because two things depend on it being one range. The
    bins a fit is made to are the bins inside it, and the range is what the exported macro
    hands ROOT - and a macro that fitted the padded axis while the viewer had fitted the data
    would replay a different histogram and find a different minimum, which is not a replay.
    """
    if occupied is None or not occupied[0] < occupied[1]:
        return span
    low, high = max(span[0], occupied[0]), min(span[1], occupied[1])
    return (low, high) if low < high else span


def measured(values: np.ndarray[Any, Any], edges: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """How many entries each bin of ``edges`` holds, for a column read as values.

    A gap between two regions is counted from the entries themselves - which are already in
    hand - and never by asking the tree again: a study is a gesture, and a gesture reads what
    it has.
    """
    return np.histogram(values[np.isfinite(values)], bins=edges)[0]


def attempt(
    expression: str,
    edges: np.ndarray[Any, Any],
    values: np.ndarray[Any, Any],
    span: tuple[float, float],
    regions: tuple[tuple[float, float], ...] | None,
    model: str,
    occupied: tuple[float, float] | None = None,
) -> Attempt:
    """``model`` fitted to bins ``edges`` and ``values`` inside ``span``, or inside ``regions``.

    The seed is read from the data, the bounds are set where a number has a meaning, and the
    answer is either the fit or one plain reason there is none: a caller never has to look at a
    number to know whether it may be shown. ``span`` is narrowed to where the entries are before
    anything is done with it, and the answer reports the range it was really made over - which is
    what a macro has to hand ROOT for the replay to be the same fit.
    """
    terms = functions.terms_of(model)
    shape = terms[0][0] if terms is not None and terms[0][0].kind == "peak" else None
    edges = np.asarray(edges, dtype=float)
    centres = (edges[:-1] + edges[1:]) / 2
    span = fitted_span(span, occupied)
    counts = np.asarray(values, dtype=float)
    width = float(edges[1] - edges[0]) if len(edges) > 1 else 1.0
    usable = fitted_bins(centres, span, regions, occupied) & (counts > 0)
    doubt = _hopeless(model, span, usable)
    if doubt:
        return _refused(model, shape, doubt)
    inside = fitted_bins(centres, span, regions, occupied)
    seeds, limits = _started(shape, terms, centres, counts, usable, inside, span, width, regions)
    about = terms[1][0].root if terms is not None and len(terms) > 1 else ""
    found = _fitted(expression, edges, counts, model, shape, span, usable, seeds, limits,
                    width, about)  # fmt: skip
    return _previewed(found, regions)


def _hopeless(model: str, span: tuple[float, float], usable: np.ndarray[Any, Any]) -> str:
    """Why these bins cannot carry ``model``, or nothing at all when they can.

    Three questions, in the order a reader would ask them: is there a bin in the range at all,
    does the engine know the model, and has the fit more parameters than it has bins to
    determine them with. Each answer is the sentence the tile shows.
    """
    if not usable.any():
        return NOTHING
    enough = _counted(model, span)
    if isinstance(enough, str):
        return enough
    return TOO_FEW if int(usable.sum()) <= enough else ""


def _previewed(attempted: Attempt, regions: tuple[tuple[float, float], ...] | None) -> Attempt:
    """The fit with the curve a tile draws over it, and nothing at all when it was refused.

    The curve is a preview because nothing has been kept: a tile is a function being tried. It is
    sampled over the range the fit was made in and carries that range, so that a face draws it
    dashed across the gaps between two side bands - where it is the background they predict.
    """
    if not attempted.ok or attempted.function is None:
        return attempted
    return replace(attempted, curve=curve_of(
        attempted.function, attempted.span, attempted.name, regions or (), preview=True))


def _counted(model: str, span: tuple[float, float]) -> int | str:
    """How many parameters a formula takes, or the sentence the engine refused it with."""
    try:
        return Shape(model, model, range=span).npar
    except (ValueError, TypeError) as why:
        return str(why)


def fitted_bins(
    centres: np.ndarray[Any, Any],
    span: tuple[float, float],
    regions: tuple[tuple[float, float], ...] | None,
    occupied: tuple[float, float] | None,
) -> np.ndarray[Any, Any]:
    """Which bins take part: those inside the range or the regions, and inside the data.

    Both ends are narrowed to where the entries are, which is what stops a padded axis from
    entering the fit: a bin outside the data's own span holds at most the edge of the first
    real bin's entries, and a model asked to describe it has to bend to do so.
    """
    low, high = span
    if occupied is not None and occupied[0] < occupied[1]:
        low, high = fitted_span(span, occupied)
    if regions is None:
        return np.asarray((centres >= low) & (centres < high))
    found = np.zeros(centres.shape, dtype=bool)
    for one in regions:
        found |= (centres >= max(one[0], low)) & (centres < min(one[1], high))
    return found


def _refused(model: str, shape: functions.Function | None, reason: str) -> Attempt:
    """A fit that is not shown, with the one plain reason a reader can act on."""
    return Attempt(name=_plain(model, shape), formula=model, ok=False, reason=reason)


def _plain(model: str, shape: functions.Function | None) -> str:
    """The plain name of a formula: the peak's own for a peak on a background, else the table's.

    A tile called "Gaussian + exponential" would be a different tile for every background a peak
    may stand on; the name a reader is shown is the peak's, and what it stands on is the menu
    beside it.
    """
    if shape is not None:
        return shape.plain
    terms = functions.terms_of(model)
    return terms[0][0].plain if terms else model


def _fitted(
    expression: str,
    edges: np.ndarray[Any, Any],
    counts: np.ndarray[Any, Any],
    model: str,
    shape: functions.Function | None,
    span: tuple[float, float],
    usable: np.ndarray[Any, Any],
    seeds: tuple[float, ...] | None,
    limits: Sequence[tuple[float, float] | None] | None,
    width: float,
    background: str,
) -> Attempt:
    """The fit itself, timed, and the checks that decide whether its answer may be shown.

    The bins outside what is fitted are set to nothing, which is how ROOT's own fit is told to
    leave a bin out - an empty bin takes no part - and is therefore exactly what the exported
    macro's rejecting function says. The range is the one :func:`fitted_span` names, so that the
    histogram the macro draws and the histogram fitted here hold the same bins.
    """
    masked = Histogram.new(f"{expression}_fit", edges, np.where(usable, counts, 0.0))
    option = "Q B" if seeds is not None else "Q"
    started = CLOCK()
    try:
        found = masked.fit(model, option, span, parameters=seeds, limits=limits)
    except (ValueError, TypeError) as why:
        return _refused(model, shape, str(why))
    if CLOCK() - started > BUDGET:
        return _refused(model, shape, TOO_SLOW)
    return _judged(model, shape, found, span, usable, limits, width, background, seeds)


def _judged(
    model: str,
    shape: functions.Function | None,
    found: Any,
    span: tuple[float, float],
    usable: np.ndarray[Any, Any],
    limits: Sequence[tuple[float, float] | None] | None,
    width: float,
    background: str,
    seeds: tuple[float, ...] | None,
) -> Attempt:
    """What the fit found, or the reason it may not be shown.

    The checks are in the order a reader would ask them: did it settle, is it a peak at all, is
    any of it pinned against a bound, and is each number's error smaller than the span it is a
    number about.
    """
    reason = _doubted(shape, found, span, limits)
    if reason:
        return _refused(model, shape, reason)
    attempt = Attempt(
        name=_plain(model, shape), formula=model, ok=True,
        chi2=float(found.chi2), ndf=int(found.ndf), prob=float(found.prob),
        parameters=_named(found, model), function=found.function, fitted=usable,
        covariance=np.asarray(found.covariance, dtype=float),
        peak=shape is not None, width=width, span=span, started=seeds,
        bounds=None if limits is None else tuple(limits),
    )  # fmt: skip
    attempt = replace(attempt, entries=_entries(attempt, background, span, width))
    return attempt


def _entries(attempted: Attempt, background: str, span: tuple[float, float],
             width: float) -> float:  # fmt: skip
    """The entries a fitted peak is made of: the area under its own term, in counts.

    The whole fitted curve's integral less the background term's, which is the peak's own area
    whether it is a Gaussian, a Landau, a Crystal Ball or a Breit-Wigner - each of which has a
    different relation between its height and its area - and whether the fit was made over one
    range or over several. A function fitted to bin contents is calibrated in counts per bin,
    ROOT's own convention, so one bin's width turns the area back into counts.
    """
    if not attempted.peak or attempted.function is None or width <= 0:
        return 0.0
    whole = float(attempted.function.integral(*span))
    return (whole - _background_area(attempted, background, span)) / width


def _background_area(attempted: Attempt, background: str, span: tuple[float, float]) -> float:
    """The background term's own integral over the range, at the parameters the fit found."""
    if not background:
        return 0.0
    behind = Shape(background, background, range=span)
    values = [one.value for one in attempted.parameters[3:]]
    behind.set_parameters(*values[: behind.npar])
    return float(behind.integral(*span))


def _slotted(terms: tuple[tuple[functions.Function, int], ...]) -> tuple[tuple[str, str, int], ...]:
    """Every parameter a formula's terms use: its shape's own name for it, ROOT's name for it
    in this formula, and the slot in ROOT's numbering it keeps.

    A term's parameters are named by the shape and placed by the offset it was written with,
    and neither comes from the row the number is printed in: ``gaus(0)+expo(3)`` gives the
    peak ``Constant``, ``Mean`` and ``Sigma`` in p0 to p2 and the exponential its own
    ``Constant`` and ``Slope`` in p3 and p4, while ``gaus(0)+pol2(5)`` reaches p5, p6 and p7
    and leaves p3 and p4 empty, because ROOT numbers a sum as one formula and a term written
    at five starts at five. The engine's table is where those names live - ``Constant``,
    ``MPV``, ``Slope``, and ``p0`` for the shapes ROOT only ever numbers - and expanding a
    shape is how it is read, so no second table of them is written here. A formula that is one
    shape alone keeps ROOT's words for its parameters, ``Constant`` and not ``p0``, because
    that is what ROOT's printout of it says.
    """
    alone = len(terms) == 1 and terms[0][1] == 0
    return tuple(
        (own, own if alone else f"p{at + index}", at + index)
        for shape, at in terms
        for index, own in enumerate(shapes.expand(shape.root).names)
    )


def _named(found: Any, model: str) -> tuple[Parameter, ...]:
    """The fitted numbers under ROOT's own names, which is what a sum's brackets quote.

    The names are the explorer's table's wherever the formula is made of the table's own
    shapes, because the table is where ROOT's names are written down and a card that took
    them from anywhere else could list a Breit-Wigner's mass under a name ROOT never uses.
    A formula a reader typed is not in the table at all, and its names are the engine's.

    Each number comes from the slot its term reached and not from the front of the engine's
    array: a sum with a hole in its numbering - ``gaus(0)+pol2(5)`` leaves p3 and p4 empty -
    holds slots no term touches, and the fit can say nothing about them. Taking the first n of
    them instead would print an empty slot's value beside the name of a real coefficient.
    """
    terms = functions.terms_of(model)
    slots = () if terms is None else _slotted(terms)
    if not slots:
        return tuple(
            Parameter(str(name), float(value), float(error))
            for name, value, error in zip(found.parameter_names, found.parameters,
                                          found.errors, strict=False)
        )
    return tuple(Parameter(root, float(found.parameters[at]), float(found.errors[at]))
                 for _, root, at in slots if at < len(found.parameters))  # fmt: skip


def _doubted(shape: functions.Function | None, found: Any, span: tuple[float, float],
             limits: Sequence[tuple[float, float] | None] | None) -> str:  # fmt: skip
    """Why the fit found nothing that may be shown, or nothing at all when it may be."""
    # Status 1 is Minuit2's "covariance made positive definite": a minimum found and
    # believed - valid - with an error matrix it had to repair, which ROOT shows with
    # its errors rather than refusing. What did not settle is status 2, Hesse failed,
    # or 3, the distance kept, or 4, the call limit reached.
    if not found.valid or int(found.status) not in (0, 1):
        return NO_SETTLE
    return _pinned(shape, found, span, limits) or _spread(shape, found, span)


def _measured(shape: functions.Function | None, errors: Sequence[float]) -> Sequence[float]:
    """The errors that are a length, and can therefore be compared with the range.

    A peak's position and width are in the units the axis is in and its height is in counts per
    bin: an error of forty counts is a fit that knows its peak, and an error of forty units of x
    is a fit that does not. Only the two that are lengths are held against the range, because a
    count compared with a length is not a comparison at all.
    """
    return errors[1:3] if shape is not None and shape.kind == "peak" else ()


def _spread(shape: functions.Function | None, found: Any, span: tuple[float, float]) -> str:
    """Whether any number's error is not a number, or is wider than the range it is about."""
    errors = [float(one) for one in found.errors]
    if any(not math.isfinite(one) for one in errors):
        return BAD_ERROR
    room = ERROR_SHARE * (span[1] - span[0])
    return BAD_ERROR if any(abs(one) > room for one in _measured(shape, errors)) else ""


def _pinned(shape: functions.Function | None, found: Any, span: tuple[float, float],
            limits: Sequence[tuple[float, float] | None] | None) -> str:  # fmt: skip
    """Why a peak's own numbers may not be shown, and whether any number is stuck on a bound.

    A peak is checked before the bounds are: a width that came out at nothing, or a height that
    did, is told in its own words rather than in the words of a parameter being limited, because
    "mark a region around the peak" is the same advice for a better reason. A width that ended
    on the lower bound is a peak narrower than the binning can resolve, which has advice of its
    own.
    """
    values = [float(one) for one in found.parameters]
    if shape is not None and shape.kind == "peak":
        doubt = _peak_doubt(values, _narrowest(limits))
        if doubt:
            return doubt
    return _bound_doubt(values, span, limits, 2 if shape is not None else None)


def _peak_doubt(values: Sequence[float], narrowest: float) -> str:
    """Whether a peak came out with nothing to show: no height, no width, or a width below a bin."""
    if not (values[0] > 0 and values[2] > 0):
        return NO_PEAK
    return NARROW if abs(values[2]) < narrowest else ""


def _bound_doubt(values: Sequence[float], span: tuple[float, float],
                 limits: Sequence[tuple[float, float] | None] | None,
                 width_at: int | None) -> str:  # fmt: skip
    """Whether any number ended on a limit, a width on its own limit being a peak too narrow."""
    for at, value in enumerate(values):
        low, high = _edge(limits, at)
        if _stuck(value, span, low, high):
            return NARROW if at == width_at else ON_A_LIMIT
    return ""


def _edge(limits: Sequence[tuple[float, float] | None] | None,
          at: int) -> tuple[float | None, float | None]:  # fmt: skip
    """The bounds one parameter was given, or two nothings when it was given none."""
    pair = limits[at] if limits is not None and at < len(limits) else None
    return (None, None) if pair is None else (pair[0], pair[1])


def _narrowest(limits: Sequence[tuple[float, float] | None] | None) -> float:
    """The narrowest width the fit was allowed, which is half a bin."""
    low, _ = _edge(limits, 2)
    return 0.0 if low is None else float(low)


def _stuck(value: float, span: tuple[float, float], low: float | None,
           high: float | None) -> bool:  # fmt: skip
    """Whether ``value`` sits on one of its limits, within a millionth of the fitted span."""
    slack = ON_A_BOUND * (span[1] - span[0])
    return bool(low is not None and abs(value - low) <= slack) or bool(
        high is not None and abs(value - high) <= slack
    )


# -- where the fit starts ------------------------------------------------------------------


def _started(
    shape: functions.Function | None,
    terms: tuple[tuple[functions.Function, int], ...] | None,
    centres: np.ndarray[Any, Any],
    counts: np.ndarray[Any, Any],
    usable: np.ndarray[Any, Any],
    inside: np.ndarray[Any, Any],
    span: tuple[float, float],
    width: float,
    regions: tuple[tuple[float, float], ...] | None,
) -> tuple[tuple[float, ...] | None, list[tuple[float, float] | None] | None]:
    """The numbers to start from and the bounds to keep them in.

    A smooth function, and any formula the table does not hold, is left to ROOT's own
    initialisation and bounded by nothing: a line and a polynomial are linear in their
    parameters and ROOT solves them exactly, and a formula a reader typed is theirs to know.
    A peak is seeded, because a fit of five parameters that starts from the moments finds the
    background's shoulder and not the peak that is on it.
    """
    if shape is None:
        return None, None
    about = terms[1][0] if terms is not None and len(terms) > 1 else None
    background = _background_fit(
        about, centres, counts, usable if regions is not None else _outer(usable)
    )
    peak = _peak_seed(centres, _above(counts, background, centres), inside, span, width)
    if background is not None and regions is None:
        peak, background = _again(
            about, centres, counts, usable, inside, span, width, peak, background
        )
    behind = [] if background is None else [float(one) for one in background.parameters]
    seeds = [*peak, *shape.beyond(), *behind]
    limits: list[tuple[float, float] | None] = [
        (0.0, 10.0 * float(counts[usable].max())),
        (min(span), max(span)),
        (width / 2, span[1] - span[0]),
        *([None] * (len(seeds) - 3)),
    ]
    return tuple(seeds), limits


def _again(
    about: functions.Function | None,
    centres: np.ndarray[Any, Any],
    counts: np.ndarray[Any, Any],
    usable: np.ndarray[Any, Any],
    inside: np.ndarray[Any, Any],
    span: tuple[float, float],
    width: float,
    first: tuple[float, float, float],
    whole: Any,
) -> tuple[tuple[float, float, float], Any]:
    """The peak's start read a second time, against a background fitted where the peak is not.

    The first background seed is fitted to the outer fifth at each end, and a peak is not always
    in the middle of its range: a range that begins just above the data begins close to the
    peak, and a background fitted there carries the peak's own shape into the seed and leaves
    the largest excess somewhere else entirely. ``treeview``'s own seeding learned this first
    and says so in the same words. Once a peak has been guessed at, the background is therefore
    fitted again to the bins its three sigma do not reach, and the guess is read off that.

    Those bins are made of the background and next to nothing else, which is what makes the
    second seed the one worth starting from; a range whose bins all lie within three sigma of
    the peak has none of them, and the first answer stands.
    """
    tail = usable & (np.abs(centres - first[1]) >= 3 * first[2]) & (counts >= SEED_ENTRIES)
    better = _background_fit(about, centres, counts, tail)
    if better is None:
        return first, whole
    return _peak_seed(centres, _above(counts, better, centres), inside, span, width), better


def _above(counts: np.ndarray[Any, Any], background: Any,
           centres: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:  # fmt: skip
    """What stands above the background, which is where a peak is looked for.

    A bin the background over-predicts has nothing standing above it and is nothing: a term
    fitted to the ends of a range can dive below nought between them, and on an exponential
    background a line does exactly that. Left unclipped, that dive is the largest "excess" in
    the histogram and the peak is seeded at the far end of the axis, which is the failure this
    module exists to remove.
    """
    if background is None:
        return np.asarray(counts, dtype=float)
    return np.maximum(np.asarray(counts, dtype=float) - background(centres), 0.0)


def _background_fit(
    about: functions.Function | None,
    centres: np.ndarray[Any, Any],
    counts: np.ndarray[Any, Any],
    chosen: np.ndarray[Any, Any],
) -> Any:
    """The background term fitted alone to the bins ``chosen``, for a start and nothing else.

    The bins holding fewer than :data:`SEED_ENTRIES` entries are left out first, because their
    unit errors would outweigh a bin of a thousand, and ``chosen`` itself is the last resort
    for a set too narrow to thin out. ``None`` when the model has no second term, or when there
    are too few bins left to fit one.
    """
    if about is None:
        return None
    solid = chosen & (counts >= SEED_ENTRIES)
    for wanted in (solid, chosen):
        if int(wanted.sum()) >= max(SEED_BINS, about.npar + 1):
            return _seed_curve(about, centres, counts, wanted)
    return None


def _outer(usable: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """The outer fifth of the bins being fitted, at each end, at fewest three at each end."""
    seen = np.flatnonzero(usable)
    share = max(round(SEED_SHARE * len(seen)), SEED_BINS)
    chosen = np.zeros(usable.shape, dtype=bool)
    chosen[seen[:share]] = True
    chosen[seen[-share:]] = True
    return chosen


def _seed_curve(about: functions.Function, centres: np.ndarray[Any, Any],
                counts: np.ndarray[Any, Any], chosen: np.ndarray[Any, Any]) -> Any:  # fmt: skip
    """One background term fitted to the bins ``chosen`` picks out, quietly, for a start only."""
    errors = np.sqrt(np.where(counts[chosen] > 0, counts[chosen], EMPTY_ERROR))
    graph = Graph.new("background", centres[chosen], counts[chosen], yerr=errors)
    return graph.fit(about.root, "Q").function


def _peak_seed(
    centres: np.ndarray[Any, Any],
    excess: np.ndarray[Any, Any],
    inside: np.ndarray[Any, Any],
    span: tuple[float, float],
    width: float,
) -> tuple[float, float, float]:
    """The peak's start: the tallest point of what stands above the background, and the width
    at which that excess falls to half its height.

    The excess is averaged over a short window first, so that one bin's fluctuation cannot win
    the search; the crossing is read off the excess itself, because averaging a peak two bins
    wide over five bins reports a width twice what it is. A range whose excess never falls to
    half is a range holding nothing but a plateau, and a tenth of the range is then the width to
    start from - a seed is only a seed, and the fit refuses a range it cannot answer in.
    """
    heights = np.where(inside, _smoothed(excess), -np.inf)
    at = int(np.argmax(heights))
    half = float(heights[at]) / 2
    left = _crossing(centres[: at + 1][::-1], excess[: at + 1][::-1], half)
    right = _crossing(centres[at:], excess[at:], half)
    height = max(float(excess[at]), float(heights[at]), EMPTY_ERROR)
    if left is None or right is None or right <= left:
        return height, float(centres[at]), max(width / 2, (span[1] - span[0]) / 10)
    return height, float(centres[at]), max((right - left) / 2 / HALF_MAXIMUM, width / 2)

def _smoothed(excess: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """The excess averaged over :data:`SMOOTH_HALF` bins either side, cut short at the ends."""
    return np.array([
        excess[max(at - SMOOTH_HALF, 0): at + SMOOTH_HALF + 1].mean()
        for at in range(len(excess))
    ])


def _crossing(centres: np.ndarray[Any, Any], values: np.ndarray[Any, Any],
              half: float) -> float | None:  # fmt: skip
    """Where the values first fall to ``half``, walking outwards from the first of them.

    The two bins the crossing lies between are interpolated linearly, which is finer than the
    bin width and enough of a start for a fit.
    """
    for at in range(len(values) - 1):
        here, there = float(values[at]), float(values[at + 1])
        if here >= half > there:
            share = (here - half) / (here - there)
            return float(centres[at] + share * (centres[at + 1] - centres[at]))
    return None


# -- the clicked peak ----------------------------------------------------------------------


def peak_window(centres: np.ndarray[Any, Any], counts: np.ndarray[Any, Any],
                x: float) -> tuple[float, float]:  # fmt: skip
    """The window a clicked peak is fitted in: its full width at half maximum, 2.6 either side.

    The peak is the one the click is on or near, found by climbing: from the bin nearest the
    click, step to whichever neighbour is taller, and stop when neither is. That reads the top
    of the peak the reader pointed at rather than the tallest bin of the axis, which is what
    makes the window a window round *that* peak. A column with nothing like a peak there is
    refused in a sentence rather than given a window that would fit the noise.
    """
    at = int(np.argmin(np.abs(centres - float(x))))
    reach = max(int(REACH * len(centres)), 1)
    found = _climbed(counts, at, reach)
    if found is None:
        raise ValueError(NO_PEAK_HERE)
    low, high, top = found
    foot = min(float(counts[low]), float(counts[high]))
    half = foot + (float(counts[top]) - foot) / 2
    left = _crossing(centres[: top + 1][::-1], counts[: top + 1][::-1], half)
    right = _crossing(centres[top:], counts[top:], half)
    if left is None or right is None or right <= left:
        raise ValueError(NO_PEAK_HERE)
    centre, span = float(centres[top]), WINDOW * (right - left)
    return centre - span, centre + span


def _tallest(values: np.ndarray[Any, Any]) -> int:
    """Where the largest of ``values`` is, as a whole number: ``numpy.argmax`` in a list's terms."""
    return int(np.asarray(values).argmax())


def _climbed(counts: np.ndarray[Any, Any], at: int, reach: int) -> tuple[int, int, int] | None:
    """Where the peak under a click is: the two feet of its climb and its top, or ``None``.

    The top is reached by climbing - from the bin nearest the click, step to whichever neighbour
    is taller, and stop when neither is - which reads the peak the reader pointed at rather than
    the tallest bin of the axis. The feet are then found by walking out from the top until the
    content stops falling, because a click exactly on the top cannot climb at all and its feet
    would otherwise be itself.

    A top that stands no higher above its own feet than the square root of what is in it is not
    a peak: that is one bin's fluctuation, or a plateau, and a window drawn round it would be a
    window fitted to nothing. ``None`` says so, and the caller refuses in a sentence.
    """
    top = _summit(counts, at, reach)
    if counts[top] <= 0:
        return None
    low, high = _foot(counts, top, -1, reach), _foot(counts, top, 1, reach)
    rise = float(counts[top]) - max(float(counts[low]), float(counts[high]))
    return None if rise <= math.sqrt(float(counts[top])) else (low, high, top)


def _summit(counts: np.ndarray[Any, Any], at: int, reach: int) -> int:
    """The tallest bin a climb from ``at`` reaches, one step and ``reach`` bins at most."""
    top = at
    for _ in range(reach):
        taller = top + (1 if _higher(counts, top + 1, top - 1) else -1)
        if not 0 <= taller < len(counts) or counts[taller] <= counts[top]:
            break
        top = taller
    return top


def _higher(counts: np.ndarray[Any, Any], right: int, left: int) -> bool:
    """Whether the bin to the right is the taller of the two, past the axis's end being nothing."""
    here = counts[right] if 0 <= right < len(counts) else -np.inf
    there = counts[left] if 0 <= left < len(counts) else -np.inf
    return bool(here >= there)


def _foot(counts: np.ndarray[Any, Any], top: int, step: int, reach: int) -> int:
    """The lowest bin between a peak's top and ``reach`` bins away, one bin at a time."""
    at = top
    for _ in range(reach):
        ahead = at + step
        if not 0 <= ahead < len(counts) or counts[ahead] > counts[at]:
            break
        at = ahead
    return at


def _beside(counts: np.ndarray[Any, Any], low: int, high: int, at: int,
            reach: int) -> tuple[float, float]:  # fmt: skip
    """What is either side of a climb, and ``-inf`` where the climb may not reach."""
    left = counts[low - 1] if low > 0 and at - low < reach else -np.inf
    right = counts[high + 1] if high < len(counts) - 1 and high - at < reach else -np.inf
    return float(left), float(right)


# -- the side-band estimate -----------------------------------------------------------------


def estimates(attempted: Attempt, regions: tuple[tuple[float, float], ...],
              observed: Callable[[float, float], int], width: float) -> tuple[Estimate, ...]:
    """What each gap between two regions holds, and what the fitted background says is there.

    The background's error is propagated from the fit's own covariance: the integral over a gap
    is a function of the parameters, and its gradient times the covariance is the variance. The
    signal's error is that and the observed count's Poisson error added in quadrature, because
    the two are independent and what a reader is shown is their difference.
    """
    if not attempted.ok or attempted.function is None or width <= 0:
        return ()
    found = []
    for one, two in itertools.pairwise(regions):
        if one[1] >= two[0]:
            continue
        low, high = float(one[1]), float(two[0])
        wanted = _integral(attempted, low, high) / width
        error = _integral_error(attempted, low, high) / width
        seen = int(observed(low, high))
        found.append(Estimate(low, high, seen, wanted, error, seen - wanted,
                              math.sqrt(error * error + max(seen, 0))))
    return tuple(found)


def _integral(attempted: Attempt, low: float, high: float) -> float:
    """The fitted function's integral over a gap, in counts per bin of the fitted histogram."""
    return float(attempted.function.integral(low, high))


def _integral_error(attempted: Attempt, low: float, high: float) -> float:
    """The error on that integral, from the fit's covariance.

    The integral is differentiated numerically, one parameter at a time, about the answer the
    fit found: four or five evaluations of a closed form, which is cheaper and steadier than
    writing out the analytic derivative of every shape the table holds. A model that knows its
    own gradient exactly - a spline is linear in its knot heights - hands it over instead, so
    that the number is exact rather than the last digits of a difference.
    """
    covariance = attempted.covariance
    if covariance is None or not len(attempted.parameters):
        return 0.0
    if attempted.gradient is not None:
        exact = np.asarray(attempted.gradient(low, high), dtype=float)
        return float(np.sqrt(max(float(exact @ covariance @ exact), 0.0)))
    values = np.array([one.value for one in attempted.parameters], dtype=float)
    gradient = np.array([
        _slope(attempted.function, values, at, low, high) for at in range(len(values))
    ])
    return float(np.sqrt(max(float(gradient @ covariance @ gradient), 0.0)))


def _slope(function: Any, values: np.ndarray[Any, Any], at: int, low: float,
           high: float) -> float:  # fmt: skip
    """How the gap's integral moves when one parameter moves, and the parameter put back."""
    step = max(abs(values[at]), 1.0) * 1e-6
    about = values.copy()
    about[at] = values[at] + step
    above = _with(function, about, low, high)
    about[at] = values[at] - step
    below = _with(function, about, low, high)
    return float((above - below) / (2 * step))


def _with(function: Any, values: np.ndarray[Any, Any], low: float, high: float) -> float:
    """The integral with the function's parameters moved, and put back afterwards."""
    original = np.array(function.parameters, dtype=float)
    function.parameters = values
    try:
        return float(function.integral(low, high))
    finally:
        function.parameters = original
