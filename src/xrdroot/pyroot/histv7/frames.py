"""``RDataFrame::Hist``: an ``RHist`` booked on a frame, filled from its columns when first read.

The forms are ROOT's: ``Hist(nNormalBins, {low, high}, column[, weight])``,
``Hist(axes, columns[, weight])`` and ``Hist(hist, columns[, weight])`` for
an ``RHist`` made already. The columns are booked with ``Take``, so the
histogram fills in the frame's one event loop with everything else booked.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .hist import RHist, RHistEngine
from .stats import RWeight

__all__ = ["BookedHist", "book"]


class BookedHist:
    """What ``Hist`` gives back: the histogram, filled the first time it is asked for."""

    def __init__(self, hist: RHist | RHistEngine, taken: list[Any], weight: Any) -> None:
        self._hist, self._taken, self._weight = hist, taken, weight
        self._filled = False

    def GetValue(self) -> RHist | RHistEngine:
        if not self._filled:
            columns = [np.asarray(result.GetValue(), dtype=np.float64) for result in self._taken]
            weights = (None if self._weight is None else
                       np.asarray(self._weight.GetValue(), dtype=np.float64))  # fmt: skip
            for at, values in enumerate(zip(*columns, strict=False)):
                extra = () if weights is None else (RWeight(float(weights[at])),)
                self._hist.Fill(*values, *extra)
            self._filled = True
        return self._hist

    #: What C++'s ``GetPtr()`` points at, and ``*booked`` is: the histogram, filled.
    GetPtr = GetValue
    GetSharedPtr = GetValue
    #: ``*booked`` reads ``value``, as the translator reads through a cell.
    _cint_cell = True

    @property
    def value(self) -> RHist | RHistEngine:
        return self.GetValue()

    def IsReady(self) -> bool:
        return self._filled

    def booked(self) -> list[Any]:
        """The frame's results this is filled from: what ``RunGraphs`` runs for it."""
        return [*self._taken, *([] if self._weight is None else [self._weight])]

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.GetValue(), name)


def _made(args: tuple[Any, ...], kinds: Any) -> tuple[RHist | RHistEngine, list[str], str | None]:
    """Choose the bin content type when booking from axes, or keep an existing histogram."""
    from . import Experimental

    given = args[0]
    axes: tuple[Any, ...]
    if isinstance(given, (int, np.integer)):
        axes = (int(given), args[1])
        names = args[2:]
    else:
        axes = (given,)
        names = args[1:]
    columns = [str(name) for name in ([names[0]] if isinstance(names[0], str) else names[0])]
    weight = str(names[1]) if len(names) > 1 else None
    if isinstance(given, (RHist, RHistEngine)):
        return given, columns, weight
    content = kinds[0] if isinstance(kinds, tuple) else kinds
    if content is None:
        content = "double" if weight is None else "RBinWithError"
    return Experimental.RHist[content](*axes), columns, weight


def book(frame: Any, args: tuple[Any, ...], kinds: Any = None) -> BookedHist:
    """Reject a dimension mismatch before any action has been booked on the frame."""
    hist, columns, weight = _made(args, kinds)
    dimensions = hist.GetNDimensions()
    if dimensions != len(columns):
        raise ValueError(f"Wrong number of columns for the specified number of histogram axes: "
                         f"expected {dimensions}, got {len(columns)}")  # fmt: skip
    taken = [frame.Take(name) for name in columns]
    return BookedHist(hist, taken, None if weight is None else frame.Take(weight))

