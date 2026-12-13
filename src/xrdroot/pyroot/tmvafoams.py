"""The foams of ``TMVA::MethodPDEFoam`` in a file, as the objects ROOT streams.

A trained foam is kept beside its method's weights, in a ``_foams.root``. Its cells name their
parent and daughters by ``TRef``, so each has a number of the session's process and the file a
``ProcessID`` record; the generator goes with it, where it stopped, and so do the histograms of
the cell explored last. ROOT reads such a file back as its own, and so does the engine.
"""

from __future__ import annotations

from typing import Any

from ..tmva import use_foam_writer
from ..tmva.foam import SEED
from ..winfo import INFOS
from ..writer import ObjString, Record, create, random_record
from .core.objects import TObject
from .core.randoms import TRandom3
from .core.records import HEAP_BITS, process_index, tobject_members
from .core.references import TProcessID
from .tmvafoamlayouts import FOAM_INFOS

#: ``fVolFrac``, which ``PDEFoam`` keeps for old files alone: no option of the method's sets it.
VOLUME_FRACTION = 1.0 / 15.0

__all__ = ["write_foams"]

for _name, _info in FOAM_INFOS.items():
    INFOS.setdefault(_name, _info)

#: The class of each kind of foam, and the member that says which class or target it is of.
KINDS = {
    "discriminant": ("TMVA::PDEFoamDiscriminant", "fClass"),
    "event": ("TMVA::PDEFoamEvent", ""),
    "target": ("TMVA::PDEFoamTarget", "fTarget"),
}


def write_foams(path: str, foams: list[Any]) -> None:
    """``WriteFoamsToFile``: a file of the foams, each under its name."""
    with create(path) as out:
        for foam in foams:
            classname, member = KINDS[foam.density.kind]
            row = {"TMVA::PDEFoam": _members(foam, out), member: foam.number}
            out.write(foam.name, Record(classname, row), title=foam.name)


def _members(foam: Any, out: Any) -> dict[str, Any]:
    """A foam's own members, its arrays as long as it has variables."""
    drawn = [float(value) for value in foam.explored[0][-1]]
    active = int((foam.status[: foam.last + 1] == 1).sum())
    return {
        "fName": foam.name, "fDim": foam.dim, "fNCells": foam.ncells, "fNBin": foam.nbin,
        "fNSampl": foam.samples, "fEvPerBin": foam.per_bin, "fNoAct": active,
        "fLastCe": foam.last, "fCells": _cells(foam, out), "fHistEdg": _edges(foam),
        "fRvec": drawn, "fPseRan": _generator(foam.random), "fAlpha": drawn, "fFoamType": 0,
        "fXmin": foam.xmin.tolist(), "fXmax": foam.xmax.tolist(), "fNElements": 0,
        "fNmin": foam.nmin, "fMaxDepth": foam.max_depth, "fVolFrac": VOLUME_FRACTION,
        "fFillFoamWithOrigWeights": foam.original_weights, "fDTSeparation": 0, "fPeekMax": True,
        "fVariableNames": [ObjString(name) for name in foam.variables],
    }  # fmt: skip


def _generator(random: Any) -> Record:
    """The engine's generator as the ``TRandom3`` it is, where it has got to."""
    made = TRandom3(SEED)
    made._xrd.set_state(random.state)
    return random_record(made)


def _edges(foam: Any) -> list[Any]:
    """The edges' histograms, which are in no directory and so without its mark."""
    made = foam.edges()
    for histogram in made:
        histogram._core["TNamed"]["fBits"] = 0
    return list(made)


def _cells(foam: Any, out: Any) -> list[Record]:
    """Every cell, numbered as ``TRef`` numbers it when its parent or a daughter names it."""
    count = foam.last + 1
    marks = [TObject() for _ in range(count)]
    if count > 1:
        for mark in marks:
            TProcessID.AssignID(mark)
    numbers = [mark.GetUniqueID() for mark in marks]
    process = process_index(None, out)
    return [
        Record("TMVA::PDEFoamCell", _cell(foam, at, numbers, process, _marked(mark, out)))
        for at, mark in enumerate(marks)
    ]


def _marked(mark: Any, out: Any) -> dict[str, int]:
    """A cell's ``TObject``, without the bits that say where in memory it was."""
    found = tobject_members(mark, out)
    return found | {"fBits": found["fBits"] & ~HEAP_BITS}


def _cell(foam: Any, at: int, numbers: list[int], process: int, mark: Any) -> dict[str, Any]:
    links = {"fParent": foam.parent[at], "fDaught0": foam.dau0[at], "fDaught1": foam.dau1[at]}
    row: dict[str, Any] = {
        name: {"TObject": {"fUniqueID": numbers[to] if to >= 0 else 0, "fBits": 0}, "pidf": process}
        for name, to in links.items()
    }
    return row | {
        "TObject": mark, "fDim": foam.dim, "fSerial": at, "fStatus": int(foam.status[at]),
        "fXdiv": float(foam.xdiv[at]), "fBest": int(foam.best[at]), "fVolume": foam.volume(at),
        "fIntegral": float(foam.intg[at]), "fDrive": float(foam.driv[at]),
        "fElement": _element(foam.elements[at]),
    }  # fmt: skip


def _element(held: Any) -> Record | None:
    """What a cell holds, a vector of two numbers, or nothing where no event ever fell in it."""
    if not held.any():
        return None
    return Record("TVectorT<double>", {"fNrows": 2, "fRowLwb": 0, "fElements": held.tolist()})


use_foam_writer(write_foams)
