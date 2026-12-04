"""``TTreeViewer``: the spreadsheet over a tree, the way Excel is over a csv file.

Opening a csv in a text editor shows its bytes; opening it in a spreadsheet shows its
*data* — a grid to scroll, a chart a gesture away, a filter typed rather than coded.
This module is that for a ``TTree``: the columns with their types and shapes, a page of
rows over a window, one live cut that reaches the page and the plots together, and plots
that are ``TTree::Draw``'s own bookings.

The viewer owns no reading, cutting or drawing. A page is :meth:`xrdroot.tree.TTree.arrays`
over a window, a plot is :func:`xrdroot.treedraw.draw`, a cut is the expression string
both of them already take — so what a user finds in the viewer survives into the analysis
unchanged: the cut typed at the grid is the first line of the real code.

The viewer is also where a selection is *found*: cuts are kept by name and switched on and
off while watching what they do, peaks and side bands are read on what they leave, and each
study records itself as a step in :attr:`TTreeViewer.session`. The steps are plain data, so
a session is saved as JSON, reopened, and replayed as a ROOT macro by
:func:`xrdroot.viewmacro.write_macro` — see
``docs/architecture/the-tree-viewer-is-the-analysis-workbench.md``.
"""

from __future__ import annotations

import math
import os
import pathlib
import re
from collections.abc import Callable
from typing import Any, NamedTuple

import numpy as np

from .cutflow import Cascade
from .errors import UnsupportedFeatureError
from .file import open_root
from .graph import Graph
from .hist import Histogram
from .merging import copy as copy_tree
from .scan import scan
from .treedraw import DrawnHistogram, draw
from .viewmacro import write_macro
from .viewsession import (
    NamedCut,
    PeakStep,
    PlotStep,
    Region,
    SaveStep,
    Session,
    SidebandStep,
    SubtractStep,
    join,
    local_file,
    refuse_to_write_over,
)

__all__ = ["Column", "Comparison", "PeakFit", "Sideband", "Subtracted", "TTreeViewer"]

#: How many bins a study books when it is given a range or a count but not both: ROOT's own
#: default for one axis of a draw, ``gEnv``'s ``Hist.Binning.1D.x``.
DEFAULT_BINS = 100

#: The parameters a one-dimensional Gaussian is written with, in order. A fit carrying
#: exactly these is the family whose answers have names of their own - mean and sigma -
#: rather than numbers that mean nothing to a reader of the study.
PEAK_NAMES = ("Constant", "Mean", "Sigma")

#: The numbered spelling of a Gaussian on a background whose own terms start at parameter 3:
#: ``gaus(0)+expo(3)`` is a peak plus a background of five parameters. Only that spelling is
#: a peak and a background at all - ROOT's unnumbered ``gaus+expo`` gives its two terms the
#: same p0..p2, so it is three parameters and no second shape - which is why the page offers
#: the numbered one and this module seeds it.
ON_A_BACKGROUND = re.compile(r"^gaus\(0\)\+([a-z][a-z0-9]*)\(3\)$")

#: The Gaussian's own parameters in the numbered spelling: its height, mean and sigma.
GAUSSIAN_TERM = ("p0", "p1", "p2")

#: How many sigmas half a full width at half maximum is, ``sqrt(2 ln 2)``: a peak's visible
#: half-maximum width is 1.1774 of its sigma, whatever its height.
HALF_MAXIMUM = math.sqrt(2.0 * math.log(2.0))

#: How many bins of the fit range must lie outside the peak before the background can be
#: seeded from them: three, the most parameters any offered background term carries.
SEED_BINS = 3

#: How many bins either side of a bin the excess is averaged over before the peak is looked
#: for: five bins in all, wide enough that one bin's own fluctuation cannot carry the average
#: over the background, narrow enough to leave a peak a couple of bins wide standing.
SMOOTH_HALF = 2

#: The error a bin holding no content is fitted with: the Poisson error of one entry, which is
#: the smallest honest weight, since a zero error is an infinite one.
EMPTY_ERROR = 1.0


class Column(NamedTuple):
    """One column of the tree, as the viewer lists it.

    ``type`` is the Python typename the branch declares; ``jagged`` says the column
    holds a variable-length array per entry; ``group`` is the split object the column
    belongs to, or ``None`` for a plain column.
    """

    name: str
    type: str
    jagged: bool
    group: str | None


class Binning(NamedTuple):
    """How a histogram was binned, as a step records it: read back from the axis.

    A draw that was given no binning chooses its own, so the binning a study stands for
    is what the axis says, never what the call asked for.
    """

    bins: int
    low: float
    high: float

    @property
    def width(self) -> float:
        """One bin's width, which turns a bin's background count into a density."""
        return (self.high - self.low) / self.bins


class Comparison(NamedTuple):
    """Before and after one cut: the two distributions on one binning, and the distance
    between them - the largest gap between their normalised cumulative contents, so the
    column that moved most can be found without plotting them all."""

    before: DrawnHistogram
    after: DrawnHistogram
    distance: float


class Subtracted(NamedTuple):
    """A side-band subtraction: the target in the signal window, the target in the side
    bands, the scale that puts them on one footing, and what is left of the first when
    the second is taken off it."""

    signal_region: Histogram
    sideband_region: Histogram
    scale: float
    histogram: Histogram


class PeakFit(NamedTuple):
    """A peak fit of one gesture: the histogram, its fit result, and the fitted curve
    attached to the histogram — so drawing the histogram draws the fit with it."""

    histogram: DrawnHistogram
    result: Any
    function: Any

    @property
    def parameters(self) -> Any:
        """The fitted parameters, as the fit result holds them."""
        return self.result.parameters

    def summary(self) -> dict[str, float]:
        """The fit's answer as named numbers, for a table or a log line.

        A Gaussian is the case worth naming: ``Constant`` is counts per bin at the peak,
        which no reader wants, while ``mean``, ``sigma`` and the peak's ``yield`` are the
        three numbers a peak study exists to produce. A numbered Gaussian-on-a-background
        sum answers with the same three, read off its own first term, and its background's
        parameters beside them by name. Any other model has no such reading, so its own
        parameters come back by name. ``chi2``, ``ndf`` and their ratio come with either.
        """
        names = tuple(str(one) for one in self.result.parameter_names)
        values = [float(one) for one in self.parameters]
        answer = self._named(names, values)
        answer["chi2"] = float(self.result.chi2)
        answer["ndf"] = float(self.result.ndf)
        if answer["ndf"] > 0:
            answer["chi2/ndf"] = answer["chi2"] / answer["ndf"]
        return answer

    def _named(self, names: tuple[str, ...], values: list[float]) -> dict[str, float]:
        """The parameters under the names a reader of the study would use for them."""
        if names == PEAK_NAMES:
            return {"mean": values[1], "sigma": values[2], "yield": self._yield()}
        on_a_background = _on_a_background("" if self.function is None else self.function.name)
        if on_a_background is None:
            return dict(zip(names, values, strict=False))
        found = {"mean": values[1], "sigma": values[2], "yield": self._term_yield()}
        found.update(
            (name, value)
            for name, value in zip(names, values, strict=False)
            if name not in GAUSSIAN_TERM
        )
        return found

    def _term_yield(self) -> float:
        """The Gaussian term's own area, in entries: ``p0 * |p2| * sqrt(2 pi)`` over the width
        of a bin, since a function fitted to binned content is calibrated in bin counts.

        The term's parameters rather than the whole curve's integral, because a background's
        integral over an open axis does not exist and the peak's does: this is the number of
        entries the peak is made of, which is what the study is for.
        """
        height, _, sigma = (float(one) for one in self.parameters[:3])
        return height * abs(sigma) * math.sqrt(2.0 * math.pi) / _binning(self.histogram).width

    def _yield(self) -> float:
        """The peak's own total: the area under the fitted curve, in entries.

        A function fitted to binned content is calibrated in bin counts — ROOT's own
        convention, and what makes a ``gaus``'s ``Constant`` the height of the peak in
        its bin — so the area under it is counts per unit of x, and one bin's width turns
        it back into counts. Taken over the whole axis rather than the histogram's because
        the constant means different things in the two spellings of one Gaussian, and the
        area does not: ``gausn`` divides it into the parameter, ``gaus`` leaves it out.
        """
        area = float(self.function.integral(float("-inf"), float("inf")))
        return area / _binning(self.histogram).width


class Sideband(NamedTuple):
    """A side-band study in one gesture: the full distribution, the background fitted
    outside the window, and the signal read off the window — what was observed, what the
    background says should be there, and what is left.

    ``sides`` is the fit's graph, one point per side bin with the fitted curve
    attached, so drawing it draws the background over the sidebands; the window's
    own bins are not points in it, and so never entered the fit."""

    histogram: Histogram
    sides: Any
    background_fit: Any
    observed: float
    expected: float

    @property
    def signal(self) -> float:
        """The extracted signal: what the window holds above the background."""
        return self.observed - self.expected


class _Fitted(NamedTuple):
    """A background fitted to the side bins, and everything read off it: both studies
    that subtract a background need the same numbers, so they are worked out once."""

    histogram: Histogram
    sides: Any
    fit: Any
    observed: float
    window: Region
    regions: tuple[Region, ...]
    binning: Binning

    @property
    def function(self) -> Any:
        """The fitted curve, which the fit attaches to the graph it was made on."""
        return self.sides.functions[-1]

    @property
    def inside(self) -> float:
        """What the background says lies in the window, in counts."""
        return float(self.function.integral(*self.window))

    @property
    def outside(self) -> float:
        """What it says lies in the side bands: the scale's denominator."""
        return float(sum(self.function.integral(*one) for one in self.regions))

    @property
    def expected(self) -> float:
        """The window's background per bin, which is the count spread over its width."""
        return self.inside / self.binning.width


def _engine(source: Any) -> Any:
    """The tree itself, whether handed a pyroot one (its engine under ``_xrd``) or an engine one."""
    held = getattr(source, "_xrd", source)
    if not hasattr(held, "arrays"):
        raise UnsupportedFeatureError(
            f"a TTreeViewer shows a tree's columns, and a {type(source).__name__} has none; "
            "open a file and pass f['tree'], or the tree itself"
        )
    return held


def _where(tree: Any) -> tuple[str, str]:
    """The file a tree was read from and the tree's own name.

    A tree built in memory names no file, and an empty string says so: a session that
    claims a path it cannot be reopened from would fail later and elsewhere.
    """
    source = getattr(tree, "_source", None)
    return str(getattr(source, "name", "") or ""), str(getattr(tree, "name", "") or "")


def _edges(window: Any) -> Region:
    """The two ends of a region, low first: a pair, or the two numbers a cut string compares to."""
    if isinstance(window, tuple | list):
        if len(window) != 2:
            raise UnsupportedFeatureError(
                f"a window is two numbers, a pair or a cut string, and {window!r} "
                "does not name two of them"
            )
        return min(float(window[0]), float(window[1])), max(float(window[0]), float(window[1]))
    numbers = [float(one) for one in re.findall(r"[-+]?[0-9]*\.?[0-9]+", str(window))]
    if len(numbers) != 2:
        raise UnsupportedFeatureError(
            f"a window is two numbers, a pair or a cut string, and {window!r} "
            "does not name two of them"
        )
    return min(numbers), max(numbers)


def _bands(sidebands: Any) -> tuple[Region, ...] | None:
    """Side bands as a step keeps them: ``None`` for everything outside the window, or
    each band's two ends."""
    return None if sidebands is None else tuple(_edges(one) for one in sidebands)


def _asked(bins: Any, low: Any, high: Any) -> Any:
    """What ``bins=`` to hand a draw: nothing when no binning was asked for, the count
    alone over the range the draw finds, or the count over the ends given."""
    if low is None and high is None:
        return bins if bins is None or isinstance(bins, tuple) else int(bins)
    if low is None or high is None:
        raise UnsupportedFeatureError(
            "a binning is a count of bins, the low end and the high end, and only one end "
            "is here; give both ends, or neither and let the range come from the data"
        )
    count = DEFAULT_BINS if bins is None else int(bins)
    return (count, min(float(low), float(high)), max(float(low), float(high)))


def _span(span: Any, low: Any, high: Any) -> tuple[Any, Any]:
    """The ends of a distribution, from ``span`` or from ``low`` and ``high`` — one thing
    spelled two ways, because the study that had one gesture already said ``span``."""
    if span is None:
        return low, high
    if low is not None or high is not None:
        raise UnsupportedFeatureError(
            "the range of a study is given twice, once as span and once as low and high; "
            "give it one way"
        )
    return _edges(span)


def _target_binning(asked: Any, values: np.ndarray) -> Any:
    """The binning both of a subtraction's target histograms share: the ends asked for,
    or the span of the values the selection leaves.

    One binning for both, because the subtraction is only a subtraction if it takes the
    side bands' counts off the window's bin by bin.
    """
    if isinstance(asked, tuple):
        return asked
    count = DEFAULT_BINS if asked is None else int(asked)
    return (count, float(values.min()), float(values.max()))


def _within(text: str, regions: tuple[Region, ...]) -> str:
    """The cut that keeps ``text`` in any of the regions, as ROOT spells a half-open range."""
    return " || ".join(
        f"(({text}) >= {float(low)!r} && ({text}) < {float(high)!r})" for low, high in regions
    )


def _side_regions(window: Region, sidebands: Any, span: Region) -> tuple[Region, ...]:
    """The regions the background is fitted to: the side bands named, or everything in the
    span outside the window, which is what a study that names none means."""
    named = _bands(sidebands)
    if named is not None:
        return named
    return tuple(one for one in ((span[0], window[0]), (window[1], span[1])) if one[0] < one[1])


def _in_regions(centres: np.ndarray, regions: tuple[Region, ...]) -> np.ndarray:
    """Which of the bin centres any of the regions holds — the bins the fit is made of."""
    inside = np.zeros(centres.shape, dtype=bool)
    for low, high in regions:
        inside |= (centres >= low) & (centres < high)
    return inside


def _binning(histogram: Any) -> Binning:
    """The binning a draw booked, read back from the histogram's own axis."""
    axis = histogram.axes[0]
    return Binning(int(axis.nbins), float(axis.low), float(axis.high))


def _on_a_background(model: Any) -> str | None:
    """The background term's name when ``model`` is a numbered Gaussian on a background -
    ``"expo"`` for ``"gaus(0)+expo(3)"`` - and ``None`` for every other model.

    The model is whitespace-stripped first, so ``"gaus(0) + expo(3)"`` typed with spaces
    around the plus is the same model. Only this spelling can be seeded: the Gaussian owns
    p0..p2 and the background's parameters follow from p3, so one seed per term is
    unambiguous.
    """
    found = ON_A_BACKGROUND.match("".join(str(model).split()))
    return found.group(1) if found else None


def _centres_and_values(histogram: Any) -> tuple[np.ndarray, np.ndarray]:
    """The histogram as the pair of arrays a seed is read off: bin centres and contents."""
    edges = np.asarray(histogram.edges(), dtype=float)
    return (edges[:-1] + edges[1:]) / 2, np.asarray(histogram.values(), dtype=float)


def _crossing(centres: np.ndarray, values: np.ndarray, half: float) -> float | None:
    """Where the content first falls to ``half``, walking outwards from the first bin: the
    two bins the crossing lies between are interpolated linearly, which is finer than the
    bin width and enough of a start for a fit.

    A bin holding exactly half is the crossing itself, and the pair after it interpolates to
    that bin's centre. ``None`` when the content never falls that low, which is a range that
    holds nothing but the peak itself.
    """
    for at in range(len(values) - 1):
        here, there = float(values[at]), float(values[at + 1])
        if here >= half > there:
            share = (here - half) / (here - there)
            return float(centres[at] + share * (centres[at + 1] - centres[at]))
    return None


class _Background(NamedTuple):
    """The background term fitted alone to some of a histogram's bins: the parameters it
    settled on and the curve they describe, which is what says how much of a bin's content
    the background accounts for and so what is left of it for the peak."""

    parameters: tuple[float, ...]
    curve: Any


def _poisson(values: np.ndarray) -> np.ndarray:
    """The error bars a bin's content is fitted with: the root of the count.

    A bin holding nothing is given one rather than nought, because a zero error is an
    infinite weight: the fit would be told to reproduce that bin exactly, while an empty bin
    holds no information to weigh anything with. One is the Poisson error of a single entry,
    so it is the smallest honest stand-in for a count that is not there.
    """
    return np.sqrt(np.where(values > 0, values, EMPTY_ERROR))


def _smoothed(excess: np.ndarray) -> np.ndarray:
    """The excess averaged over a short window centred on each bin, the window cut short at
    the range's own ends.

    A peak is several bins wide and a background is not, so an average over the window still
    stands well above the background where the peak is, while one bin that fluctuated
    upwards is divided by the window it shares with its neighbours - which is what stops a
    single bin's noise from winning the search. The window stops at the range's ends rather
    than reaching past them, since bins outside the range are not the fit's to use.
    """
    return np.array([
        excess[max(at - SMOOTH_HALF, 0):at + SMOOTH_HALF + 1].mean()
        for at in range(len(excess))
    ])


def _background_seed(centres: np.ndarray, values: np.ndarray, chosen: np.ndarray,
                     background: str) -> _Background | None:
    """The background term fitted alone to the bins ``chosen`` marks out of the range.

    Renumbered from zero, ``expo(3)`` is fitted here as ``expo``, because those bins are made
    of the background and nothing else and a term on its own numbers its parameters from
    p0. Quiet, because a seed is a step in the viewer's own working and not an answer the
    reader asked to see printed. ``None`` when the bins are too few to fit the term at all,
    which leaves the whole model to the engine's own initialisation.
    """
    if int(chosen.sum()) < SEED_BINS:
        return None
    fitted = Graph.new("background", centres[chosen], values[chosen],
                       yerr=_poisson(values[chosen]))
    result = fitted.fit(background, "Q")
    return _Background(tuple(float(one) for one in result.parameters), fitted.functions[-1])


def _peak_seed(histogram: Any, span: Region,
               background: _Background | None = None) -> tuple[float, float, float]:
    """The Gaussian's start, read off the histogram inside the fit range: the highest bin's
    content and centre, and the width at half that content - the peak a reader can see - or,
    when a background has been fitted, the highest point of what is left of the content once
    that background is taken off it.

    Subtracting the background first is what finds a modest peak on a falling one: an
    exponential is highest at the range's own left edge, so a bare search for the highest bin
    finds the background there and puts the Gaussian on it, and from that start the sum
    diverges. The excess is smoothed over a window first, so that one bin's fluctuation
    cannot win the search either.

    Bins outside the range take no part at all, so a range holding no bin centre falls back
    to the first bin rather than failing: the seed is only a start, and the fit that follows
    refuses an empty range in its own sentence. A tenth of the range is the width when the
    content never halves inside it, which is the order of any peak a range that narrow could
    hold.
    """
    centres, values = _centres_and_values(histogram)
    inside = _in_regions(centres, (span,))
    if not inside.any():
        return float(values[0]) or 1.0, float(centres[0]), (span[1] - span[0]) / 10
    centres, values = centres[inside], values[inside]
    excess = values if background is None else values - background.curve(centres)
    heights = excess if background is None else _smoothed(excess)
    peak = int(np.argmax(heights))
    # An empty bin has no height to start from and a negative excess is no height at all;
    # one is ROOT's own start for a ``gaus``.
    height = max(float(excess[peak]), float(heights[peak]), EMPTY_ERROR)
    half = float(heights[peak]) / 2
    left = _crossing(centres[: peak + 1][::-1], heights[: peak + 1][::-1], half)
    right = _crossing(centres[peak:], heights[peak:], half)
    if left is None or right is None:
        return height, float(centres[peak]), (span[1] - span[0]) / 10
    return height, float(centres[peak]), (right - left) / 2 / HALF_MAXIMUM


def _tail_seed(histogram: Any, background: str, span: Region, mean: float, sigma: float,
               whole: _Background) -> _Background:
    """The background's start: the background term alone, fitted to the bins of the range
    that the peak's own three sigma do not reach.

    Those bins are made of the background and next to nothing else, so a fit to them is not
    pulled towards the peak - which is why the seed is read a second time, now that the peak
    has been found. A range whose bins all lie within three sigma of the peak holds none of
    them, and then the fit over the whole range, ``whole``, stands: it is the worse estimate
    of the background and still a better start than the engine's own initialisation.
    """
    centres, values = _centres_and_values(histogram)
    outside = _in_regions(centres, (span,)) & (np.abs(centres - mean) >= 3 * sigma)
    tail = _background_seed(centres, values, outside, background)
    return whole if tail is None else tail


def _seeded(histogram: Any, model: str, span: Region) -> tuple[float, ...] | None:
    """The starting values a numbered Gaussian-on-a-background fit is given, or ``None``
    when the model is not that shape or the histogram cannot seed it.

    Such a sum has five or six parameters and more than one minimum, and Minuit started
    from the engine's flat default settles into whichever one its first step reaches: a
    start read off the histogram is what makes the fit find the peak that is there instead
    of the background's own shoulder. The background is fitted first, to every bin of the
    range, so that the peak is looked for in what is left of the content rather than in the
    content; then it is read once more off the bins the peak does not reach; and only then
    is the sum started, with the Gaussian's three numbers and the background's behind them.
    """
    background = _on_a_background(model)
    if background is None:
        return None
    centres, values = _centres_and_values(histogram)
    whole = _background_seed(centres, values, _in_regions(centres, (span,)), background)
    if whole is None:
        return None
    height, mean, sigma = _peak_seed(histogram, span, whole)
    tail = _tail_seed(histogram, background, span, mean, sigma, whole)
    return (height, mean, sigma, *tail.parameters)


def _kolmogorov(before: Histogram, after: Histogram) -> float:
    """The distance between two distributions on one binning: the largest gap between
    their normalised cumulative contents, an empty distribution being no distance away.

    This is the binned Kolmogorov distance, and it is what says which column a cut
    sculpted: it is zero for a column the cut did not touch, whatever the counts are.
    """
    left = np.cumsum(np.asarray(before.values(), dtype=np.float64))
    right = np.cumsum(np.asarray(after.values(), dtype=np.float64))
    if left[-1] <= 0 or right[-1] <= 0:
        return 0.0
    return float(np.max(np.abs(left / left[-1] - right / right[-1])))


def _single(column: Column) -> bool:
    """Whether a column is one number per entry, which a histogram can be made of."""
    return not column.jagged and column.type.startswith(("float", "int", "uint", "bool"))


def _names(columns: Any) -> tuple[str, ...] | None:
    """A list of column names as a step keeps it: ``None`` for every branch, or one
    ``"a:b"`` string split as ROOT spells it."""
    if columns is None:
        return None
    if isinstance(columns, str):
        return tuple(columns.split(":"))
    return tuple(str(one) for one in columns)


def _owner(name: str, groups: list[str]) -> str | None:
    """The split object a column belongs to, by its prefix: ``muons.pt`` belongs to ``muons``."""
    for group in groups:
        if name.startswith(group + "."):
            return group
    return None


def _staged(destination: Any, write: Callable[[str], Any]) -> None:
    """Run ``write`` on a temporary name beside ``destination``, then move it into place.

    A ROOT file is written as its entries go and its header last, so a copy that stops half
    way leaves something that is not a file at all. Writing to a name beside the destination
    and renaming only once the write has finished means the destination is either the whole
    pass or exactly what was there before it - never a truncated file - and a write that fails
    or is cancelled takes its temporary name with it, so nothing is left beside it either.

    The temporary name is a hidden one in the same directory rather than a directory of its
    own, because ``rename`` is only atomic within one file system and one directory is the
    one place that is certain. It is hidden, and it carries a random tail, so that a name the
    reader might have chosen never appears beside it and two writes at once never collide.
    ``label`` is the name the file calls itself inside, which is the destination's own: a pass
    that said it was ``.pass.root.4f2a..`` would be a file whose name is its staging name.

    None of that can be done for a file on another host: there is no directory here to write
    beside, and no rename from here. That is refused in a sentence, because a pass spelled
    into a relative directory called ``root:`` is a worse answer than none.
    """
    here = local_file(destination)
    if here is None:
        raise UnsupportedFeatureError(
            f"the pass cannot be written to {destination!s}, which is a file on another host: "
            "a pass is written to a name beside its destination and moved into place when the "
            "write has finished, and there is no name beside a file on another host to write "
            "from here; save the pass to a local file, and copy it with rootcp"
        )
    temporary = here.with_name(f".{here.name}.{os.urandom(6).hex()}")
    try:
        write(str(temporary))
        os.replace(temporary, here)
    finally:
        temporary.unlink(missing_ok=True)


class TTreeViewer:
    """The spreadsheet over ``source``: browse it, page it, plot it, cut it — with no code.

    >>> viewer = TTreeViewer(f["events"])              # doctest: +SKIP
    >>> viewer.columns()                               # names, types, shapes
    >>> viewer[1000:1050]                              # one page of rows
    >>> viewer.plot("mu_pt")                           # a histogram, one gesture
    >>> viewer.cut = "nmuon >= 2"                      # the page and the plot both answer

    ``cut`` is the selection every gesture answers to, and it is the grammar
    ``TTree::Draw`` and ``RDataFrame::Filter`` already read, so nothing learned at the
    grid is lost when the question becomes an analysis. It is built of the cuts kept by
    name — :meth:`add_cut`, :meth:`enable`, :meth:`remove`, :meth:`move` — and the scratch
    being tried, joined by :func:`xrdroot.viewsession.join`. Assigning ``cut`` sets the
    scratch, which is the one-cut usage this class grew from and still supports.
    """

    classname = "TTreeViewer"

    def __init__(self, source: Any) -> None:
        self.tree = _engine(source)
        #: The cuts kept, in the order kept: ``viewsession.NamedCut`` each, and the very
        #: list the session holds, so what is kept is what a session replays.
        self._cuts: list[NamedCut] = []
        #: The expression being tried, not yet kept — the cut box's own text.
        self.scratch = ""
        #: The polygons a reader has marked on two axes, by the name each cut writes for one:
        #: ``cutg1`` stands for the ``TCutG`` it is, so a selection naming it is read by the same
        #: crossing count ROOT reads a graphical cut with. Empty until one is marked.
        self.polygons: dict[str, str] = {}
        file, tree = _where(self.tree)
        #: What this session did: the source, the cut list above, and one step per result.
        self.session = Session(file=file, tree=tree, cuts=self._cuts)

    #: The other files the window has open beside this view's own source. The workbench
    #: replaces it, never adds to it, before every write it starts - so a save cannot land on
    #: a file another tab of the window is reading, which is this view's own case one file
    #: along. A viewer used on its own has no others and needs none.
    also_open: tuple[str, ...] = ()

    def _opened(self) -> list[str]:
        """Every file this view must not write over: the tree's source, and the window's rest."""
        return ([self.session.file] if self.session.file else []) + list(self.also_open)

    def _refusing(self, path: Any, what: str) -> None:
        """Refuse ``what`` written to ``path`` when ``path`` is a file this view is reading."""
        refuse_to_write_over(path, self._opened(), what)

    # -- the schema: what the tree holds ---------------------------------------------

    @property
    def entries(self) -> int:
        """How many entries the tree holds, which is the grid's full height."""
        return int(self.tree.num_entries)

    def columns(self) -> list[Column]:
        """Every column this reader can decode, with its type, its shape and its split object."""
        types = self.tree.typenames()
        groups = self.tree.groups()
        return [
            Column(name, types.get(name, "?"), bool(self.tree.branches[name].is_jagged),
                   _owner(name, groups))
            for name in self.tree.readable()
        ]

    def unreadable(self) -> dict[str, str]:
        """The columns this reader cannot decode, each with its reason — never quietly missing."""
        return dict(getattr(self.tree, "unreadable", {}))

    def __repr__(self) -> str:
        rows = [f"{column.name:<24} {column.type:<12}{'variable' if column.jagged else ''}".rstrip()
                for column in self.columns()]
        head = f"<TTreeViewer: {self.entries} entries, {len(rows)} columns"
        head += f", cut {self.cut!r}>" if self.cut else ">"
        return "\n".join([head, *rows])

    # -- the grid: pages of rows over a window ----------------------------------------

    def page(self, start: int = 0, stop: int | None = None, columns: Any = None) -> dict[str, Any]:
        """Rows ``[start, stop)`` of the visible columns, as a dict of arrays, the cut applied.

        ``columns`` is a list of names, or one ``"a:b"`` string as ROOT spells it; with
        none, every column this reader can decode. With a cut live, the page holds the
        entries in the window that pass it — the grid and the plots cannot disagree.
        """
        if isinstance(columns, str):
            columns = columns.split(":")
        begin = max(int(start), 0)
        end = self.entries if stop is None else min(int(stop), self.entries)
        #: The names this picture's polygons are written by, and only when there are any: a
        #: viewer that has none must not hand an empty mapping on, because the tree under it may
        #: be one that supplies its own - a ``TTreeViewer`` over a ROOT session's ``TCutG``s.
        aliases = {"aliases": self.polygons} if self.polygons else {}
        return dict(self.tree.arrays(columns, begin, end, cut=self.cut or None, **aliases))

    def rows_at(self, numbers: Any, columns: Any = None) -> dict[str, Any]:
        """The rows of the entries ``numbers`` names, one value per entry per column.

        This is the page a table shows when the entries it wants are not a stretch of the tree
        but the ones a selection keeps: the numbers are entry numbers, and only the baskets
        holding them are read — a page of fifty rows out of ten million costs fifty rows, not
        ten million. The live cut is not applied again, because the caller's numbers already
        are the entries it keeps.
        """
        if isinstance(columns, str):
            columns = columns.split(":")
        chosen = self.columns() if columns is None else list(columns)
        return dict(
            self.tree.arrays([one.name if isinstance(one, Column) else str(one) for one in chosen],
                             entries=numbers, aliases=self.polygons or None))  # fmt: skip

    def passing_at(self, numbers: Any, columns: Any = None,
                   cut: str | None = None) -> dict[str, Any]:  # fmt: skip
        """The rows of the entries ``numbers`` names, under a selection of their own.

        A page under a cut over a collection shows the elements that cut keeps of the entries it
        keeps, which are not all of those entries' rows: :meth:`rows_at` is a read with no
        selection at all, and this is the same read with the live one applied to the entries a
        walk of that selection has already found. Only the baskets holding those entries are
        read, so a page of fifty rows out of ten million costs fifty rows whichever kind of
        selection is live.
        """
        if isinstance(columns, str):
            columns = columns.split(":")
        chosen = self.columns() if columns is None else list(columns)
        return dict(
            self.tree.arrays([one.name if isinstance(one, Column) else str(one) for one in chosen],
                             entries=numbers, cut=cut or None,
                             aliases=self.polygons or None))  # fmt: skip

    def chunk(self, expressions: Any, start: int = 0, stop: int | None = None) -> dict[str, Any]:
        """The entries ``[start, stop)`` of some expressions, with no cut: one chunk of a read.

        An expression is anything :meth:`values` takes — a branch name or a ``TTree::Draw``
        expression over several — and the answer is what the tree holds for those entries and
        nothing more, so that a picture can be painted from the first chunk of a long read and
        refined as the next arrives.
        """
        names = [str(one) for one in expressions]
        held = self.tree.arrays(names, max(int(start), 0), stop, aliases=self.polygons or None)
        return {name: held[name] for name in names}

    def __getitem__(self, what: Any) -> Any:
        """One page of rows, Excel-style: ``viewer[10:20]`` is twenty rows, ``viewer[5]`` one."""
        if isinstance(what, slice):
            return self.page(what.start or 0, what.stop)
        row = self.page(int(what), int(what) + 1)
        return {name: value[0] for name, value in row.items()}

    def __len__(self) -> int:
        """The tree's entries — the grid's full height, whatever the cut leaves."""
        return self.entries

    def text(self, columns: Any = "*", first: int = 0, entries: int | None = None) -> str:
        """The page as ``TTree::Scan`` prints it, the cut applied.

        The batch tool and the viewer agree because there is one table: this is
        :func:`xrdroot.scan` over the same window and the same live cut.
        """
        return scan(self.tree, str(columns), self.cut, first_entry=int(first), entries=entries)

    # -- the cuts: an ordered list that is switched on and off --------------------------

    @property
    def cut(self) -> str:
        """The selection everything answers to: the cuts switched on, then the scratch."""
        return join([one.expression for one in self._cuts if one.enabled] + [self.scratch])

    @cut.setter
    def cut(self, expression: str) -> None:
        self.scratch = str(expression)

    @property
    def cuts(self) -> list[NamedCut]:
        """The cuts kept, in the order kept, each with whether it is switched on."""
        return self._cuts

    @cuts.setter
    def cuts(self, cuts: list[NamedCut]) -> None:
        self._cuts = cuts
        self.session.cuts = cuts

    @property
    def named_cuts(self) -> dict[str, str]:
        """The cuts switched on, by name: what the selection is made of, and read-only —
        the list itself is changed through :meth:`add_cut`, :meth:`enable` and friends."""
        return {one.name: one.expression for one in self._cuts if one.enabled}

    def _kept(self, name: str) -> int:
        """Where the cut called ``name`` is in the list, or a refusal naming what is there."""
        for at, one in enumerate(self._cuts):
            if one.name == name:
                return at
        kept = ", ".join(repr(one.name) for one in self._cuts)
        raise UnsupportedFeatureError(
            f"no cut called {name!r} is kept; the cuts kept are "
            f"{kept or 'none yet, which add_cut(name, expression) fixes'}"
        )

    def add_cut(self, name: str, expression: str | None = None) -> TTreeViewer:
        """Keep a cut by name — the text in the cut box when no ``expression`` is given.

        Adding a name already kept replaces that cut where it stands, so re-typing a cut
        does not move it down the flow; either way the scratch is cleared, because what
        was being tried has been kept.
        """
        found = NamedCut(str(name), str(self.scratch if expression is None else expression))
        at = next((one for one, held in enumerate(self._cuts) if held.name == found.name), None)
        if at is None:
            self._cuts.append(found)
        else:
            self._cuts[at] = found
        self.scratch = ""
        return self

    def enable(self, name: str, on: bool = True) -> TTreeViewer:
        """Switch a kept cut on (the default) or off, keeping its place in the list."""
        self._cuts[self._kept(name)].enabled = bool(on)
        return self

    def remove(self, name: str) -> TTreeViewer:
        """Drop a kept cut from the list."""
        self._cuts.pop(self._kept(name))
        return self

    def move(self, name: str, index: int) -> TTreeViewer:
        """Put a kept cut at ``index`` of the list, which is the order the flow reads in."""
        self._cuts.insert(int(index), self._cuts.pop(self._kept(name)))
        return self

    def cascade(self) -> Cascade:
        """The flow of the cuts switched on, in the order they were kept: how many entries
        each leaves, cumulatively — the visualization of a set of cuts, and the record whose
        ``export_c`` writes the ROOT script that re-applies them."""
        kept = [(one.name, one.expression) for one in self._cuts if one.enabled]
        if not kept:
            raise UnsupportedFeatureError(
                "the cut cascade shows the cuts kept by name and switched on, and there are "
                "none; add them with add_cut(name, expression) and ask again"
            )
        first = self.columns()[0].name
        survivors, cumulative = [], ""
        for _, expression in kept:
            cumulative = join([cumulative, expression])
            survivors.append(int(self.plot(first, cumulative, record=False).selected))
        return Cascade(kept, survivors, self.entries)

    # -- the plots and the studies -----------------------------------------------------

    def _selection(self, cut: str | None = None) -> str:
        """The selection a gesture answers to: the live one unless another is given."""
        return self.cut if cut is None else str(cut)

    def _draw(self, expression: str, selection: str, option: str = "",
              bins: Any = None, low: Any = None, high: Any = None) -> Any:
        """One draw at the engine's own verb, the binning spelled out when it is given."""
        return draw(self.tree, str(expression), str(selection), str(option),
                    bins=_asked(bins, low, high), aliases=self.polygons or None)  # fmt: skip

    def _values(self, expression: str, selection: str) -> np.ndarray:
        """One column's values under a selection, as the studies read them."""
        held = self.tree.arrays([str(expression)], 0, None, cut=selection or None,
                                aliases=self.polygons or None)  # fmt: skip
        return np.asarray(held[str(expression)], dtype=float)

    def plot(self, expression: str, cut: str | None = None, option: str = "",
             bins: Any = None, low: Any = None, high: Any = None,
             record: bool = True, chart: str = "") -> Any:
        """``expression`` drawn as ``TTree::Draw`` books it: a histogram of one column, a
        scatter of ``"y:x"``, a profile of ``"y:x"`` with PROF — the viewer's one gesture,
        on the cut that is live unless another is given.

        ``bins``, ``low`` and ``high`` say how to bin it, and the binning the axis ends up
        with is what the session records — a draw that was told nothing chooses its own.
        ``chart`` is ROOT's draw option when the window is drawing in a named chart rather
        than the engine's own default: it is recorded on the step, never handed to the
        engine, whose own option string is a different language.
        """
        selection = self._selection(cut)
        made = self._draw(expression, selection, option, bins, low, high)
        if record:
            self._record_plot(str(expression), selection, made, str(chart))
        return made

    def values(self, expressions: Any, cut: str | None = None,
               entries: int | None = None) -> dict[str, Any]:
        """The entries a selection keeps, one array per expression: what a scatter, a profile
        and a statistics box are made of rather than of binned contents.

        The expressions are ``TTree::Draw`` expressions and not only branch names, and a
        ``cut`` of ``""`` reads the whole tree — which is where a picture's axes are ranged
        from, so that a cut moves the data inside the frame instead of the frame itself.
        """
        names = [str(one) for one in expressions]
        held = self.tree.arrays(names, 0, entries, cut=self._selection(cut) or None,
                                aliases=self.polygons or None)  # fmt: skip
        return {name: held[name] for name in names}

    def note_plot(self, expression: str, selection: str, made: Any, chart: str = "") -> None:
        """Record a picture the caller drew itself as the step a macro replays, when it is one.

        The workbench draws a picture from the values it has kept rather than through
        :meth:`plot`, and what a step records is the picture - its expression, its selection and
        the binning the axis ended up with - so the same bookkeeping follows a draw from either
        side of it.
        """
        self._record_plot(str(expression), str(selection), made, str(chart))

    def _record_plot(self, expression: str, selection: str, made: Any, chart: str = "") -> None:
        """A drawn histogram as the step a macro replays. A step keeps one axis's binning,
        so a scatter — which has none — is a look rather than a result and stays out of the
        session; a two-dimensional draw is kept when a chart names how it was drawn, because
        then the picture itself is what the reader chose and wants back."""
        axes = len(getattr(made, "axes", ()))
        if axes == 0 or (axes > 1 and not chart):
            return
        booked = _binning(made)
        self.session.steps.append(
            PlotStep(expression=expression, cut=selection, bins=booked.bins,
                     low=booked.low, high=booked.high, chart=chart)
        )

    def n_minus_one(self, name: str, expression: str, bins: Any = None, low: Any = None,
                    high: Any = None, record: bool = True) -> Any:
        """``expression`` drawn with every switched-on cut *but* ``name``: the plot that
        says where that cut belongs, because it shows what the cut is doing to the shape.

        The scratch applies, as it does to every selection the viewer draws while it is
        live; leaving out the named cut is the whole question being asked.
        """
        self._kept(name)
        others = [one.expression for one in self._cuts if one.enabled and one.name != str(name)]
        selection = join([*others, self.scratch])
        made = self._draw(expression, selection, bins=bins, low=low, high=high)
        if record:
            self._record_plot(str(expression), selection, made)
        return made

    def fit(self, expression: str, model: str = "gaus", cut: str | None = None,
            option: str = "L R", fit_range: Any = None, bins: Any = None, low: Any = None,
            high: Any = None, initial: Any = None, record: bool = True) -> PeakFit:
        """A peak fit of one gesture: ``expression`` histogrammed under the live cut and
        fitted by ``model``, the curve attached so drawing shows both — the exploring
        half of a peak study, on the histogram the viewer booked.

        ``fit_range`` is where the fit looks, or the histogram's own axis when it is not
        given — what ROOT's fit with no range means. The axis is handed over explicitly
        because ROOT's ``R`` option otherwise reads the range off the model, and a model
        another fit has met already carries that one's range.

        ``initial`` is where the minimiser starts. Left out, a numbered
        Gaussian-on-a-background sum — ``gaus(0)+expo(3)`` and its like — is seeded from
        the histogram, because a fit of that many parameters has several minima and the
        engine's flat default is not always the one holding the peak; a plain ``gaus``,
        ``crystalball`` or ``landau`` keeps the engine's own initialisation, which is
        ROOT's. Values handed in are used exactly as given.
        """
        selection = self._selection(cut)
        histogram = self._draw(expression, selection, "", bins, low, high)
        booked = _binning(histogram)
        span = (booked.low, booked.high) if fit_range is None else _edges(fit_range)
        seeds = initial if initial is not None else _seeded(histogram, str(model), span)
        # Fixed here, once: a caller may hand in any run of numbers a fit takes, and the step
        # has to record exactly the numbers the fit was given.
        seeds = None if seeds is None else tuple(float(one) for one in seeds)
        result = histogram.fit(str(model), str(option), span, parameters=seeds)
        made = PeakFit(histogram, result, histogram.functions[-1])
        if record:
            self._record_peak(str(expression), selection, str(model), str(option), fit_range,
                              histogram, result, seeds)
        return made

    def _record_peak(self, expression: str, selection: str, model: str, option: str,
                     fit_range: Any, histogram: Any, result: Any, initial: Any = None) -> None:
        """A peak fit as the step a macro replays: the binning it was made on, the model
        and option it was made with, where it started, and what the viewer found beside
        them."""
        booked = _binning(histogram)
        self.session.steps.append(
            PeakStep(
                expression=expression, cut=selection, bins=booked.bins, low=booked.low,
                high=booked.high, model=model, option=option,
                fit_range=None if fit_range is None else _edges(fit_range),
                parameters=tuple(float(one) for one in result.parameters),
                errors=tuple(float(one) for one in result.errors),
                chi2=float(result.chi2), ndf=int(result.ndf), initial=initial,
            )
        )

    def _background(self, expression: str, window: Any, sidebands: Any, model: str,
                    selection: str, bins: Any, low: Any, high: Any) -> _Fitted:
        """``expression`` histogrammed under the selection, and ``model`` fitted to the
        side bins of that histogram — the background both studies subtract.

        The fit sees a graph of the side bins and no others: the window's bins are not
        points in it, so what the window holds can tell the background nothing. A function
        fitted to binned content is calibrated in bin counts, ROOT's own convention, so
        the width comes back out before the window's share is read off it.
        """
        histogram = self._draw(expression, selection, "", bins, low, high)
        booked = _binning(histogram)
        ends = _edges(window)
        regions = _side_regions(ends, sidebands, (booked.low, booked.high))
        edges = np.asarray(histogram.edges())
        centres = (edges[:-1] + edges[1:]) / 2
        counts = np.asarray(histogram.values())
        in_side = _in_regions(centres, regions)
        if not in_side.any():
            raise UnsupportedFeatureError(
                f"no bin of {expression} lies in the side bands, so there is nothing to fit "
                f"{model!r} to as a background; widen the side bands or narrow the window"
            )
        sides = Graph.new(
            "background", centres[in_side], counts[in_side],
            title="outside the window", yerr=np.sqrt(counts[in_side]),
        )
        values = self._values(expression, selection)
        observed = float(((values >= ends[0]) & (values < ends[1])).sum())
        # Quiet, as the macro's own background fit is: the side bands are the viewer's working,
        # and Minuit's summary on every study would bury what the reader asked for.
        quiet = sides.fit(str(model), "Q")
        return _Fitted(histogram, sides, quiet, observed, ends, regions, booked)

    def sideband(self, expression: str, window: Any, model: str = "expo",
                 cut: str | None = None, span: Any = None, low: Any = None, high: Any = None,
                 sidebands: Any = None, bins: Any = None, record: bool = True) -> Sideband:
        """The side-band study of one gesture: fit ``model`` to the distribution outside
        ``window`` — a ``(low, high)`` pair or the cut string naming it — and read the
        signal inside the window off it.

        The live cut applies too, so the study is of what the selection left. ``span`` or
        ``low``/``high`` say how far the distribution is binned; ``sidebands`` names the
        bands outright when they are not simply everything outside the window.
        """
        selection = self._selection(cut)
        fitted = self._background(expression, window, sidebands, model, selection, bins,
                                  *_span(span, low, high))
        made = Sideband(fitted.histogram, fitted.sides, fitted.fit, fitted.observed,
                        fitted.expected)
        if record:
            booked = fitted.binning
            self.session.steps.append(
                SidebandStep(
                    expression=str(expression), cut=selection, bins=booked.bins, low=booked.low,
                    high=booked.high, window=fitted.window, sidebands=_bands(sidebands),
                    model=str(model), observed=fitted.observed, expected=fitted.expected,
                )
            )
        return made

    def subtract(self, target: str, expression: str, window: Any, sidebands: Any = None,
                 model: str = "expo", cut: str | None = None, span: Any = None,
                 bins: Any = None, low: Any = None, high: Any = None, target_bins: Any = None,
                 target_low: Any = None, target_high: Any = None,
                 record: bool = True) -> Subtracted:
        """The side-band-subtracted distribution of ``target``: its histogram in the window
        less ``scale`` times its histogram in the side bands, ``scale`` being what the
        background fitted to ``expression`` says the two regions hold in that ratio.

        Both target histograms share one binning, and the window the scale is read over is
        the window the target is cut on, so the answer is a subtraction and not a mixture
        of two different axes.
        """
        selection = self._selection(cut)
        fitted = self._background(expression, window, sidebands, model, selection, bins,
                                  *_span(span, low, high))
        booking = _target_binning(
            _asked(target_bins, target_low, target_high), self._values(target, selection)
        )
        # The regions are of ``expression``, where the peak and its background live;
        # ``target`` is only what is histogrammed inside them.
        inside = self._draw(target, join([selection, _within(expression, (fitted.window,))]),
                            bins=booking)
        outside = self._draw(target, join([selection, _within(expression, fitted.regions)]),
                             bins=booking)
        scale = fitted.inside / fitted.outside
        made = Subtracted(inside, outside, scale, inside - outside * scale)
        if record:
            booked, target_booked = fitted.binning, _binning(inside)
            self.session.steps.append(
                SubtractStep(
                    target=str(target), expression=str(expression), cut=selection,
                    bins=booked.bins, low=booked.low, high=booked.high,
                    target_bins=target_booked.bins, target_low=target_booked.low,
                    target_high=target_booked.high, window=fitted.window,
                    sidebands=_bands(sidebands), model=str(model), scale=scale,
                )
            )
        return made

    def _numeric(self, columns: Any) -> list[str]:
        """The columns a numeric study covers: every one this reader decodes as a single
        number, or those asked for; jagged and string columns are not single numbers and
        have no distribution to compare."""
        if columns is None:
            return [column.name for column in self.columns() if _single(column)]
        if isinstance(columns, str):
            return list(columns.split(":"))
        return [str(one) for one in columns]

    def distributions(
        self, columns: Any = None, cut: str | None = None
    ) -> dict[str, DrawnHistogram]:
        """Every numeric column's distribution under the live cut — the look-around after
        a cut: which branch moves, which does not, one histogram each.

        ``columns`` narrows it, as a list of names or one ``"a:b"`` string as ROOT
        spells it. Nothing is recorded: this is the looking that decides what to study,
        as :meth:`compare` is.
        """
        return {name: self.plot(name, cut, record=False) for name in self._numeric(columns)}

    def compare(self, columns: Any = None, cut: str | None = None,
                baseline: str = "") -> dict[str, Comparison]:
        """Every numeric column before and after the live cut (or ``cut``), most sculpted
        first: the two distributions on the binning of the one before, and how far apart
        they are.

        ``before`` is drawn under ``baseline`` — no cut at all by default — and the
        distance is the binned Kolmogorov distance, so a column the cut left alone sorts
        to the bottom however many entries the cut removed. Nothing is recorded: a
        comparison is a look, not a result to replay.
        """
        before_cut, after_cut = str(baseline), self._selection(cut)
        found: dict[str, Comparison] = {}
        for name in self._numeric(columns):
            before = self._draw(name, before_cut)
            booked = _binning(before)
            after = self._draw(name, after_cut, bins=(booked.bins, booked.low, booked.high))
            found[name] = Comparison(before, after, _kolmogorov(before, after))
        return dict(sorted(found.items(), key=lambda item: item[1].distance, reverse=True))

    def save_pass(self, path: Any, columns: Any = None, cut: str | None = None,
                  failed: bool = False, record: bool = True) -> str:
        """Write the entries the selection keeps — or, with ``failed``, the ones it removes
        — to ``path`` as a tree of the source tree's name, and return the path written.

        The writing is the engine's own copying, ``TTree::CopyTree`` as
        :func:`xrdroot.merging.copy` does it, so what lands in the file is what a ROOT
        macro's ``CopyTree`` would have put there, with no pyroot in the way.

        It lands beside ``path`` and is moved over it once the write has finished, so a pass
        that fails or is cancelled half way leaves what was there before instead of a file
        that is not one. ``path`` may not be a file this view is reading: that is refused in
        a sentence naming it, before anything is created.
        """
        selection = self._selection(cut)
        if failed and not selection.strip():
            raise UnsupportedFeatureError(
                "save_pass(failed=True) writes the entries a selection removes, and no cut is "
                "live, so it would write none; make the cut that removes them first"
            )
        if not self.session.file:
            raise UnsupportedFeatureError(
                "save_pass writes a pass by copying entries out of the file its tree was read "
                "from, and this tree names no file, having been built in memory; write the tree "
                "to a file, open that, and save the pass from there"
            )
        written = str(path)
        self._refusing(written, "the pass")
        kept = _names(columns)
        cut_here = f"!({selection})" if failed else (selection or None)
        _staged(
            written,
            lambda temporary: copy_tree(
                self.session.file,
                temporary,
                [self.session.tree],
                cut=cut_here,
                columns=kept,
                label=pathlib.Path(written).name,
            ),
        )
        if record:
            self.session.steps.append(
                SaveStep(path=written, cut=selection, columns=kept, failed=failed)
            )
        return written

    # -- the session: what was done, saved and opened again -----------------------------

    def export_c(self, path: Any, output: str = "") -> str:
        """Write the ROOT macro that replays this session to ``path``, and return the path.

        The macro is a function of the steps alone — see :func:`xrdroot.viewmacro.write_macro`
        — so what it replays is what was done, not what the cut list reads afterwards: the
        answer a session was made of is the answer the macro reproduces.

        The macro and the output file it names are both refused when either is a file this
        view is reading: the macro itself would truncate it, and a macro that opens its own
        input with ``RECREATE`` empties it the next time it is run. ``write_macro`` makes the
        same two comparisons against the session's own file; here they are made against every
        file the window has open, which only the viewer knows.
        """
        self._refusing(path, "the macro")
        self._refusing(output or f"{pathlib.Path(str(path)).stem}_out.root",
                       "the macro's output file")
        return write_macro(self.session, path, output)

    def save_session(self, path: Any) -> str:
        """Write this session — the source, the cuts kept and every step — to ``path`` as
        JSON, and return the path written."""
        written = pathlib.Path(str(path))
        self._refusing(path, "the session")
        written.write_text(self.session.to_json(), encoding="utf-8")
        return str(written)

    @classmethod
    def open_session(cls, path: Any) -> TTreeViewer:
        """Open the file and tree a saved session names, with its cuts and steps restored.

        The steps are restored, never re-run: a session is a record of what was done, and
        re-running a fit to learn what it said would let today's data answer for it.
        """
        held = pathlib.Path(str(path))
        session = Session.from_json(held.read_text(encoding="utf-8"))
        if not session.file:
            raise UnsupportedFeatureError(
                f"the session in {held.name} names no file, because the tree it was made on was "
                "built in memory; there is nothing for it to reopen"
            )
        viewer = cls(open_root(session.file)[session.tree])
        viewer.session = session
        viewer.cuts = session.cuts
        return viewer

