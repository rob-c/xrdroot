"""Reading and filling ROOT histograms whole, as the unfolding classes do bin by bin.

``TUnfold`` writes every number through ``SetBinContent``, which counts an entry each time and
gives up the histogram's running sums. A vector or a matrix is put here in one step, and the
entries counted as if it had not been: they are drawn in the statistics box and written to the
file.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from ...unfold.inversion import Matrix
from ..core.objects import TObject
from ..core.refs import store
from ..core.wrapping import unwrap

__all__ = [
    "add", "assign", "blank", "cells", "count", "errors", "give", "lead", "matrix", "numbers",
    "plane", "put",
]  # fmt: skip


def cells(hist: Any) -> Matrix:
    """Every bin of a histogram, flow included, in ROOT's global order: the histogram's own."""
    found: Matrix = unwrap(hist)._cells()
    return found


def _squares(hist: Any) -> Matrix:
    """The squared errors of :func:`cells`, kept by the histogram from now on."""
    found: Matrix = unwrap(hist)._ensure_sumw2()
    return found


def errors(hist: Any) -> Matrix:
    """The square of each bin's error, whether the histogram keeps them or counts its fills."""
    kept = np.asarray(hist.GetSumw2(), dtype=np.float64)
    return kept.copy() if len(kept) else np.abs(np.asarray(cells(hist), dtype=np.float64))


def plane(hist: Any, values: Matrix) -> Matrix:
    """A two-dimensional histogram's ``values`` as a matrix, its x bins along the columns."""
    return np.asarray(values, dtype=np.float64).reshape(hist.GetNbinsY() + 2, -1)


def matrix(hist: Any) -> Matrix:
    """The inner bins of a covariance histogram, the x bin first."""
    return plane(hist, cells(hist))[1:-1, 1:-1].T.copy()


def count(hist: Any, number: int) -> None:
    """``number`` more calls of ``SetBinContent``."""
    core = hist._core()
    core["fEntries"] = float(core["fEntries"]) + number
    core["fTsumw"] = 0.0


def blank(hist: Any, value: float = 0.0) -> None:
    """Every bin set to ``value``, with no error."""
    into = cells(hist)
    into[:] = value
    _squares(hist)[:] = 0.0
    count(hist, len(into))


def add(hist: Any, bins: Matrix, values: Matrix, squares: Matrix | None = None) -> None:
    """Add ``values`` to global ``bins``, one entry each, and ``squares`` to their errors'."""
    into = cells(hist)
    inside = (bins >= 0) & (bins < len(into))
    np.add.at(into, bins[inside], values[inside])
    if squares is not None:
        np.add.at(_squares(hist), bins[inside], squares[inside])
    count(hist, int((bins >= 0).sum()))


def assign(hist: Any, bins: Matrix, values: Matrix) -> None:
    """Set global ``bins`` to ``values``, one entry each."""
    cells(hist)[bins] = values
    count(hist, len(bins))


def lead(hist: Any, values: Matrix) -> None:
    """Set the histogram's first bins to ``values``, with no error and one entry each."""
    cells(hist)[: len(values)] = values
    _squares(hist)[: len(values)] = 0.0
    count(hist, len(values))


def put(hist: Any, rows: Matrix, columns: Matrix, values: Matrix) -> None:
    """Set the bins at x ``rows`` and y ``columns`` to the elements of ``values`` not zero."""
    into = plane_of(hist)
    at, across = np.nonzero(values)
    into[columns[across], rows[at]] = values[at, across]
    count(hist, len(at))


def plane_of(hist: Any) -> Matrix:
    """A two-dimensional histogram's own bins as a matrix, to be written through."""
    return cells(hist).reshape(hist.GetNbinsY() + 2, -1)


def numbers(bin_map: Any, size: int) -> Matrix:
    """Where each bin goes: an ``Int_t*`` of ``size`` elements, or each to itself for none."""
    if bin_map is None:
        return np.arange(size)
    return np.array([int(bin_map[at]) for at in range(size)], dtype=np.int64)


def give(targets: Sequence[Any], values: Sequence[Any]) -> None:
    """Store each value where C++ passed a pointer to put it, and not where it passed none.

    A script may pass an object of the class where C++ passes a pointer to one, as PyROOT lets
    it: the object then is the one made, as its proxy would be.
    """
    for target, value in zip(targets, values, strict=True):
        if isinstance(target, TObject):
            vars(target).update(vars(value))
        elif target is not None:
            store(target, value)
