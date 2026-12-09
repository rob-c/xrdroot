"""The entries themselves, read as plain arrays: ranges, samples, the statistics box, sparklines.

A picture of two expressions has to know where to draw its axes before it reads anything, and
a scatter, a profile and a sparkline are all the entries rather than a binning of them. That
arithmetic lives here, once each, so that the same range is used by every chart of the same
expression and so that the numbers in the statistics box are read from the same array the
scatter draws. Nothing here knows what a file is or what a widget is; the workbench hands in
its own viewer and keeps the answers it wants to read only once.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from ._format import cell, count, number
from .axes import tick_step

__all__ = [
    "SAMPLE_SEED",
    "SPARKLINE_BINS",
    "SPARKLINE_ENTRIES",
    "read",
    "robust",
    "occupied",
    "sampled",
    "sparkline_counts",
    "stats_rows",
]

#: The share of the entries a default range cuts off at each end. A distribution with one far
#: entry in it is common - a mis-measured momentum, a background event - and drawing the whole
#: range would flatten everything else into a corner of the frame; 0.3% either side leaves a
#: thousand-entry tail visible in a hundred thousand entries and costs nothing that is read.
OUTLIER = 0.3

#: How many tick steps a default range is rounded out to: ten steps across is a step of 1, 2 or
#: 5 times a power of ten per tenth of the data, which puts round numbers on the axis ends.
RANGE_STEPS = 10

#: The seed every sample is drawn from. One fixed seed, so that a scatter shows the same discs
#: when the picture is repainted: a cloud that reshuffles under the cursor is not a picture of
#: anything, and a reader comparing two cuts compares two pictures of different entries.
SAMPLE_SEED = 1

#: How many bins a branch's sparkline has: the row is a few centimetres wide and 28 bars fill it
#: without any of them becoming a smudge.
SPARKLINE_BINS = 28

#: How many entries a sparkline reads: the first twenty thousand, which is the shape of a
#: distribution and not its every entry - a branch row is drawn as soon as it scrolls into
#: view, and reading a million entries to draw 28 bars would stall the list.
SPARKLINE_ENTRIES = 20_000

#: The names the statistics box gives each axis, in the order the axes are shown.
AXIS_NAMES = ("x", "y", "z")
#: What an axis with nothing in it says where its mean would be: the same mark a table's empty
#: cell carries, because a mean of no entries is not a number.
NOTHING = cell(None)

#: How many values one sum of the statistics box takes at a time. A moment is a sum over the whole
#: column, and the box is asked for on every paint: taking it a million values at a time is eight
#: megabytes of doubles whatever the tree's length, and one wide array fewer than asking ``np.std``
#: for it, which would widen the column first.
MOMENT = 1 << 20


def read(
    viewer: Any, expressions: Sequence[str], cut: str | None = None,
    entries: int | None = None,
) -> dict[str, np.ndarray[Any, Any]]:
    """The entries a selection keeps, one array per expression, read as the engine reads them.

    The expressions are ``TTree::Draw`` expressions and not only branch names, so a picture of
    ``sqrt(pt)`` is read the way the plot is filled. A ``cut`` of ``""`` reads the whole tree,
    which is what the axes' ranges are taken from.
    """
    names = [str(one) for one in expressions]
    held = viewer.values(names, cut=cut, entries=entries)
    return {name: np.asarray(held[name], dtype=float) for name in names}


#: Maximum sample size passed to ``np.percentile`` in :func:`robust`. Multi-GB arrays above this
#: count are stride-sampled deterministically so axis estimation stays in a few megabytes.
ROBUST_SAMPLE = 2_000_000


def _robust_sample(values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Subsample very large arrays deterministically before percentile estimation."""
    if values.size <= ROBUST_SAMPLE:
        return values
    stride = max(1, values.size // ROBUST_SAMPLE)
    return values[::stride]


def robust(values: np.ndarray[Any, Any], target: int = RANGE_STEPS) -> tuple[float, float]:
    """The ends to draw ``values`` between: the middle 99.4% of them, widened to round numbers.

    A quarter of a percent either side is what :data:`OUTLIER` explains; the widening is what
    makes the axis ends readable, because the 0.3rd percentile of any real distribution is a
    number like 4.9831 and an axis running from 4.9831 to 6.0214 is a rubbish axis. Values
    that are not numbers are left out, and a set with none of them - or with one value in it -
    still gets a range with two ends, since an axis is drawn whatever the data does.
    """
    sample = _robust_sample(values)
    kept = sample[np.isfinite(sample)]
    if kept.size == 0:
        return (0.0, 1.0)
    low, high = (float(one) for one in np.percentile(kept, [OUTLIER, 100.0 - OUTLIER]))
    step = tick_step(low, high, target)
    start, end = math.floor(low / step) * step, math.ceil(high / step) * step
    #: A bin is half-open at its top, so an end that lands exactly on the data's own last value
    #: would leave that value outside the picture: one more step out keeps it in, and that is
    #: what lets a picture of integer counts - a jet multiplicity, say - show its highest one.
    end = end + step if end == float(kept.max()) else end
    return (start, end) if end > start else (start, start + step)


def sampled(total: int, limit: int) -> np.ndarray[Any, Any]:
    """Which of ``total`` entries a scatter draws: all of them, or ``limit`` of them.

    A sample rather than the first entries, because the first nine thousand entries of a tree
    are not a picture of the tree - a file is often ordered by whatever wrote it. Uses
    O(``limit``) sampling without replacement rather than permuting all ``total`` indices, so
    multi-hundred-million-entry trees take kilobytes instead of gigabytes.
    """
    if total <= limit:
        return np.arange(total)
    keep = max(int(limit), 0)
    drawn = np.random.default_rng(SAMPLE_SEED).choice(total, size=keep, replace=False)
    return np.sort(drawn)


def stats_rows(
    expressions: Sequence[str], held: Mapping[str, np.ndarray[Any, Any]]
) -> tuple[tuple[str, str], ...]:
    """The statistics box as ROOT's own lists it: the entries, then a mean and a deviation per
    axis.

    One expression reads ``Entries, Mean, Std Dev``; more than one names the axis each row is
    of, because a box with two means in it and no word for which is which is a puzzle. The
    deviation is the population one ROOT reports (``TH1::GetRMS``), not the sample deviation:
    the box describes the entries drawn rather than estimating a parent distribution. A draw
    fills one, two or three axes - the engine refuses anything else - so the axes named are x,
    y and z and no more.
    """
    first = held[expressions[0]]
    rows = [("Entries", count(first.size))]
    if len(expressions) == 1:
        rows.extend([("Mean", _mean(first)), ("Std Dev", _deviation(first))])
        return tuple(rows)
    rows += [(_axis("Mean", at), _mean(held[one])) for at, one in enumerate(expressions)]
    rows += [(_axis("Std Dev", at), _deviation(held[one])) for at, one in enumerate(expressions)]
    return tuple(rows)


def _axis(label: str, at: int) -> str:
    """One row's name for the axis it is of: ``Mean x``, and ``Mean`` for the only axis."""
    return f"{label} {AXIS_NAMES[at]}"


def _mean(values: np.ndarray[Any, Any]) -> str:
    """One axis's mean, or the mark an empty axis carries.

    Summed in doubles whatever the column is kept as: a ``float32`` branch is stored four bytes an
    entry and ROOT fills its histogram in doubles, so the two agree only if the sum is taken in
    the width the sum is reported in. ``np.mean`` with a wider dtype accumulates without copying
    the column, which is why the sum and not the column is what is widened.
    """
    return NOTHING if values.size == 0 else number(_doubled_mean(values))


def _deviation(values: np.ndarray[Any, Any]) -> str:
    """One axis's deviation, or the mark an empty axis carries: ROOT's population deviation.

    Summed in doubles a slice at a time. ``np.std(column, dtype=float64)`` would be the same
    number and one array the size of the tree: it takes every value's distance from the mean in
    doubles before squaring it, which for seventy-two million ``float32`` entries is eight bytes
    each of a column the file wrote four. A million values at a time is eight megabytes, and the
    deviation is the sum of what each slice holds.
    """
    if values.size == 0:
        return NOTHING
    mean = _doubled_mean(values)
    total = sum(_squares_of(values, mean, low) for low in range(0, values.size, MOMENT))
    return number(float(np.sqrt(total / values.size)))


def _doubled_mean(values: np.ndarray[Any, Any]) -> float:
    """The mean of a column, summed in doubles however narrow the values were stored."""
    return float(np.mean(values, dtype=np.float64))


def _squares_of(values: np.ndarray[Any, Any], mean: float, low: int) -> float:
    """The squared distances from ``mean`` of the values from ``low`` up to the next slice."""
    part = np.array(values[low : low + MOMENT], dtype=np.float64)
    part -= mean
    return float(np.sum(part * part))


def sparkline_counts(values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """One branch's distribution as a row of bar heights: its middle 99.4% in 28 bins.

    The same range rule as a picture's axes, so that a row's sparkline and a plot of the same
    branch have the same shape, and counts rather than densities, because a row says how many
    entries a bar holds and not how tall it is per unit.
    """
    return np.histogram(values, bins=SPARKLINE_BINS, range=robust(values))[0]


def occupied(column: Any, moment: int = MOMENT) -> tuple[float, float] | None:
    """The lowest and highest finite value of a kept column, a slice of it at a time.

    A fit is made over where the entries are and not over the padding an axis rounded out to
    round numbers has added, and where they are is two numbers whatever the column's length: they
    are taken a slice at a time, at the width the column was kept in, so that finding them costs
    a slice and not a copy of the tree in doubles.
    """
    content = column.content
    low, high = math.inf, -math.inf
    for at in range(0, content.size, moment):
        finite = np.asarray(content[at : at + moment])
        finite = finite[np.isfinite(finite)]
        if finite.size:
            low, high = min(low, float(finite.min())), max(high, float(finite.max()))
    return None if low > high else (low, high)
