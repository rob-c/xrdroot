"""A histogram's buffer and the axis its entries shape: ROOT's ``TH1::BufferEmpty``.

A one-dimensional histogram booked with no range - ``TH1F("h", "h", 100, 0, 0)``,
the ``htemp`` a proxy's ``TTree::Draw`` fills - keeps its first thousand entries
(``TH1::GetDefaultBufferSize``) in a buffer rather than in bins. When the buffer
is full, or anything asks the histogram what it holds, the buffer is emptied
(``TH1::BufferEmpty``): the axis is given the range ``THLimitsFinder`` finds for
those entries and they are filled into it. An axis that may grow
(``SetCanExtend``) takes a later entry past either end by doubling its range
until the entry falls inside it, the bins it had refilled at their centres.

A histogram whose ``kAutoBinPTwo`` bit is set takes its range from
``TH1::AutoP2FindLimits`` instead: both ends a power of two apart, so that another
histogram binned the same way can be merged with it (see
:func:`.histops._merged`).

While entries wait in the buffer the histogram's xrdroot object is put aside, so
that whatever reads the histogram - its mean, a bin, a draw, a write - empties
the buffer first, as every reading method of ROOT's does. ROOT keeps the buffer
after such a read, and a later fill clears the bins and buffers again; the
buffer is let go for good once it is full.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...extending import buffer_size
from ...limits import AUTO_SIDE, auto_p2_limits, find_good_limits
from .environ import gEnv
from .messages import message

__all__: list[str] = []

#: Where the histogram's xrdroot object waits while the buffer holds entries.
ASIDE = "_unbuffered"


class Buffer(list[Any]):
    """The entries a buffer holds, standing for ROOT's ``Double_t *fBuffer``.

    ROOT hands a macro the pointer, which is true from the moment the buffer is
    made - before a single entry is in it - and null once the buffer is let go, so
    ``if (h->GetBuffer())`` asks whether there is a buffer at all. A list would be
    false while it is empty, which is the one thing this class does differently.
    """

    def __bool__(self) -> bool:
        return True


class Growth:
    """What one histogram's axis is still to learn: the entries buffered, if any, and
    whether its range is yet to be found."""

    __slots__ = ("buffer", "emptied", "unranged", "size")

    def __init__(self, size: int, unranged: bool = True) -> None:
        #: How many entries the buffer holds before it is emptied for good.
        self.size = size
        #: ``(x, w)`` of each entry not binned yet, or ``None`` once the buffer is let go.
        self.buffer: Buffer | None = Buffer() if size > 0 else None
        #: Has the histogram been filled from the buffer, which it still keeps?
        self.emptied = False
        #: Is the axis still without the range its entries give it?
        self.unranged = unranged and size > 0

    def fill(self, histogram: Any, args: tuple[Any, ...]) -> int | None:
        """One entry: ``-2`` if the buffer took it, else ``None`` for the fill to go on - into
        an axis grown to take it, when it may grow."""
        if isinstance(args[0], (str, bytes)) or np.ndim(args[0]) > 0:
            return None  # a label, or many entries at once: no axis of numbers to shape
        x = float(args[0])
        if self.buffer is not None:
            if self.emptied:
                self._refilling(histogram)
            if len(self.buffer) < self.size:
                self.buffer.append((x, float(args[1]) if len(args) > 1 else 1.0))
                _aside(histogram)
                return -2
            self.empty(histogram, final=True)
        extend(histogram, x)
        return None

    def _refilling(self, histogram: Any) -> None:
        """A fill after a read: the bins the read filled are emptied, and the buffer goes on."""
        self.emptied = False
        histogram.__dict__["_xrd"].reset()

    def empty(self, histogram: Any, final: bool = False) -> int:
        """``TH1::BufferEmpty``: the axis made from the buffered entries, and they filled in.

        ``final`` lets the buffer go, as a full one is; otherwise it is kept, and the
        next fill starts it again from these entries.
        """
        held = histogram.__dict__.pop(ASIDE, None)
        if held is not None:  # not when a read emptied it just before the fill that fills it
            histogram.__dict__["_xrd"] = held
        entries: list[tuple[float, float]] = self.buffer or []
        if final:
            self.buffer = None
        self._ranged(histogram, [x for x, _ in entries if math.isfinite(x)])
        for x, weight in entries:
            extend(histogram, x)
            histogram._xrd.fill_one([x], weight)
        self.emptied = not final
        return len(entries)

    def _ranged(self, histogram: Any, xs: list[float]) -> None:
        """The axis given the range of ``xs``: ``THLimitsFinder``'s, for an axis with none, or
        the one it grows to, for an axis that may grow."""
        if not xs:
            return
        low, high = min(xs), max(xs)
        unranged, self.unranged = self.unranged, False
        histogram.__dict__.pop("_auto_axes", None)
        axis = histogram._xrd.axes[0]
        # An axis filled by label has the range of its labels, as ROOT's has once one is filled.
        if unranged and not histogram.GetXaxis()._labels():
            _reaxed(histogram, *_found_limits(histogram, axis.nbins, low, high))
            return
        extend(histogram, low)
        extend(histogram, high)


def _found_limits(histogram: Any, nbins: int, low: float, high: float) -> tuple[int, float, float]:
    """The axis ``BufferEmpty`` gives a histogram of no range: ``THLimitsFinder``'s, or the
    power-of-two one when the histogram asked for autobinning that way.

    ROOT falls back to the limits finder, with a warning, when the power-of-two one
    cannot place the values - which is when they have no range at all.
    """
    if histogram.TestBit(histogram.kAutoBinPTwo):
        side = gEnv.GetValue("Hist.Binning.Auto.Side", AUTO_SIDE)
        found = auto_p2_limits(nbins, low, high, float(side))
        if found is not None:
            return found.nbins, found.low, found.high
        message("Warning", f"{histogram.ClassName()}::BufferEmpty",
                "inconsistency found by power-of-2 autobin algorithm: fallback to standard method")
    good = find_good_limits(nbins, low, high)
    return good.nbins, good.low, good.high


def _aside(histogram: Any) -> None:
    """Put the xrdroot object aside while entries wait, so a read empties the buffer."""
    held = histogram.__dict__.pop("_xrd", None)
    if held is not None:
        histogram.__dict__[ASIDE] = held


def buffered(histogram: Any) -> Any:
    """The xrdroot object of a histogram whose entries wait in its buffer, the buffer emptied
    into it first - what reading ``_xrd`` gives while it is put aside - or ``None``."""
    growth = histogram.__dict__.get("_growth")
    if growth is None or ASIDE not in histogram.__dict__:
        return None
    growth.empty(histogram)
    return histogram.__dict__["_xrd"]


def buffer_empty(histogram: Any, action: Any = 0) -> int:
    """``TH1::BufferEmpty(action)``: bin the buffered entries and return how many there were.

    A positive ``action`` lets the buffer go, as ROOT's does after filling it for
    good; zero keeps it with the count marked negative, so a later read does not
    fill the same entries a second time.
    """
    growth = histogram.__dict__.get("_growth")
    if growth is None or growth.buffer is None:
        return 0
    final = int(action) > 0
    if not len(growth.buffer):
        if final:
            growth.buffer = None
        return 0
    if growth.emptied:
        if not final:
            return 0
        growth._refilling(histogram)
    return int(growth.empty(histogram, final=final))


def growing(histogram: Any, size: int, unranged: bool = False) -> None:
    """Make ``histogram`` buffer its first ``size`` entries, or - ``0`` - only grow, and see
    whether its axis is still to learn its range from those entries."""
    if histogram.DIM == 1 and "_growth" not in histogram.__dict__:
        histogram.__dict__["_growth"] = Growth(buffer_size(size), unranged)


def set_default_buffer(size: Any = 1000) -> None:
    """``TH1::SetDefaultBufferSize``: how many entries a histogram booked from now on buffers.

    Zero - or anything below it - is ROOT's answer for histograms with no buffer at
    all, which then bin their entries into the axis they were booked with.
    """
    wanted = int(size)
    from ...extending import DEFAULT_BUFFER

    DEFAULT_BUFFER[0] = wanted if wanted > 0 else 0


def set_buffer(histogram: Any, bufsize: Any, option: str = "") -> None:
    """``TH1::SetBuffer``: the entries this histogram keeps before it bins them.

    ROOT empties the buffer it has and lets it go first, makes a buffer under a
    hundred entries a hundred, and with no size at all leaves none - the opens
    ``option`` takes no part in it.
    """
    if histogram.DIM != 1:
        raise UnsupportedFeatureError(
            f"{histogram.ClassName()} is a histogram of {histogram.DIM} axes, and only a "
            f"one-dimensional histogram's buffer is modelled here; book it with the range it "
            f"is to have instead of buffering its first entries"
        )
    growth = histogram.__dict__.get("_growth")
    if growth is not None and growth.buffer is not None:
        growth.empty(histogram)  # ROOT empties, and keeps, the buffer that was there
    size = buffer_size(int(bufsize))
    unranged = 0 in histogram.__dict__.get("_auto_axes", ())
    if not size and not unranged:
        histogram.__dict__.pop("_growth", None)
        return
    histogram.__dict__["_growth"] = Growth(size, unranged)


def get_buffer(histogram: Any) -> Buffer | None:
    """``TH1::GetBuffer``: the entries waiting to be binned, or ``None`` for no buffer."""
    growth = histogram.__dict__.get("_growth")
    return None if growth is None else growth.buffer


def get_buffer_size(histogram: Any) -> int:
    """``TH1::GetBufferSize``: the cells of the buffer ROOT would have made here.

    A buffer of ``n`` entries holds the count, then a weight and a value for each -
    ``1 + n * (fDimension + 1)`` cells - and answers ``0`` once it is let go.
    """
    growth = histogram.__dict__.get("_growth")
    if growth is None or growth.buffer is None:
        return 0
    return int(1 + growth.size * (histogram.DIM + 1))


def get_buffer_length(histogram: Any) -> int:
    """``TH1::GetBufferLength``: how many entries are waiting to be binned."""
    held = get_buffer(histogram)
    return 0 if held is None else len(held)


def new_limits(low: float, high: float, x: float) -> tuple[float, float] | None:
    """``TH1::FindNewAxisLimits``: the range doubled until ``x`` falls in it, or ``None``."""
    if low >= high:
        return None
    span = high - low
    for _ in range(65):
        if x < low:
            low, span = low - span, span * 2
        elif x >= high:
            high, span = high + span, span * 2
        else:
            return low, high
    return None


def extend(histogram: Any, x: float) -> None:
    """``TH1::ExtendAxis``: the x axis grown to take ``x``, if it may grow and ``x`` is past it.

    The bins are refilled at their centres; what was in the underflow and the
    overflow is lost, with ROOT's warning. The sums the statistics come from are
    kept, as ROOT's ``Reset("ICE")`` keeps them.
    """
    xrd = histogram._xrd
    axis = xrd.axes[0]
    if axis.low <= x < axis.high or not histogram.GetXaxis().CanExtend():
        return
    if math.isnan(x):
        histogram.SetCanExtend(0)
        return
    found = new_limits(axis.low, axis.high, x)
    if found is None or not axis.even or histogram.GetXaxis().IsAlphanumeric():
        return
    contents = np.array(xrd._bins, dtype=np.float64)
    squares = xrd._sumw2()
    squares = None if squares is None else np.array(squares)
    centres = axis.root_centers()
    made = _reaxed(histogram, axis.nbins, *found)
    _refilled(histogram, made, contents, squares, centres)


def _refilled(histogram: Any, made: Any, contents: Any, squares: Any, centres: Any) -> None:
    """The old bins' contents, and squares of weights, put in the bins their centres fall in."""
    cells = made._cells()
    sums = made._sumw2()
    lost = contents[0] != 0 or contents[-1] != 0
    inner = np.nonzero(contents[1:-1])[0] + 1
    targets = made.axes[0].find_bin(centres[inner])
    np.add.at(cells, targets, contents[inner].astype(cells.dtype))
    if squares is not None and sums is not None:
        np.add.at(sums, targets, squares[inner])
    if lost:
        message("Warning", f"{histogram.ClassName()}::ExtendAxis",
                "Histogram %s has underflow or overflow in the axis that is extendable their "
                "content will be lost", histogram.GetName())  # fmt: skip


def rebooked(xrd: Any, nbins: int, low: float, high: float) -> Any:
    """``axis->Set(nbins, low, high)`` of an xrdroot histogram's x axis, and the histogram
    that stands for it once the axis has said what it is.

    Everything else of the axis - its title, whether it may grow - is kept, the bins
    are made empty, and the squares of the weights are kept only if they were: what a
    caller fills in afterwards is the merged content
    (:func:`.histops._merged`).
    """
    squared = xrd._sumw2() is not None
    row = xrd._core["fXaxis"]
    row.update(fNbins=int(nbins), fXmin=float(low), fXmax=float(high), fXbins=np.zeros(0))
    cells = int(nbins) + 2
    xrd._core["fNcells"] = cells
    xrd._home[xrd._key] = np.zeros(cells, dtype=xrd._cells().dtype)
    if squared:
        xrd._core["fSumw2"] = np.zeros(cells)
    return type(xrd)(xrd.classname, xrd.members)


def _reaxed(histogram: Any, nbins: int, low: float, high: float) -> Any:
    """The same axis for a histogram a caller stands for, which stands for the result."""
    made = rebooked(histogram._xrd, nbins, low, high)
    histogram._replace(made)
    return made
