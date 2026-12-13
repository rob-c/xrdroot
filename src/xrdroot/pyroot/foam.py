"""``TFoam`` and ``TFoamIntegrand``: ROOT's FOAM, over the engine of :mod:`xrdroot.foam`.

The engine builds ROOT's foam and makes ROOT's events, draw for draw; what is added here is
what makes it ROOT's *class*. A macro hands it a ``TRandom3`` of this namespace, whose engine
generator is what the foam draws from. ROOT's getters fill references - ``GetIntegMC(MCresult,
MCerror)`` - so each one puts its answers where it is told as well as handing them back. The
banners ``Initialize`` and ``Finalize`` print leave ``cout`` at eight significant digits, as
ROOT's leave it, which is why ``foam_kanwa.C`` prints its events with eight. And the foam
answers what a directory asks before writing it, as a ``TObject`` that is no ``TNamed``
does: its class for a name, its class's title, and its members.
"""

from __future__ import annotations

import typing as _typing

import numpy as np

from ..cppstd.streams import cout
from ..foam import TFoam as _Engine
from ..foam import TFoamIntegrand
from ..writer import typed_members
from .core.messages import message
from .core.records import MEMBERS, process_index
from .core.refs import store
from .core.wrapping import register_members, unwrap
from .foamfile import built_members, random_from, random_record, refer, resume

__all__ = ["TFoam", "TFoamIntegrand"]

#: ``TObject::GetTitle`` where a class sets no title of its own: its ``ClassDef``'s comment,
#: which is what ``TFile::ls`` prints beside a foam's key.
TITLE = "General purpose self-adapting Monte Carlo event generator"

#: ``fVersion`` and ``fDate``, which ``TFoam``'s constructor sets and its banner prints.
VERSION = "1.02M"
DATE = "  Release date:  2005.04.10"

#: The precision ``TFoam``'s banners leave ``cout`` at. Each number in one is written through
#: ``std::setprecision(8)``, and a precision is a setting of the stream: it stays.
BANNER_PRECISION = 8

#: ``gHigh`` and ``gVlow`` in ``TFoam.cxx``: where the smallest and largest weight start.
HIGH = 1.0e150
VLOW = -1.0e150


class _Drawn:
    """A generator only ROOT's names reach - a script's own ``TRandom`` - as the engine reads one.

    The engine asks for ``rndm(n)``; a class that overrides ``Rndm`` in Python has no engine
    generator beneath it to hand over, so each number is asked of ``Rndm`` in turn, which is
    what ROOT's ``RndmArray`` does for such a class.
    """

    def __init__(self, random: _typing.Any) -> None:
        self._random = random

    def rndm(self, n: int | None = None) -> _typing.Any:
        if n is None:
            return float(self._random.Rndm())
        return np.array([float(self._random.Rndm()) for _ in range(int(n))])


def _generator(random: _typing.Any) -> _typing.Any:
    """What the foam draws from: the engine generator a ``TRandom`` of this namespace wraps."""
    found = unwrap(random)
    return found if hasattr(found, "rndm") else _Drawn(found)


def _answer(values: tuple[float, ...], into: tuple[_typing.Any, ...]) -> tuple[float, ...]:
    """``values`` put where ROOT's references say, and handed back as Python wants them."""
    for target, value in zip(into, values, strict=False):
        store(target, value)
    return values


class TFoam(_Engine):
    """``TFoam``: the self-adapting cellular Monte-Carlo event generator.

    ``SetkDim``, ``SetnCells`` and the other settings, ``SetRho`` or ``SetRhoInt`` for the
    density over the unit hypercube, ``SetPseRan``, ``Initialize``, then ``MakeEvent`` with
    ``GetMCvect`` and ``GetMCwt``, and ``Finalize``, ``GetIntegMC`` and ``GetWtParams`` for
    what the generation amounted to. With ROOT's ``TRandom3`` in the same state the cells, the
    events and the reports are ROOT's.
    """

    classname = "TFoam"

    def GetName(self) -> str:
        """``TObject::GetName``: a foam keeps the name it was made with in ``fName`` and is
        no ``TNamed``, so what it answers - and the key ``Write()`` makes - is its class."""
        return self.classname

    def GetTitle(self) -> str:
        """``TObject::GetTitle``: no title of its own either, so its class's is given."""
        return TITLE

    def GetVersion(self) -> str:
        """``fVersion``, which ``foam_demo.C`` prints before it builds anything."""
        return VERSION

    def GetTotDim(self) -> int:
        """``fDim``: how many dimensions the foam samples."""
        return int(self._dim)

    def SetPseRan(self, random: _typing.Any) -> None:
        """The generator the foam draws from, read through to its engine."""
        self._pse_ran = random
        super().SetPseRan(_generator(random))

    def GetPseRan(self) -> _typing.Any:
        """``fPseRan``: the generator as the script handed it over, or nothing yet."""
        return getattr(self, "_pse_ran", None)

    def SetRho(self, rho: _typing.Any) -> None:
        """``SetRho``: the density the foam is of - and ROOT's error for none, changing nothing."""
        if rho is None:
            message("Error", "TFoam::SetRho", "Bad function \n")
            return
        super().SetRho(rho)

    def GetRho(self) -> _typing.Any:
        """``fRho``: the density the foam is of."""
        return self._integrand

    def Initialize(self, random: _typing.Any = None, integrand: _typing.Any = None) -> None:
        """``Initialize``: build the foam, and leave ``cout`` as ROOT's banner leaves it."""
        if random is not None:
            self._pse_ran = random
        super().Initialize(None if random is None else _generator(random), integrand)
        self._after_banner()

    def MCgenerate(self, into: _typing.Any = None) -> float:
        """``MCgenerate(MCvect)``: ``MakeEvent``, ``GetMCvect`` and ``GetMCwt`` in one."""
        self.MakeEvent()
        self.GetMCvect(into)
        return self.GetMCwt()

    def LinkCells(self) -> None:
        """``LinkCells``: nothing, in ROOT as here - it is kept for the macros that call it."""

    def _after_banner(self) -> None:
        if self._chat > 0:
            cout.precision(BANNER_PRECISION)

    def GetMCwt(self, *into: _typing.Any) -> float:
        """``GetMCwt()``, and ``GetMCwt(mcwt)`` by reference."""
        return _answer((super().GetMCwt(),), into)[0]

    def GetPrimary(self, *into: _typing.Any) -> float:
        """``GetPrimary()``, and ``GetPrimary(prime)`` by reference."""
        return _answer((super().GetPrimary(),), into)[0]

    def GetIntegMC(self, *into: _typing.Any) -> tuple[float, float]:
        """``GetIntegMC(mcResult, mcError)``: the Monte-Carlo integral and its error."""
        result, error = _answer(super().GetIntegMC(), into)
        return result, error

    def GetIntNorm(self, *into: _typing.Any) -> tuple[float, float]:
        """``GetIntNorm(IntNorm, Errel)``: what to normalise the events to, and its error."""
        norm, error = _answer(super().GetIntNorm(), into)
        return norm, error

    def Finalize(self, *into: _typing.Any) -> tuple[float, float]:
        """``Finalize(IntNorm, Errel)``: ROOT's closing report, and the normalisation."""
        norm, error = _answer(super().Finalize(), into)
        self._after_banner()
        return norm, error

    def GetWtParams(self, eps: float | None = None, *into: _typing.Any) -> tuple[float, ...]:
        """``GetWtParams(eps, aveWt, wtMax, sigma)``: the weights' mean, limit and spread."""
        return _answer(super().GetWtParams(eps), into)

    @property
    def members(self) -> dict[str, _typing.Any]:
        """The data members ROOT's ``TFoam`` streams, as the foam stands now.

        The cells, the weight monitor, the histograms and the generator are objects of their
        own, made here of what the engine kept, as a file holds them.
        """
        foam = self._foam
        row: dict[str, _typing.Any] = {
            "fName": self._name, "fVersion": VERSION, "fDate": DATE,
            "fDim": self._dim, "fNCells": self._cells, "fRNmax": 0,
            "fOptDrive": self._opt_drive, "fChat": self._chat, "fOptRej": self._opt_rej,
            "fNBin": self._n_bin, "fNSampl": self._n_sampl, "fEvPerBin": self._ev_per_bin,
            "fLastCe": -1, "fMaxWtRej": self._max_wt_rej, "fWtMax": VLOW, "fWtMin": HIGH,
            "fPseRan": random_record(getattr(self, "_pse_ran", None)),
        }  # fmt: skip
        if foam is not None:
            row.update(built_members(foam, self._cells))
        return row

    @classmethod
    def _from_members(cls, row: dict[str, _typing.Any]) -> TFoam:
        """The foam a file holds: its settings, and - if it was built - its cells, its sums and
        its generator where it stopped. The density is no part of it: ``SetRho`` gives it one."""
        made = cls(row["fName"])
        for setting, name in SETTINGS.items():
            setattr(made, setting, row[name])
        random = random_from(row["fPseRan"])
        if random is not None:
            made.SetPseRan(random)
        if row["fCells"]:
            made._foam = made._engine(_no_density)
            resume(made._foam, row)
        return made

    def Write(self, name: _typing.Any = "") -> int:
        """``Write``: ROOT puts the foam in the open file, through ``gDirectory``."""
        from .core.directories import gDirectory

        return int(gDirectory.WriteObject(self, str(name) or self.GetName()))


def _no_density(points: _typing.Any) -> _typing.Any:
    """What a foam read from a file evaluates until it is told its density."""
    raise ValueError(
        "A TFoam read from a file has no density, which ROOT does not write; give it one with "
        "SetRho before it makes an event."
    )


def _recorded(foam: TFoam, writer: _typing.Any) -> dict[str, _typing.Any]:
    """A foam's members as ``writer``'s file holds them, whose cells' references - to nothing,
    since a cell names its relations by place - still say which process of the file they are of."""
    row = foam.members
    refer(row.get("fCells", ()), process_index(None, writer))
    return typed_members("TFoam", row)


MEMBERS["TFoam"] = _recorded
register_members("TFoam", TFoam._from_members)

#: Where each setting of a foam is kept, and the member of ROOT's that holds it.
SETTINGS = {
    "_dim": "fDim", "_cells": "fNCells", "_n_sampl": "fNSampl", "_n_bin": "fNBin",
    "_ev_per_bin": "fEvPerBin", "_opt_drive": "fOptDrive", "_opt_rej": "fOptRej",
    "_max_wt_rej": "fMaxWtRej", "_chat": "fChat",
}  # fmt: skip
