"""An axis of labels that is filled by label: as many bins as there are labels, in place.

A string filled into a histogram goes into the bin that string names. ``TAxis::FindBin`` gives
a label it has not met the next bin - doubling the axis when there is none left - and
``TTree::Draw`` then cuts the axis down to its labels, with what stood beyond the last of them
in the overflow. The draw here holds its strings back until they are all known, so the axis is
made the size it ends at once, and the histogram stays the one the caller holds.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from .extending import _cell_bins
from .filling import global_bins
from .hist import Axis, Histogram
from .profile import Profile

__all__ = ["fits_labels", "known_labels", "labelled_axis"]


#: ``TAxis::kAlphanumeric`` in ``fBits2``: an axis whose bins are found by their labels.
ALPHANUMERIC = 1


def known_labels(axis: Axis) -> dict[str, int]:
    """The labels of an axis and the place of each, its first bin being 0."""
    return {text: bin - 1 for bin, text in axis.labels.items()}


def fits_labels(histogram: Histogram, index: int, labels: Mapping[str, int]) -> bool:
    """Whether an axis takes these labels: it has all of them, or is not partly labelled.

    ROOT leaves a string out of an axis that names some of its bins and not others, with no
    way to tell where it would go; a profile keeps more than one sum a bin and is not resized.
    """
    known = known_labels(histogram.axes[index])
    if all(text in known for text in labels):
        return True
    return len(known) in (0, histogram.axes[index].nbins) and not isinstance(histogram, Profile)


def labelled_axis(histogram: Histogram, index: int, labels: Mapping[str, int]) -> None:
    """Give axis ``index`` a bin for each label, each as wide as its bins are, in place."""
    old, count = histogram.axes[index], len(labels)
    row = histogram._core[f"f{'XYZ'[index]}axis"]
    if count != old.nbins:
        _resized(histogram, index, count)
    named = {str(bin + 1): label for label, bin in labels.items()}
    row["_labels"], row["fLabels"] = named, _entries(named)
    row["fBits2"] = int(row.get("fBits2", 0)) | ALPHANUMERIC


def _entries(named: Mapping[str, str]) -> list[Any]:
    """``fLabels`` as ROOT keeps it: each a ``TObjString`` whose ``fUniqueID`` is its bin."""
    from .writer import Record

    return [
        Record("TObjString", {"TObject": {"fUniqueID": int(bin), "fBits": 0}, "fString": label})
        for bin, label in named.items()
    ]


def _resized(histogram: Histogram, index: int, count: int) -> None:
    """The axis cut or grown to ``count`` bins; what a bin cut off held is overflow."""
    core, letters = histogram._core, "XYZ"[: len(histogram.axes)]
    bins = _cell_bins(histogram._widths)
    old, held, squares = histogram.axes[index], histogram._cells(), histogram._sumw2()
    kept = min(old.nbins, count)
    bins[index] = np.where(bins[index] <= kept, bins[index], count + 1)
    row = core[f"f{letters[index]}axis"]
    row["fXmax"] = old.low + count * ((old.high - old.low) / old.nbins)
    row["fNbins"], row["fXbins"] = count, np.zeros(0)
    histogram.axes = tuple(Axis(core[f"f{letter}axis"]) for letter in letters)
    histogram._widths = [len(axis) + 2 for axis in histogram.axes]
    target, cells = global_bins(bins, histogram._widths), int(np.prod(histogram._widths))
    core["fNcells"] = cells
    histogram._home[histogram._key] = _moved(held, target, cells)
    if squares is not None:
        core["fSumw2"] = _moved(squares, target, cells)


def _moved(held: Any, target: Any, cells: int) -> Any:
    made = np.zeros(cells, dtype=held.dtype)
    np.add.at(made, target, held)
    return made
