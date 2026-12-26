"""A histogram's bins, by ROOT's numbers: filling them, reading them, setting them.

ROOT numbers bins from 1, with 0 the underflow and ``n + 1`` the overflow,
and a histogram of more than one axis has a *global* bin, x fastest:
``bin = binx + (nx + 2) * (biny + (ny + 2) * binz)``. Everything here takes
either, as ROOT's overloads do - ``GetBinContent(bin)`` or
``GetBinContent(binx, biny)`` - and works on the xrdroot histogram's own
arrays, so a bin set here is a bin written.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import numpy as np

from ...filling import add_to_cells
from .messages import message
from .strings import TString

#: The types of a coordinate or weight a fill of one entry takes as it is: a macro's ``float``
#: loop variable is NumPy's ``float32``.
SCALARS = frozenset({int, float, np.float64, np.float32, np.int64, np.int32})

__all__: list[str] = []


class _WeightArray(np.ndarray):  # type: ignore[misc]
    """The squared weights as ROOT's ``TH1::GetSumw2()`` hands them over: a ``TArrayD``.

    A NumPy view keeps the arithmetic every caller here already does working, while
    ``GetArray`` answers the pointer a C++ macro asks of the array ROOT returns.
    """

    def GetArray(self) -> np.ndarray[Any, Any] | None:
        """``TArrayD::GetArray``: the values themselves, or NULL for no values."""
        return self if len(self) else None


class Bins:
    """``Fill``, ``GetBinContent``, ``SetBinContent`` and the rest of a ``TH1``'s bins."""

    _xrd: Any
    _core: Any
    DIM: int
    GetDimension: Any

    if TYPE_CHECKING:  # what a type checker reads is the attribute above, always there
        pass
    else:

        def __getattr__(self, name: str) -> Any:
            """``_xrd`` while entries wait in the buffer: the buffer emptied into it first, as
            every method of ROOT's that reads a histogram empties it (:mod:`.histgrowth`)."""
            if name == "_xrd":
                from .histgrowth import buffered

                held = buffered(self)
                if held is not None:
                    return held
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")

    def _widths(self) -> list[int]:
        """The cells along each axis, flow included, as the global bin number counts them."""
        return [len(axis) + 2 for axis in self._xrd.axes]

    def GetBin(self, binx: int, biny: int = 0, binz: int = 0) -> int:
        """``GetBin``: the global bin of ``(binx, biny, binz)``, each clamped to its flow bins."""
        widths = self._widths()
        parts = [
            min(max(int(b), 0), width - 1)
            for b, width in zip((binx, biny, binz), widths, strict=False)
        ]
        total = 0
        for part, width in zip(reversed(parts), reversed(widths), strict=False):
            total = total * width + part
        return total

    def GetBinXYZ(self, bin: int, binx: Any, biny: Any = None, binz: Any = None) -> tuple[int, ...]:
        """``GetBinXYZ``: a global bin's bin along each axis, into what is given, and back."""
        from .refs import store

        found, rest = [], int(bin)
        for width in self._widths():
            rest, part = divmod(rest, width)
            found.append(part)
        found += [0] * (3 - len(found))
        for target, value in zip((binx, biny, binz), found, strict=False):
            store(target, value)
        return tuple(found)

    def _flows(self, bin: int, iaxis: int, low: bool) -> bool:
        """Whether the global bin is in an underflow (``low``) or overflow along ``iaxis`` -
        any axis, for 0 - as ``IsBinUnderflow`` and ``IsBinOverflow`` have it."""
        parts, rest = [], int(bin)
        widths = self._widths()
        for width in widths:
            rest, part = divmod(rest, width)
            parts.append(part)
        chosen = range(len(widths)) if not iaxis else [int(iaxis) - 1]
        return any(_flowing(parts, widths, i, low) for i in chosen)

    def IsBinUnderflow(self, bin: int, iaxis: int = 0) -> bool:
        return self._flows(bin, iaxis, True)

    def IsBinOverflow(self, bin: int, iaxis: int = 0) -> bool:
        return self._flows(bin, iaxis, False)

    def _global(self, args: tuple[Any, ...]) -> int:
        """The global bin a ``(bin)`` or ``(binx, biny[, binz])`` call names."""
        return int(args[0]) if len(args) == 1 else self.GetBin(*args)

    def _split(self, args: tuple[Any, ...], values: int) -> tuple[int, tuple[Any, ...]]:
        """A setter's bin, from however many bin numbers came before its ``values`` values."""
        return self._global(args[: len(args) - values]), args[len(args) - values :]

    # -- filling ------------------------------------------------------------------------

    def Fill(self, *args: Any) -> int:
        """``Fill(x[, y[, z]][, w])``: one entry, and the global bin it went to.

        A string coordinate - a ``TString`` too - fills the bin of that label,
        made on the axis if it has none yet, as ROOT fills a histogram of
        categories.
        """
        growth = self.__dict__.get("_growth")
        if growth is not None:  # an axis its entries shape: buffered, or grown to take them
            done = growth.fill(self, args)
            if done is not None:
                return int(done)
        if set(map(type, args)) <= SCALARS:  # plain numbers: the common case, at its quickest
            self._check_ranged(args)
            coordinates: list[Any] = [float(value) for value in args[: self.DIM]]
            return self._fill_one(args, coordinates, False)
        return self._fill_any(args)

    def _fill_any(self, args: tuple[Any, ...]) -> int:
        """``Fill`` of what is not plain numbers: labels, ``TString``s, or arrays at once."""
        args = tuple(str(one) if isinstance(one, TString) else one for one in args)
        if args and np.ndim(args[0]) > 0:
            return self._fill_arrays(args)
        self._check_ranged(args)
        coordinates = self._coordinates(args)
        if coordinates is None:
            return -1
        return self._fill_one(args, coordinates, any(isinstance(one, str) for one in args))

    def _coordinates(self, args: tuple[Any, ...]) -> list[Any] | None:
        """Where each value of an entry falls, or ``None`` for a label an axis ignores."""
        found = [self._coordinate(at, value) for at, value in enumerate(args[: self.DIM])]
        return None if any(coordinate is None for coordinate in found) else found

    def _check_ranged(self, args: tuple[Any, ...]) -> None:
        """Refuse a number filled into an axis booked with no range, which ROOT bins by the
        range of its first entries - the buffer of them it keeps - and this keeps only for a
        histogram of one axis (:mod:`.histgrowth`)."""
        auto = self.__dict__.get("_auto_axes")
        if not auto:
            return
        numbers = [at for at in auto if at < len(args) and not isinstance(args[at], str)]
        if numbers:
            from ...errors import UnsupportedFeatureError

            owner: Any = self  # a histogram, whose bins these are
            raise UnsupportedFeatureError(
                f"{owner.GetName()!r} was booked with an axis of no range (its upper edge at or "
                f"below its lower one), which ROOT fills from a buffer of the first entries "
                f"and then gives the range they span; that buffer is kept here only for a "
                f"histogram of one axis - give the axis its range, or fill it by label"
            )

    def _fill_one(self, args: tuple[Any, ...], coordinates: list[Any], labelled: bool) -> int:
        """One entry at its coordinates; by label, the sums along an axis that may grow stay
        as they were, as ROOT's do."""
        weight = float(args[self.DIM]) if len(args) > self.DIM else 1.0
        if not labelled:  # no label, no sum frozen
            return int(self._xrd.fill_one(coordinates, weight))
        frozen = self._frozen_moments(args)
        found = self._xrd.fill_one(coordinates, weight)
        self._core().update(frozen)
        return int(found)

    def _frozen_moments(self, args: tuple[Any, ...]) -> dict[str, Any]:
        """The sums along each axis filled by label that may grow: ROOT leaves those alone."""
        axes = self._axes()  # type: ignore[attr-defined]
        letters = [
            letter
            for letter, axis, value in zip("xyz", axes, args, strict=False)
            if isinstance(value, str) and axis.CanExtend() and axis.IsAlphanumeric()
        ]
        return self._frozen_along(letters)

    def _frozen_along(self, letters: list[str]) -> dict[str, Any]:
        """The one-dimensional case needs two fields regardless of the histogram's metadata."""
        core = self._core()
        if self.DIM == 1:
            return {key: core[key] for key in ("fTsumwx", "fTsumwx2")} if letters else {}
        return {key: core[key] for key in core if key.startswith("fTsumw")
                and any(letter in key[6:] for letter in letters)}  # fmt: skip

    def _fill_arrays(self, args: tuple[Any, ...]) -> int:
        """``Fill(xs[, ys][, ws])`` - PyROOT's - an entry for each element: ``-1``, no one bin."""
        columns = [np.asarray(value, dtype=np.float64) for value in args[: self.DIM]]
        weights = np.asarray(args[self.DIM], dtype=np.float64) if len(args) > self.DIM else None
        self._xrd.fill(*columns, weight=weights)
        return -1

    def _coordinate(self, at: int, value: Any) -> float | None:
        """Where a value falls; a new label takes the next free bin, as ``TAxis::FindBin`` does.

        The first label makes an axis that can be one of categories extendable
        and alphanumeric; one past its last bin doubles it if it may grow, and
        is ignored, with ROOT's ``Info``, if it is not of categories.
        """
        if not isinstance(value, str):
            return float(value)
        axis = self._axes()[at]  # type: ignore[attr-defined]
        found = axis.FindFixBin(value)
        if found >= 0:
            return float(axis.GetBinCenter(found))
        if not axis._labels() and axis.CanBeAlphanumeric():
            axis.SetCanExtend(True)
            axis.SetAlphanumeric(True)
        if not axis.IsAlphanumeric():
            message("Info", "FindBin", "Label %s is not in the list and the axis is not "
                    "alphanumeric - ignore it", value)  # fmt: skip
            return None
        return self._labelled(at, value)

    def _labelled(self, at: int, value: str) -> float:
        """A new label's bin: the next free one, the axis doubled first if full and able to grow."""
        from .deflate import inflated

        axis = self._axes()[at]  # type: ignore[attr-defined]
        found = len(axis._labels()) + 1
        if found > axis.GetNbins() and axis.CanExtend():
            self._replace(inflated(self, at))  # type: ignore[attr-defined]
            axis = self._axes()[at]  # type: ignore[attr-defined]
        axis.SetBinLabel(found, value)
        return float(axis.GetBinCenter(found))

    def FillN(self, ntimes: int, x: Any, *rest: Any) -> None:
        """``FillN(n, x, w[, stride])``, or for two axes ``FillN(n, x, y, w)``: many entries.

        An axis its entries shape takes them one at a time, as ROOT does: its range comes from
        the first of them, and a later one may have to wait for it or move it.
        """
        count = int(ntimes)
        columns = [np.asarray(x, dtype=np.float64)[:count]]
        if self.DIM > 1:
            columns.append(np.asarray(rest[0], dtype=np.float64)[:count])
            rest = rest[1:]
        weights = rest[0] if rest else None
        weight = None if weights is None else np.asarray(weights, dtype=np.float64)[:count]
        if "_growth" in self.__dict__:
            each = columns if weight is None else [*columns, weight]
            for entry in zip(*(column.tolist() for column in each), strict=True):
                self.Fill(*entry)
            return
        self._xrd.fill(*columns, weight=weight)

    # -- reading and setting bins ----------------------------------------------------------

    def GetBinContent(self, *args: Any) -> float:
        """``GetBinContent(bin)`` or ``(binx, biny[, binz])``."""
        bin = self._global(args)
        return self._one_content(bin)

    #: One bin's content and one bin's error, which the class a histogram is answers for
    #: itself: straight out of its storage, or - for a profile, whose bins are means and
    #: whose errors are spreads - out of the array of them it keeps.
    _one_content: Callable[[int], float]
    _one_error: Callable[[int], float]

    def _contents(self) -> np.ndarray[Any, Any]:
        """Every bin's content, flow included, flat in global-bin order."""
        return np.asarray(self._xrd._bins)

    def RetrieveBinContent(self, bin: int) -> float:
        return self.GetBinContent(bin)

    def FindFirstBinAbove(
        self, threshold: float = 0.0, axis: int = 1, firstbin: int = 0, lastbin: int = -1
    ) -> int:
        """``FindFirstBinAbove``: the lowest bin along ``axis`` holding more than ``threshold``.

        ROOT's own search, in ROOT's own numbering: along ``axis`` from ``firstbin`` - which
        is 1 when given below 1 - to ``lastbin`` - which is that axis's last bin when given
        below 0 or past it. A histogram of more than one axis answers with this axis's bin
        number if *any* bin of the other axes at that number is above the threshold, so the
        planes of the other axes are walked for each bin in turn. ``-1`` if no bin is.
        """
        return self._find_above(threshold, axis, firstbin, lastbin, True)

    def FindLastBinAbove(
        self, threshold: float = 0.0, axis: int = 1, firstbin: int = 0, lastbin: int = -1
    ) -> int:
        """``FindLastBinAbove``: ``FindFirstBinAbove``'s search run downwards, highest bin first."""
        return self._find_above(threshold, axis, firstbin, lastbin, False)

    def _find_above(
        self, threshold: float, axis: int, firstbin: int, lastbin: int, forward: bool
    ) -> int:
        """The bin ``FindFirstBinAbove`` and ``FindLastBinAbove`` search for, in either
        direction: they differ only in the order they walk the bins this axis numbers."""
        counts = [found.GetNbins() for found in self._axes()]  # type: ignore[attr-defined]
        chosen = _checked_axis(int(axis), len(counts))
        low, high = _span(firstbin, lastbin, counts[chosen])
        steps = range(low, high + 1) if forward else range(high, low - 1, -1)
        for step in steps:
            if self._any_above(threshold, chosen, counts, step):
                return int(step)
        return -1

    def _any_above(self, threshold: float, chosen: int, counts: list[int], step: int) -> bool:
        """Whether any bin of the other axes at bin ``step`` of ``chosen`` is above the
        threshold - every bin of the plane through this histogram at that number."""
        planes = [range(1, count + 1) for at, count in enumerate(counts) if at != chosen]
        return any(
            self._one_content(self.GetBin(*[*plane[:chosen], step, *plane[chosen:]])) > threshold
            for plane in itertools.product(*planes)
        )

    def SetBinContent(self, *args: Any) -> None:
        """``SetBinContent(bin, c)`` or ``(binx, biny[, binz], c)``: and one more entry."""
        bin, (content,) = self._split(args, 1)
        core = self._core()
        core["fEntries"] = float(core["fEntries"]) + 1.0
        core["fTsumw"] = 0.0
        cells = self._xrd._cells()
        if 0 <= bin < len(cells):
            cells[bin] = content

    def AddBinContent(self, *args: Any) -> None:
        """``AddBinContent(bin[, w])`` - or ``AddBinContent(binx, biny[, binz][, w])``, as
        each TH2 and TH3 overloads it: the bin numbers are one per axis, so the last argument
        is the weight only when there are more of them than the histogram has axes."""
        axes = self.GetDimension()
        coordinates = args[:axes]
        weight = float(args[axes]) if len(args) > axes else 1.0
        self._add_to_bin(self._global(tuple(int(each) for each in coordinates)), weight)

    def _add_to_bin(self, bin: int, weight: float) -> None:
        """``weight`` added to the **global** bin ``bin``, which the histogram's own loops
        (``Eval``, a function set bin by bin) use where a macro would name the coordinates.
        It is added as the bin is stored: a ``TH1F`` takes a ``Float_t``, a ``TH1I`` a whole
        number, which stops at the largest it holds."""
        add_to_cells(self._xrd._cells()[int(bin) : int(bin) + 1], float(weight))

    def SetContent(self, content: Any) -> bool:
        """``SetContent(content)``: every cell at once, the flow bins included.

        ROOT's takes a ``Double_t*`` of ``fNcells`` values in global-bin order, as
        ``GetIntegral`` hands them back, and copies them over ``fArray`` without
        touching the entries or the sums - which is what the two frequentist
        upper-limit tutorials do to a clone of their histogram.
        """
        values = np.asarray(content, dtype=np.float64).ravel()
        cells = self._xrd._cells()
        if values.size < cells.size:
            raise ValueError(
                f"SetContent takes one value per cell of the histogram, flow bins included, "
                f"which is {cells.size} here, and was given {values.size}")
        cells[:] = values[: len(cells)]
        return True

    def GetBinError(self, *args: Any) -> float:
        """``GetBinError``: the root of the bin's squared weights, or of its content."""
        return self._one_error(self._global(args))

    #: ``TH1::EBinErrorOpt``: errors from the squared weights, or a count's Poisson interval
    #: at one sigma, or at 95%.
    kNormal, kPoisson, kPoisson2 = 0, 1, 2

    def SetBinErrorOption(self, type: int) -> None:
        """``SetBinErrorOption``: how ``GetBinErrorLow`` and ``GetBinErrorUp`` work errors out."""
        self._core()["fBinStatErrOpt"] = int(type)

    def GetBinErrorOption(self) -> int:
        return int(self._core().get("fBinStatErrOpt", 0))

    def _poisson_alpha(self) -> float | None:
        """The Poisson interval's two-sided ``alpha``, or ``None`` where errors are normal.

        A histogram filled with weights other than one has normal errors whatever it is told.
        """
        option = self.GetBinErrorOption()
        core = self._core()
        weighted = self.GetSumw2N() > 0 and core.get("fTsumw") != core.get("fTsumw2")
        if option == self.kNormal or weighted:
            return None
        return 0.05 if option == self.kPoisson2 else 1.0 - 0.682689492

    def _count(self, args: tuple[Any, ...], method: str) -> float | None:
        """The bin's content for a Poisson interval, or ``None`` for one below zero."""
        content = self.GetBinContent(*args)
        if int(content) < 0:
            message("Warning", f"TH1::{method}",
                    "Histogram has negative bin content-force usage to normal errors")  # fmt: skip
            self.SetBinErrorOption(self.kNormal)
            return None
        return content

    def GetBinErrorLow(self, *args: Any) -> float:
        """``GetBinErrorLow``: how far below the content its Poisson interval reaches, if asked."""
        from .maths import gamma_quantile

        alpha = self._poisson_alpha()
        content = None if alpha is None else self._count(args, "GetBinErrorLow")
        if alpha is None or content is None:
            return self.GetBinError(*args)
        n = int(content)
        return 0.0 if n == 0 else content - gamma_quantile(alpha / 2, n, 1.0)

    def GetBinErrorUp(self, *args: Any) -> float:
        """``GetBinErrorUp``: how far above the content its Poisson interval reaches, if asked."""
        from .maths import gamma_quantile_c

        alpha = self._poisson_alpha()
        content = None if alpha is None else self._count(args, "GetBinErrorUp")
        if alpha is None or content is None:
            return self.GetBinError(*args)
        return gamma_quantile_c(alpha / 2, int(content) + 1, 1.0) - content

    def SetBinError(self, *args: Any) -> None:
        """``SetBinError(bin, e)``: squared weights kept from now on, this bin's ``e²``."""
        bin, (error,) = self._split(args, 1)
        squares = self._xrd._ensure_sumw2()
        if 0 <= bin < len(squares):
            squares[bin] = float(error) ** 2

    def SetBinsLength(self, n: int = -1) -> None:
        """``SetBinsLength``: the bins are as many as the axes say, so nothing to do."""

    def GetArray(self) -> np.ndarray[Any, Any]:
        """``GetArray``: the bins themselves, flow included, to read or change in place."""
        cells: np.ndarray[Any, Any] = self._xrd._cells()
        return cells

    def GetAt(self, index: Any) -> Any:
        """``GetAt(index)``: one cell by its place in the array of them, as ``TArray*::At``.

        A histogram is an array of its cells - ``TH1`` derives from ``TArrayD`` - so this is
        the same number ``GetBinContent(index)`` gives, underflow and overflow included, and
        the way a macro reads the cells straight out of ROOT's ``fArray``. The cell keeps its
        storage type: a ``TH1L``'s is a long long, which a double cannot hold whole.
        """
        return self._xrd._cells()[int(index)].item()

    At = GetAt

    def GetSize(self) -> int:
        """``GetSize()``: how many cells the array of them holds, flow included."""
        return len(self._xrd._cells())

    def GetSum(self) -> float:
        """``GetSum()``: every cell added up, as ``TArrayD::GetSum`` - a histogram is an array
        of its cells, so this is not ``Integral()``: the entries below and above the axes'
        ranges are added in.
        """
        return float(np.asarray(self._xrd._cells()).sum())

    def GetSumw2(self) -> np.ndarray[Any, Any]:
        """``GetSumw2``: the squared weights, empty for a histogram not keeping them."""
        squares = self._xrd._sumw2()
        if squares is None:
            squares = np.zeros(0)
        return squares.view(_WeightArray)

    def GetSumw2N(self) -> int:
        return len(self.GetSumw2())

    def Sumw2(self, flag: bool = True) -> None:
        self._xrd.sumw2(bool(flag))

    def Reset(self, option: str = "") -> None:
        """``Reset``: every bin and sum emptied; ``"ICES"`` keeps the contents, as ROOT's does."""
        if "ICE" in str(option).upper():
            self.ResetStats()
            return
        self._xrd.reset()

    def ResetStats(self) -> None:
        """``ResetStats``: the running sums made again from the bins, the entries from all of them.

        See :func:`xrdroot.arithmetic.reset_statistics` for how ROOT 6.40 counts them.
        """
        from ...arithmetic import reset_statistics

        reset_statistics(self._xrd)


def _span(firstbin: int, lastbin: int, count: int) -> tuple[int, int]:
    """The bins of one axis ROOT's two searches walk: from ``firstbin``, one for anything
    below it, to ``lastbin``, the axis's last bin for anything below zero or past it - a
    ``lastbin`` of 0 is not below zero, and leaves no bin to walk at all."""
    low = max(1, int(firstbin))
    high = int(lastbin)
    return low, count if high < 0 or high > count else high


def _checked_axis(axis: int, dimension: int) -> int:
    """Which axis's bins to walk: ROOT assumes x, with its ``Warning``, for an axis of another
    histogram's dimension - ``TH1::FindLastBinAbove`` names ``FindFirstBinAbove`` in its own
    message, as ROOT leaves it, so that text is reproduced rather than corrected."""
    if 1 <= axis <= dimension:
        return axis - 1
    message("Warning", "TH1::FindFirstBinAbove",
            "Invalid axis number : %d, axis x assumed", axis)  # fmt: skip
    return 0


def _flowing(parts: list[int], widths: list[int], axis: int, low: bool) -> bool:
    """Whether the bin ``parts`` is in the under- or overflow of ``axis`` - of an axis the
    histogram lacks, its only bin, 0, is an underflow, as ``GetBinXYZ`` leaves it for ROOT."""
    if axis >= len(widths):
        return low
    return parts[axis] == 0 if low else parts[axis] == widths[axis] - 1
