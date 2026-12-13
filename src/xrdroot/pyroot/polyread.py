"""A ``TH2Poly`` read back from a file: its bins, what they hold, its axes and its look."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..polybins import PolyBins
from .core.axes import TAxis
from .core.objects import TNamed, attribute_home
from .core.wrapping import wrap
from .th2poly import TH2Poly, _points

__all__ = ["poly_from"]

#: ``PolyBins.sums``' members, in its order, and the base class each is a member of.
SUMS = (
    ("TH1", "fTsumw"), ("TH1", "fTsumw2"), ("TH1", "fTsumwx"), ("TH1", "fTsumwx2"),
    ("TH2", "fTsumwy"), ("TH2", "fTsumwy2"), ("TH1", "fEntries"), ("TH2", "fTsumwxy"),
)  # fmt: skip


def _bins_of(members: dict[str, Any], shapes: dict[int, Any]) -> PolyBins:
    """The bins as they were written, and the graph each of them is put in ``shapes``."""
    flat = members["TH2"]
    base = flat["TH1"]
    across, up = ([base[axis]["fXmin"], base[axis]["fXmax"]] for axis in ("fXaxis", "fYaxis"))
    made = PolyBins(across, up, floating=False)  # the axes are as wide as the bins made them
    for each in members["fBins"]:
        shape = wrap(each["fPoly"])
        shapes[made.add(_points(shape))] = shape
    made.floating = bool(members["fFloat"])
    made.contents = np.array([float(each["fContent"]) for each in members["fBins"]])
    made.overflow = np.array(members["fOverflow"], float)
    kept = {"TH1": base, "TH2": flat}
    made.sums = [float(kept[home][name]) for home, name in SUMS] + [0.0, 0.0]
    squares = np.array(base["fSumw2"], float)
    made.squares = squares if len(squares) else None
    made.partition(int(members["fCellX"]), int(members["fCellY"]))
    return made


def poly_from(members: Any) -> TH2Poly:
    """The ``TH2Poly`` whose record in a file holds ``members``."""
    base = members["TH2"]["TH1"]
    named = base["TNamed"]
    made = TH2Poly(named["fName"], "")
    TNamed.SetTitle(made, named["fTitle"])
    made.SetBit(int(named["fBits"]))
    made._xrd_bins = _bins_of(members, made._xrd_shapes)
    made._xrd_axes = {letter: TAxis._of(base[f"f{letter.upper()}axis"], None) for letter in "xyz"}
    (left, right), (bottom, top) = made._xrd_bins.xrange, made._xrd_bins.yrange
    made._xrd_cells = (int(members["fCellX"]), left, right, int(members["fCellY"]), bottom, top)
    for group in ("TAttLine", "TAttFill", "TAttMarker"):
        attribute_home(made, group).update(base[group])
    made._extremes = [float(base["fMinimum"]), float(base["fMaximum"])]
    made._stats = not made.TestBit(made.kNoStats)
    made._contours = np.array(base["fContour"], float)
    return made
