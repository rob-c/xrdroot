"""A histogram's statistics and extremes, as ``TH1`` gives them - axis ranges honoured.

The running sums a histogram keeps are xrdroot's, which are ROOT's; but
once an axis has a range set (``SetRangeUser``), ROOT works the mean and
the spread out again from the bins in that range, and so does this. The
extremes - ``GetMaximum``, ``GetMaximumBin`` - look only at the bins drawn,
as ROOT's do, unless ``SetMaximum`` fixed them.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .refs import store

__all__: list[str] = []

#: ``FLT_MAX``, what ``GetMaximum`` and ``GetMinimum`` start from.
FLT_MAX = 3.40282346638528859811704183484516925440e38
#: What ``fMaximum`` and ``fMinimum`` hold when never set.
UNSET = -1111.0


class Stats:
    """``GetMean``, ``GetStdDev``, ``Integral``, ``GetMaximum`` and the rest."""

    _xrd: Any
    _core: Any
    _contents: Any
    _widths: Any
    GetXaxis: Any
    GetYaxis: Any
    GetZaxis: Any
    SetBit: Any
    ResetBit: Any

    def _axes(self) -> list[Any]:
        getters = (self.GetXaxis, self.GetYaxis, self.GetZaxis)[: len(self._xrd.axes)]
        return [get() for get in getters]

    def _displayed(self) -> np.ndarray[Any, Any]:
        """The global bins in every axis's displayed range, x fastest."""
        ranges = [np.arange(axis.GetFirst(), axis.GetLast() + 1) for axis in self._axes()]
        grids = np.meshgrid(*ranges, indexing="ij")
        found = np.zeros(grids[0].shape, dtype=np.int64)
        for grid, width in zip(reversed(grids), reversed(self._widths()), strict=False):
            found = found * width + grid
        return found.ravel(order="F")

    # -- counts and sums ---------------------------------------------------------------------

    def GetEntries(self) -> float:
        return float(self._core()["fEntries"])

    def SetEntries(self, n: float) -> None:
        self._core()["fEntries"] = float(n)

    def GetEffectiveEntries(self) -> float:
        """``GetEffectiveEntries``: the total weight squared over the sum of squared errors - of
        the bins in range, once an axis has one, as ROOT's ``GetStats`` then counts them."""
        return float(self._xrd.effective_entries)

    def IsEmpty(self) -> bool:
        """``TH1::IsEmpty``: nothing was filled - no running sum, no entry, no bin content.

        ROOT asks all three, because a histogram whose bins were set by hand can have
        neither of the first two and still hold something.
        """
        home = self._xrd._moment_homes().get("fTsumw", {})
        if float(home.get("fTsumw", 0.0)) != 0 or self.GetEntries() != 0:
            return False
        return not bool(np.any(self._xrd._bins))

    def GetSumOfWeights(self) -> float:
        """``GetSumOfWeights``: every bin on the axes, flow left out, range or no range."""
        return float(np.sum(self._xrd.values().astype(np.float64)))

    def _bin_ranges(self, args: tuple[Any, ...]) -> tuple[list[int], list[int], bool]:
        """The first and last bin per axis an ``Integral`` call names, and whether ``"width"``."""
        width = any(isinstance(arg, str) and "width" in arg.lower() for arg in args)
        numbers = [int(arg) for arg in args if not isinstance(arg, str)]
        lows = [axis.GetFirst() for axis in self._axes()]
        highs = [axis.GetLast() for axis in self._axes()]
        for at in range(min(len(numbers) // 2, len(lows))):
            lows[at], highs[at] = numbers[2 * at], numbers[2 * at + 1]
        return lows, highs, width

    def Integral(self, *args: Any) -> float:
        """``Integral([binx1, binx2[, biny1, biny2]][, "width"])``: the range drawn by default."""
        lows, highs, width = self._bin_ranges(args)
        return float(self._xrd.integral(lows, highs, width))

    def IntegralAndError(self, *args: Any) -> float:
        """``IntegralAndError(binx1, binx2, [...,] error[, option])``: the error into ``error``."""
        at = next(i for i, arg in enumerate(args) if not isinstance(arg, (int, float, np.integer)))
        lows, highs, width = self._bin_ranges(args[:at] + args[at + 1 :])
        store(args[at], float(self._xrd.integral_error(lows, highs, width)))
        return float(self._xrd.integral(lows, highs, width))

    # -- moments --------------------------------------------------------------------------

    def GetMean(self, axis: int = 1) -> float:
        """``GetMean(axis)``: 1, 2, 3 for x, y, z; 11, 12, 13 for the error on each."""
        if axis > 10:
            return self.GetMeanError(axis - 10)
        return float(self._xrd.mean(axis - 1))

    def GetMeanError(self, axis: int = 1) -> float:
        return float(self._xrd.mean_error(axis - 1))

    def GetStdDev(self, axis: int = 1) -> float:
        if axis > 10:
            return self.GetStdDevError(axis - 10)
        return float(self._xrd.std(axis - 1))

    def GetStdDevError(self, axis: int = 1) -> float:
        return float(self._xrd.std_error(axis - 1))

    GetRMS = GetStdDev
    GetRMSError = GetStdDevError

    def GetSkewness(self, axis: int = 1) -> float:
        return float(self._xrd.skewness_error() if axis > 10 else self._xrd.skewness(axis - 1))

    def GetKurtosis(self, axis: int = 1) -> float:
        return float(self._xrd.kurtosis_error() if axis > 10 else self._xrd.kurtosis(axis - 1))

    def _two_axes(self, asked: str, axis1: int, axis2: int) -> bool:
        """Whether both are axes of this histogram, with ROOT's word where one is not."""
        ndim = len(self._xrd.axes)
        if 1 <= axis1 <= ndim and 1 <= axis2 <= ndim:
            return True
        from .messages import message

        message("Error", f"{self._xrd.classname}::{asked}", "Wrong parameters")
        return False

    def GetCovariance(self, axis1: int = 1, axis2: int = 2) -> float:
        """``GetCovariance``: how two axes vary together, from what ``GetStats`` answers."""
        if not self._two_axes("GetCovariance", axis1, axis2):
            return 0.0
        return float(self._xrd.covariance(axis1 - 1, axis2 - 1))

    def GetCorrelationFactor(self, axis1: int = 1, axis2: int = 2) -> float:
        if not self._two_axes("GetCorrelationFactor", axis1, axis2):
            return 0.0
        return float(self._xrd.correlation(axis1 - 1, axis2 - 1))

    # -- contours -------------------------------------------------------------------------

    def SetContour(self, nlevels: int, levels: Any = None) -> None:
        """``SetContour(n, levels)``: the levels ``CONT`` draws - those given, a user's, or
        ``n`` evenly from the lowest content up to below the highest."""
        self.ResetBit(1 << 10)
        if int(nlevels) <= 0:
            self._core()["fContour"] = np.zeros(0)
            return
        if levels is not None:
            self.SetBit(1 << 10)
            chosen = [float(levels[i]) for i in range(int(nlevels))]
        else:
            low, high = self._levelled()
            step = (high - low) / int(nlevels)
            chosen = [low + step * i for i in range(int(nlevels))]
        self._core()["fContour"] = np.asarray(chosen, dtype=np.float64)

    def _levelled(self) -> tuple[float, float]:
        """The range levels are cut from: the contents', made a fiftieth wide when they are all
        one value - and on a pad with a logarithmic z scale its logarithms, or if it has none
        nothing."""
        from ..graphics import gPad

        low, high = self.GetMinimum(), self.GetMaximum()
        if low == high:
            low, high = low - 0.01 * abs(low), high + 0.01 * abs(high)
        if not gPad or not gPad.GetLogz():
            return low, high
        if high <= 0:
            return 0.0, 0.0
        return math.log10(low if low > 0 else 0.001 * high), math.log10(high)

    def GetContour(self, levels: Any = None) -> int:
        found = self._core().get("fContour")
        count = 0 if found is None else len(found)
        for i in range(count if levels is not None else 0):
            levels[i] = float(found[i])
        return count

    def GetContourLevel(self, level: int) -> float:
        found = self._core().get("fContour")
        return float(found[level]) if found is not None and 0 <= level < len(found) else 0.0

    # -- extremes -------------------------------------------------------------------------

    def SetMaximum(self, maximum: float = UNSET) -> None:
        self._core()["fMaximum"] = float(maximum)

    def SetMinimum(self, minimum: float = UNSET) -> None:
        self._core()["fMinimum"] = float(minimum)

    def GetMaximumStored(self) -> float:
        return float(self._core()["fMaximum"])

    def GetMinimumStored(self) -> float:
        return float(self._core()["fMinimum"])

    def GetMaximum(self, maxval: float = FLT_MAX) -> float:
        """``GetMaximum``: what ``SetMaximum`` said, else the largest bin drawn below ``maxval``."""
        if self.GetMaximumStored() != UNSET:
            return self.GetMaximumStored()
        values = self._contents()[self._displayed()].astype(np.float64)
        chosen = values[values < maxval]
        return float(max(np.max(chosen), -FLT_MAX)) if len(chosen) else -FLT_MAX

    def GetMinimum(self, minval: float = -FLT_MAX) -> float:
        if self.GetMinimumStored() != UNSET:
            return self.GetMinimumStored()
        values = self._contents()[self._displayed()].astype(np.float64)
        chosen = values[values > minval]
        return float(min(np.min(chosen), FLT_MAX)) if len(chosen) else FLT_MAX

    def GetMaximumBin(self, *refs: Any) -> int:
        """``GetMaximumBin``: the global bin of the first largest bin drawn."""
        bins = self._displayed()
        found = int(bins[int(np.argmax(self._contents()[bins]))])
        return self._located(found, refs)

    def GetMinimumBin(self, *refs: Any) -> int:
        bins = self._displayed()
        found = int(bins[int(np.argmin(self._contents()[bins]))])
        return self._located(found, refs)

    def _located(self, found: int, refs: tuple[Any, ...]) -> int:
        if refs:
            self.GetBinXYZ(found, *refs)  # type: ignore[attr-defined]
        return found

    # -- the x axis, from the histogram -----------------------------------------------------

    def GetBinCenter(self, bin: int) -> float:
        return float(self.GetXaxis().GetBinCenter(bin))

    def GetBinLowEdge(self, bin: int) -> float:
        return float(self.GetXaxis().GetBinLowEdge(bin))

    def GetBinUpEdge(self, bin: int) -> float:
        """``GetBinUpEdge``: the axis' own edge, so the underflow and overflow cells answer with
        the edge a bin's width past each end rather than with infinity."""
        return float(self.GetXaxis().GetBinUpEdge(bin))

    def GetBinWidth(self, bin: int) -> float:
        return float(self.GetXaxis().GetBinWidth(bin))

    def FindBin(self, x: Any, y: float = 0.0, z: float = 0.0) -> int:
        """``FindBin(x[, y[, z]])``: the global bin, flow counted."""
        found = [axis.FindBin(value) for axis, value in zip(self._axes(), (x, y, z), strict=False)]
        return self.GetBin(*found)  # type: ignore[attr-defined,no-any-return]

    FindFixBin = FindBin

    def Interpolate(self, x: float, *rest: float) -> float:
        """``Interpolate``: linear between the nearest bin centres, along each axis.

        A ``TH2`` refuses a point off its axes, as ROOT's does with an error
        and 0; a ``TH3`` holds the edge bins' contents flat out to anywhere.
        """
        ndim = len(self._xrd.axes)
        if ndim == 1:
            return float(self._xrd.interpolate(x))
        from ...moments import interpolate_grid

        point = (float(x), *(float(value) for value in rest[: ndim - 1]))
        if ndim == 2 and not all(
                1 <= axis.FindFixBin(value) <= axis.GetNbins()
                for axis, value in zip(self._axes(), point, strict=False)):
            from .messages import message

            message("Error", f"{self._xrd.classname}::Interpolate",
                    "Cannot interpolate outside histogram domain.")
            return 0.0
        return interpolate_grid(self._xrd, point)
