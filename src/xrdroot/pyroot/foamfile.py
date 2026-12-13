"""A ``TFoam`` in a file: its cells, its histograms and its generator, out of the engine and back.

ROOT streams a foam whole. Its cells are objects that name their parents and daughters by place
in the list, with three ``TRef`` s beside that nothing has used since; the weights of its events
are in three histograms, two of them its weight monitor's, and each edge has two more; and its
generator goes with it, stopped where it was, so that a foam read back makes the event the one
that was written would have made next. The engine keeps all of that in forms of its own, and
this is the translation.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..foam import Cell, Tally
from ..writer import Record
from ..writer import random_record as engine_record
from .core.hists import TH1D
from .core.randoms import TRandom3
from .core.wrapping import unwrap, wrap

__all__ = ["built_members", "random_from", "random_record", "refer", "resume"]

#: A foam's running sums: the member of ROOT's and the engine's name for it.
SUMS = {
    "fNCalls": "n_calls", "fSumWt": "sum_wt", "fSumWt2": "sum_wt2", "fSumOve": "sum_ove",
    "fNevGen": "nev_gen", "fWtMax": "wt_max", "fWtMin": "wt_min", "fMCwt": "mc_wt",
}  # fmt: skip

#: The numbers of a cell: the member of ROOT's and the engine's name for it.
CELL = {
    "fSerial": "serial", "fXdiv": "xdiv", "fBest": "best", "fVolume": "volume",
    "fIntegral": "intg", "fDrive": "driv", "fPrimary": "prim",
}  # fmt: skip

#: A ``TFoamCell`` nothing was made of: ROOT makes as many as were asked for before it starts.
UNUSED = {
    "fStatus": 1, "fParentIdx": -1, "fDaught0Idx": -1, "fDaught1Idx": -1, "fXdiv": 0.0,
    "fBest": 0, "fVolume": 0.0, "fIntegral": 0.0, "fDrive": 0.0, "fPrimary": 0.0,
}  # fmt: skip


def built_members(foam: Any, cells: int) -> dict[str, Any]:
    """What ``Initialize`` and the events since have made of a foam's members.

    ``Initialize`` is what allocates a foam's arrays, which is why they are here and not
    among its settings: ROOT writes one that was never built with each of them null.
    ``fMCresult`` and ``fMCerror`` are, as in ROOT, the root cell's own estimate of the
    integral until a generation says better: ``Initialize`` ends by assigning them both.
    """
    estimate = float(foam.cells[0].intg)
    drawn = [float(value) for value in foam.alpha]
    booked = foam.bookings
    row = {
        "fRNmax": foam.dim + 1, "fCells": _cells_of(foam, cells), "fAlpha": drawn,
        "fRvec": [*drawn, 0.0], "fNoAct": len(foam.active), "fLastCe": len(foam.cells) - 1,
        "fCellsAct": [int(cell.serial) for cell in foam.active],
        "fPrimAcu": [float(share) for share in foam.prim_acu], "fNEffev": booked.effective,
        "fMCvect": [float(value) for value in foam.mc_vect], "fPrime": float(foam.prime),
        "fMCresult": estimate, "fMCerror": estimate, "fMCMonit": _monitor_of(foam.monitor),
        "fHistWt": _histogram(booked.weights()),
        "fHistEdg": [_histogram(tally) for tally in booked.edges()],
        "fHistDbg": [_histogram(tally) for tally in booked.search()],
    }  # fmt: skip
    return row | {member: getattr(foam, name) for member, name in SUMS.items()}


def _cells_of(foam: Any, count: int) -> list[dict[str, Any]]:
    """``fCells``: every cell made, and the ones asked for and not used."""
    made = [_cell_row(foam.dim, cell) for cell in foam.cells]
    left = range(len(made), count)
    return made + [{"fDim": foam.dim, "fSerial": serial, **UNUSED} for serial in left]


def _cell_row(dim: int, cell: Cell) -> dict[str, Any]:
    relations = (cell.parent, cell.dau0, cell.dau1)
    places = [-1 if other is None else other.serial for other in relations]
    row = dict(zip(("fParentIdx", "fDaught0Idx", "fDaught1Idx"), places, strict=True))
    row |= {"fDim": dim, "fStatus": int(cell.active)}
    return row | {member: getattr(cell, name) for member, name in CELL.items()}


def refer(cells: Any, process: int) -> None:
    """Give each cell the three references a file has beside its relations' places: to nothing,
    of the process ``process`` is the index of."""
    for cell in cells:
        for name in ("fParent", "fDaught0", "fDaught1"):
            cell[name] = {"TObject": {"fUniqueID": 0, "fBits": 0}, "pidf": process}


def _monitor_of(monitor: Any) -> Record:
    counted, summed = monitor.histograms()
    return Record("TFoamMaxwt", {
        "fNent": float(counted.entries), "fnBin": monitor.bins, "fwmax": monitor.wmax,
        "fWtHst1": _histogram(counted), "fWtHst2": _histogram(summed),
    })  # fmt: skip


def _histogram(tally: Tally) -> Any:
    """The ``TH1D`` ROOT would have filled. A foam's are in no directory, whose mark - the bit
    ``kMustCleanup`` - every other histogram carries."""
    made = TH1D(tally.name, tally.title, tally.bins, tally.low, tally.high)
    made.SetDirectory(None)
    for at, content in enumerate(tally.contents.tolist()):
        made.SetBinContent(at, content)
    if tally.squares is not None:
        made.Sumw2()
        made.GetSumw2()[:] = tally.squares
    made.PutStats(np.array(tally.sums))
    made.SetEntries(tally.entries)
    plain = unwrap(made)
    plain.members["TH1"]["TNamed"]["fBits"] = 0
    return plain


def random_record(random: Any) -> Any:
    """``fPseRan`` as a file holds it: a ``TRandom3`` and its state, or a null pointer for none
    and for a generator whose state this has no record of."""
    return engine_record(random) if isinstance(random, TRandom3) else None


# -- read back ----------------------------------------------------------------------------


def random_from(row: Any) -> Any:
    """The ``TRandom3`` a foam's record holds, where it was left, or nothing for none."""
    if row is None:
        return None
    made = TRandom3(1)
    made._xrd.set_state({"fMt": row["fMt"], "fCount624": row["fCount624"]})
    made._xrd._seed = row["TRandom"]["fSeed"]
    return made


def resume(foam: Any, row: dict[str, Any]) -> None:
    """Give an engine with the foam's settings the foam a file holds."""
    made = row["fLastCe"] + 1
    foam.resume(_linked(row["fCells"][:made]))
    for member, name in SUMS.items():
        setattr(foam, name, row[member])
    foam.alpha, foam.mc_vect = np.array(row["fAlpha"]), np.array(row["fMCvect"])
    monitor = row["fMCMonit"]
    foam.monitor.hold(_tally(monitor["fWtHst1"]), _tally(monitor["fWtHst2"]))
    foam.bookings.effective = row["fNEffev"]
    edges, search = ([_tally(held) for held in row[name]] for name in ("fHistEdg", "fHistDbg"))
    foam.bookings.hold(_tally(row["fHistWt"]), edges, search)


def _linked(rows: list[Any]) -> list[Cell]:
    """The engine's cells, each with the parent and the daughters its row names by place."""
    cells = [Cell(None, at) for at in range(len(rows))]
    for cell, row in zip(cells, rows, strict=True):
        for member, name in CELL.items():
            setattr(cell, name, row[member])
        cell.active = bool(row["fStatus"])
        places = row["fParentIdx"], row["fDaught0Idx"], row["fDaught1Idx"]
        cell.parent, cell.dau0, cell.dau1 = (None if at < 0 else cells[at] for at in places)
    return cells


def _tally(histogram: Any) -> Tally:
    """What the engine keeps of a histogram, from the ``TH1D`` the file held."""
    held = wrap(histogram)
    axis = held.GetXaxis()
    made = Tally(held.GetName(), held.GetTitle(), held.GetNbinsX(), axis.GetXmin(),
                 axis.GetXmax(), squares=held.GetSumw2N() > 0)  # fmt: skip
    made.contents[:] = [held.GetBinContent(at) for at in range(made.bins + 2)]
    if made.squares is not None:
        made.squares[:] = held.GetSumw2()
    # as they were written: ``GetStats`` would make up the sums of one whose bins were set
    kept = unwrap(held).members["TH1"]
    w0, w1, w2, w3 = (float(kept[name]) for name in ("fTsumw", "fTsumw2", "fTsumwx", "fTsumwx2"))
    made.sums = w0, w1, w2, w3
    made.entries = int(kept["fEntries"])
    return made
