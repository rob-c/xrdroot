"""A ``TH2Poly`` or a ``TProfile2Poly`` read back from a file: its bins, what they hold, its
axes and its look.

The file holds each bin as an object of its own - its polygon, a ``TGraph`` or a
``TMultiGraph``, with its content - and round them an ordinary ``TH2``, whose own contents are
unused but whose name, axes, look and moments are the histogram's. The grid a fill's bin is
looked for in is in the file too; it is made again, from the number of cells the file gives.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .core.axes import TAxis
from .core.objects import TNamed, attribute_home
from .core.wrapping import wrap
from .th2poly import TH2Poly, TProfile2Poly

__all__ = ["poly_from", "profile_from"]

#: ``PolyBins.sums``' members, in its order, and the base class each is a member of.
SUMS = (
    ("TH1", "fTsumw"), ("TH1", "fTsumw2"), ("TH1", "fTsumwx"), ("TH1", "fTsumwx2"),
    ("TH2", "fTsumwy"), ("TH2", "fTsumwy2"), ("TH1", "fEntries"), ("TH2", "fTsumwxy"),
)  # fmt: skip
#: What a profile's bin sums up: of the weights, of the values and their squares by weight, and
#: of the squared weights.
PROFILED = ("fSumw", "fSumvw", "fSumwv2", "fSumw2")


def poly_from(members: Any) -> TH2Poly:
    """The ``TH2Poly`` whose record in a file holds ``members``."""
    made: TH2Poly = _made(TH2Poly, members, members["fBins"])
    return made


def profile_from(members: Any) -> TProfile2Poly:
    """The ``TProfile2Poly`` of a file's members: the bins, then what each has averaged."""
    poly = members["TH2Poly"]
    made: TProfile2Poly = _made(TProfile2Poly, poly, [one["TH2PolyBin"] for one in poly["fBins"]])
    regions = [(-number, one) for number, one in enumerate(members["fOverflowBins"], 1)]
    for number, one in [*enumerate(poly["fBins"], 1), *regions]:
        if one["fSumw2"]:  # something was filled here
            made._sums[number] = [float(one[name]) for name in PROFILED]
    made.SetErrorOption(members["fErrorMode"])
    made._xrd_bins.sums[8:] = [float(members["fTsumwz"]), float(members["fTsumwz2"])]
    return made


def _made(kind: Any, members: Any, bins: Any) -> Any:
    """The histogram of one or the other ``kind``, all but what only a profile keeps."""
    base = members["TH2"]["TH1"]
    named = base["TNamed"]
    made = kind(named["fName"], "")
    TNamed.SetTitle(made, named["fTitle"])
    made.SetBit(int(named["fBits"]))
    _binned(made, members, bins)
    made._xrd_axes = {letter: TAxis._of(base[f"f{letter.upper()}axis"], None) for letter in "xyz"}
    for group in ("TAttLine", "TAttFill", "TAttMarker"):
        attribute_home(made, group).update(base[group])
    made._extremes = [float(base["fMinimum"]), float(base["fMaximum"])]
    made._stats = not made.TestBit(made.kNoStats)
    made._contours = np.array(base["fContour"], float)
    return made


def _binned(made: TH2Poly, members: Any, bins: Any) -> None:
    """The bins as they were written, what they and the regions round them hold, and the grid
    a fill's bin is looked for in."""
    flat = members["TH2"]
    base, held = flat["TH1"], made._xrd_bins
    for one in bins:
        made.AddBin(wrap(one["fPoly"]))
    held.contents = np.array([float(one["fContent"]) for one in bins])
    held.overflow = np.array(members["fOverflow"], float)
    held.floating = bool(members["fFloat"])
    # Whatever the bins made of the axes as they were added, the file has where they end.
    held.xrange, held.yrange = (
        [float(base[axis]["fXmin"]), float(base[axis]["fXmax"])] for axis in ("fXaxis", "fYaxis")
    )
    kept = {"TH1": base, "TH2": flat}
    held.sums = [float(kept[home][name]) for home, name in SUMS] + [0.0, 0.0]
    squares = np.array(base["fSumw2"], float)
    held.squares = squares if len(squares) else None
    cells = int(members["fCellX"]), int(members["fCellY"])
    held.partition(*cells)
    made._xrd_cells = (cells[0], *held.xrange, cells[1], *held.yrange)  # type: ignore[assignment]
