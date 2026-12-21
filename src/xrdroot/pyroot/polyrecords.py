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

from ..hist import Histogram
from .core.axes import TAxis
from .core.objects import TNamed, attribute_home
from .core.wrapping import unwrap, wrap
from .th2poly import TH2Poly, TH2PolyBin, TProfile2Poly, TProfile2PolyBin

__all__ = [
    "poly_from",
    "poly_members",
    "polybin_from",
    "polybin_members",
    "profile_from",
    "profile_members",
    "profilebin_from",
    "profilebin_members",
]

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


def polybin_members(obj: TH2PolyBin, tobject: dict[str, int]) -> dict[str, Any]:
    """Streamer record members for a :class:`TH2PolyBin`."""
    has_box = 0 < obj._at <= len(obj._in._xrd_bins.boxes)
    poly = unwrap(obj.GetPolygon()) if has_box else None
    box = obj._in._xrd_bins.boxes[obj._at - 1] if has_box else (0.0, 0.0, 0.0, 0.0)
    return {
        "TObject": tobject,
        "fChanged": False,
        "fNumber": int(obj._number),
        "fPoly": poly,
        "fArea": float(obj.GetArea()) if has_box else 0.0,
        "fContent": float(obj.GetContent()) if has_box else 0.0,
        "fXmin": float(box[0]),
        "fYmin": float(box[2]),
        "fXmax": float(box[1]),
        "fYmax": float(box[3]),
    }


def profilebin_members(obj: TProfile2PolyBin, tobject: dict[str, int]) -> dict[str, Any]:
    """Streamer record members for a :class:`TProfile2PolyBin`."""
    return {
        "TH2PolyBin": polybin_members(obj, tobject),
        "fSumw": float(obj._sumw),
        "fSumvw": float(obj._sumvw),
        "fSumw2": float(obj._sumw2),
        "fSumwv2": float(obj._sumwv2),
        "fAverage": float(obj._average),
        "fError": float(obj._error),
        "fErrorMode": int(obj._error_mode),
    }


def _th2_base(poly: TH2Poly, tobject: dict[str, int]) -> dict[str, Any]:
    """Build the embedded ``TH2`` base record for a :class:`TH2Poly`."""
    xr, yr = poly._xrd_bins.xrange, poly._xrd_bins.yrange
    frame = Histogram.book(poly.GetName(), (1, xr[0], xr[1]), (1, yr[0], yr[1]),
                           title=poly.GetTitle())
    core = frame._core
    core["TNamed"]["fBits"] = tobject["fBits"]
    core["TNamed"]["fUniqueID"] = tobject["fUniqueID"]
    for group in ("TAttLine", "TAttFill", "TAttMarker"):
        core[group].update(attribute_home(poly, group))
    for letter in "xyz":
        if letter in poly._xrd_axes:
            core[f"f{letter.upper()}axis"].update(poly._xrd_axes[letter]._row)
    core["fMinimum"], core["fMaximum"] = float(poly._extremes[0]), float(poly._extremes[1])
    core["fContour"] = poly._contours.copy()
    if poly._xrd_bins.squares is not None:
        core["fSumw2"] = poly._xrd_bins.squares.copy()
    sums = poly._xrd_bins.sums
    core.update(zip(("fTsumw", "fTsumw2", "fTsumwx", "fTsumwx2"), sums, strict=False),
                fEntries=sums[6])
    th2: dict[str, Any] = frame.members["TH2"]
    th2.update(fTsumwy=sums[4], fTsumwy2=sums[5], fTsumwxy=sums[7])
    return th2


def _poly_bins_records(poly: TH2Poly, tobject: dict[str, int],
                       profiled: bool) -> list[Any]:
    """Pack a ``TH2Poly`` or ``TProfile2Poly``'s bins into ``Record`` entries."""
    from ..writer import Record

    records: list[Any] = []
    for idx in range(1, poly.GetNumberOfBins() + 1):
        bin_obj = TH2PolyBin._of(poly, idx)
        base = polybin_members(bin_obj, tobject)
        if profiled and isinstance(poly, TProfile2Poly):
            sums = poly._sums.get(idx, [0.0, 0.0, 0.0, 0.0])
            row = {
                "TH2PolyBin": base,
                "fSumw": sums[0], "fSumvw": sums[1], "fSumw2": sums[3], "fSumwv2": sums[2],
                "fAverage": poly.GetBinContent(idx), "fError": poly.GetBinError(idx),
                "fErrorMode": int(poly._error_mode),
            }
            records.append(Record("TProfile2PolyBin", row))
        else:
            records.append(Record("TH2PolyBin", base))
    return records


def poly_members(obj: TH2Poly, tobject: dict[str, int], *,
                 profiled: bool = False) -> dict[str, Any]:
    """Streamer record members for a :class:`TH2Poly`."""
    from ..writer import BookedList

    nx, ny = int(obj._xrd_cells[0]), int(obj._xrd_cells[3])
    ncells = nx * ny
    xr, yr = obj._xrd_bins.xrange, obj._xrd_bins.yrange
    return {
        "TH2": _th2_base(obj, tobject),
        "fOverflow": np.asarray(obj._xrd_bins.overflow, dtype=np.float64),
        "fCellX": nx,
        "fCellY": ny,
        "fNCells": ncells,
        "fCells": None,
        "fStepX": (xr[1] - xr[0]) / nx if nx else 0.0,
        "fStepY": (yr[1] - yr[0]) / ny if ny else 0.0,
        "fIsEmpty": np.ones(ncells, dtype=np.bool_),
        "fCompletelyInside": np.zeros(ncells, dtype=np.bool_),
        "fFloat": bool(obj._xrd_bins.floating),
        "fBins": BookedList(_poly_bins_records(obj, tobject, profiled)),
    }


def _overflow_bin(poly: TProfile2Poly, region: int, tobject: dict[str, int]) -> dict[str, Any]:
    """One overflow ``TProfile2PolyBin`` member dict for ``region`` in ``1..9``."""
    sums = poly._sums.get(-region, [0.0, 0.0, 0.0, 0.0])
    return {
        "TH2PolyBin": {
            "TObject": tobject, "fChanged": False, "fNumber": -region, "fPoly": None,
            "fArea": 0.0, "fContent": float(poly._xrd_bins.overflow[region - 1]),
            "fXmin": 0.0, "fYmin": 0.0, "fXmax": 0.0, "fYmax": 0.0,
        },
        "fSumw": sums[0], "fSumvw": sums[1], "fSumw2": sums[3], "fSumwv2": sums[2],
        "fAverage": poly.GetBinContent(-region), "fError": poly.GetBinError(-region),
        "fErrorMode": int(poly._error_mode),
    }


def profile_members(obj: TProfile2Poly, tobject: dict[str, int]) -> dict[str, Any]:
    """Streamer record members for a :class:`TProfile2Poly`."""
    sums = obj._xrd_bins.sums
    return {
        "TH2Poly": poly_members(obj, tobject, profiled=True),
        "fOverflowBins": [_overflow_bin(obj, r, tobject) for r in range(1, 10)],
        "fErrorMode": int(obj._error_mode),
        "fTsumwz": float(sums[8]) if len(sums) > 8 else 0.0,
        "fTsumwz2": float(sums[9]) if len(sums) > 9 else 0.0,
    }


def polybin_from(members: dict[str, Any]) -> TH2PolyBin:
    """Reconstruct a standalone :class:`TH2PolyBin` from its streamer record."""
    poly = wrap(members["fPoly"]) if members.get("fPoly") is not None else None
    made = TH2PolyBin(poly, int(members.get("fNumber", 0)))
    if poly is not None:
        made.SetContent(float(members.get("fContent", 0.0)))
    return made


def profilebin_from(members: dict[str, Any]) -> TProfile2PolyBin:
    """Reconstruct a standalone :class:`TProfile2PolyBin` from its streamer record."""
    base = members.get("TH2PolyBin") or {}
    poly = wrap(base["fPoly"]) if base.get("fPoly") is not None else None
    made = TProfile2PolyBin(poly, int(base.get("fNumber", 0)))
    if poly is not None:
        made.SetContent(float(base.get("fContent", 0.0)))
    made._sumw = float(members.get("fSumw", 0.0))
    made._sumvw = float(members.get("fSumvw", 0.0))
    made._sumw2 = float(members.get("fSumw2", 0.0))
    made._sumwv2 = float(members.get("fSumwv2", 0.0))
    made._average = float(members.get("fAverage", 0.0))
    made._error = float(members.get("fError", 0.0))
    made._error_mode = int(members.get("fErrorMode", 0))
    return made
