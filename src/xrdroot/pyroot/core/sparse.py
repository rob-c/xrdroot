"""``THnSparseD``: a histogram that stores only the bins it was given.

A dense n-dimensional histogram spends its memory on the empty corner of a high-dimensional
space; ROOT's sparse one keeps a map from the tuple of bin indices to the content and builds the
dense array only when something asks for a projection. This is that map, with ROOT's names.
"""

from __future__ import annotations

from typing import Any

import numpy as np

__all__ = ["THnSparseD"]


class THnSparseD:
    """ROOT's sparse histogram: bins by coordinate tuple, dense only on projection."""

    ClassName = "THnSparseD"

    def __init__(self, name: str = "", title: str = "", ndims: int = 1,
                 nbins: Any = 100, low: Any = 0.0, high: Any = 1.0) -> None:
        #: The ``TNamed`` half a ROOT histogram carries.
        self.fName, self.fTitle = name, title
        self._ndims = ndims
        #: One bin count per axis, widened from a scalar as ROOT's constructor is.
        self._nbins = tuple([nbins] * ndims) if isinstance(nbins, int) else tuple(nbins)
        #: One ``(low, high)`` per axis, so a coordinate knows which bin it belongs to.
        self._ranges = [(float(low), float(high))] * ndims
        #: ``bin tuple -> content``: the whole of the storage.
        self._bins: dict[tuple[int, ...], float] = {}

    def SetAxisRange(self, low: float, high: float, axis: int = 0) -> None:
        """Set one axis' range, so ``Fill`` knows how wide a bin is."""
        ranges = list(self._ranges)
        ranges[axis] = (float(low), float(high))
        self._ranges = ranges

    def GetNbins(self, axis: int = 0) -> int:
        """The bin count of one axis."""
        return self._nbins[axis]

    def GetNdim(self) -> int:
        """How many axes this histogram has."""
        return self._ndims

    def _bin_of(self, axis: int, value: float) -> int:
        """Which bin ``value`` falls in on ``axis``; 0 and ``nbins + 1`` are under and overflow."""
        low, high = self._ranges[axis]
        bins = self._nbins[axis]
        index = int((value - low) / (high - low) * bins) + 1
        return min(max(index, 0), bins + 1)

    def _key(self, coord: Any) -> tuple[int, ...]:
        """The tuple of axes for one set of coordinates, rejected when the width is wrong."""
        values = tuple(coord if isinstance(coord, (list, tuple)) else (coord,))
        if len(values) != self._ndims:
            raise ValueError(
                f"THnSparseD of {self._ndims} axes was given {len(values)} coordinates"
            )
        return tuple(self._bin_of(axis, float(v)) for axis, v in enumerate(values))

    def Fill(self, coord: Any, w: float = 1.0) -> None:
        """Add weight ``w`` at the bin the coordinates name."""
        key = self._key(coord)
        self._bins[key] = self._bins.get(key, 0.0) + w

    def GetBinContent(self, coord: Any) -> float:
        """The content of one bin, 0 when nothing was filled there."""
        return self._bins.get(tuple(int(v) for v in np.atleast_1d(coord)), 0.0)

    def SetBinContent(self, coord: Any, value: float) -> None:
        """Set one bin's content, creating it if the bin is new."""
        self._bins[tuple(int(v) for v in np.atleast_1d(coord))] = float(value)

    def GetEntries(self) -> float:
        """The total weight filled, as ``GetEntries`` answers for a sparse histogram."""
        return float(sum(self._bins.values()))

    def GetNbinsFilled(self) -> int:
        """How many bins hold content."""
        return len(self._bins)

    def Projection(self, *axes: int) -> np.ndarray:
        """A dense array over ``axes``, summed over every other axis."""
        chosen = axes or tuple(range(self._ndims))
        shape = tuple(self._nbins[axis] + 2 for axis in chosen)
        dense = np.zeros(shape)
        for key, content in self._bins.items():
            pick = tuple(key[axis] for axis in chosen)
            dense[pick] += content
        return dense
