"""A ``TH2Poly`` or a ``TProfile2Poly`` made again from the members a file keeps of it.

The file holds each bin as an object of its own - its polygon, a ``TGraph`` or a
``TMultiGraph``, with its content - and round them an ordinary ``TH2``, whose own contents
are unused but whose name, axes, look and moments are the histogram's. The grid a fill's bin
is looked for in is in the file as well; it is made again rather than read, from the number
of cells the file says it has.
"""

from __future__ import annotations

from typing import Any, TypeVar

import numpy as np

from .core.axes import TAxis
from .core.records import _identity
from .core.wrapping import wrap
from .th2poly import TH2Poly, TProfile2Poly

__all__ = ["poly_from", "profile_from"]

#: The moments a ``TH2`` keeps that a ``TH2Poly`` has too, in the order the engine keeps them.
MOMENTS = ("fTsumw", "fTsumw2", "fTsumwx", "fTsumwx2", "fTsumwy", "fTsumwy2", "fEntries",
           "fTsumwxy")  # fmt: skip
#: What a profile's bin sums up: of the weights, of the values and their squares by weight, and
#: of the squared weights.
PROFILED = ("fSumw", "fSumvw", "fSumwv2", "fSumw2")


#: The histogram being given what a record says, whichever of the two it is.
Held = TypeVar("Held", bound=TH2Poly)


def poly_from(members: Any) -> TH2Poly:
    """The ``TH2Poly`` of a file's members."""
    return _made(TH2Poly(), members, list(members["fBins"]))


def profile_from(members: Any) -> TProfile2Poly:
    """The ``TProfile2Poly`` of a file's members: the bins, then what each has averaged."""
    poly, made = members["TH2Poly"], TProfile2Poly()
    _made(made, poly, [one["TH2PolyBin"] for one in poly["fBins"]])
    regions = [(-number, one) for number, one in enumerate(members["fOverflowBins"], 1)]
    for number, one in [*enumerate(poly["fBins"], 1), *regions]:
        if one["fSumw2"]:  # something was filled here
            made._sums[number] = [float(one[name]) for name in PROFILED]
    made.SetErrorOption(members["fErrorMode"])
    made._xrd_bins.sums[8:] = [float(members["fTsumwz"]), float(members["fTsumwz2"])]
    return made


def _made(made: Held, members: Any, bins: list[Any]) -> Held:
    """A histogram of no bins yet, given all that its record and its bins' say."""
    plane = members["TH2"]
    base = plane["TH1"]
    _identity(made, base["TNamed"]).SetNameTitle(base["TNamed"]["fName"], base["TNamed"]["fTitle"])
    _look(made, base)
    for one in bins:
        made.AddBin(wrap(one["fPoly"]))
    held = made._xrd_bins
    held.contents[:] = [one["fContent"] for one in bins]
    held.overflow[:] = members["fOverflow"]
    held.floating = bool(members["fFloat"])
    held.xrange, held.yrange = _ends(base["fXaxis"]), _ends(base["fYaxis"])
    held.partition(members["fCellX"], members["fCellY"])
    (left, right), (low, high) = held.xrange, held.yrange
    made._xrd_cells = (int(members["fCellX"]), left, right, int(members["fCellY"]), low, high)
    x, y, z = (TAxis._of(base[name], None) for name in ("fXaxis", "fYaxis", "fZaxis"))
    made._axes = (x, y, z)
    held.sums[:8] = [float({**base, **plane}[name]) for name in MOMENTS]
    if len(base["fSumw2"]):
        held.squares = np.array(base["fSumw2"], dtype=float)
    return made


def _ends(axis: Any) -> list[float]:
    """An axis' two ends."""
    return [float(axis["fXmin"]), float(axis["fXmax"])]


def _look(made: Any, base: Any) -> None:
    """The colours, styles and limits the histogram is drawn with."""
    for kind in ("Line", "Fill", "Marker"):
        for name, value in base[f"TAtt{kind}"].items():
            getattr(made, f"Set{name[1:]}")(value)
    made.SetMinimum(base["fMinimum"])
    made.SetMaximum(base["fMaximum"])
    made.SetStats(not made.TestBit(made.kNoStats))
    if len(base["fContour"]):
        made.SetContour(len(base["fContour"]), np.array(base["fContour"]))
