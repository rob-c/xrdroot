"""``TGenerator`` and ``TPythia8``: an event generator's particles as ``TParticle``.

Pythia 8 is a program of its own, in C++, and its authors publish it for Python as
``pythia8mc``; ROOT's ``TPythia8`` is a thin face on the same library, and so is this
one. The two draw the same random numbers, so a seed gives the events it gives ROOT when
both have the same Pythia - 6.40.04's is 8.312. It is asked for when a ``TPythia8`` is
made, and refused with the ``pip install`` that brings it when it is missing.

Pythia writes its banner and its listings itself, on the C library's standard output. What
Python has written before it is therefore flushed first and what it wrote after, or the two
would come out of order wherever the output is not a terminal.
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.collections import TClonesArray, TObjArray
from ..core.objects import TNamed
from .database import TDatabasePDG
from .particle import TParticle

__all__ = ["TGenerator", "TPythia8"]

#: The code of an event's first record, the whole of it, which ROOT leaves out and whose
#: place it takes off every mother's and daughter's.
SYSTEM = 90
#: The states ``TPythia8`` adds to the table: name, three times their charge, title and code.
STATES = (
    ("string", 0, "QCD string", 90),
    ("rho_diff0", 0, "QCD diffr. state", 9900110),
    ("pi_diffr+", 1, "QCD diffr. state", 9900210),
    ("omega_di", 0, "QCD diffr. state", 9900220),
    ("phi_diff", 0, "QCD diffr. state", 9900330),
    ("J/psi_di", 0, "QCD diffr. state", 9900440),
    ("n_diffr0", 0, "QCD diffr. state", 9902110),
    ("p_diffr+", 1, "QCD diffr. state", 9902210),
)


class TGenerator(TNamed):
    """The base of ROOT's event generators: what makes an event, and the particles of it.

    ROOT's own reads the particles out of the Fortran common block ``/HEPEVT/``, which a
    generator with one fills; there is none here, so it is empty, and a generator of a
    macro's own says what its particles are by having an ``ImportParticles``.
    """

    CLASS_TITLE = "Event generator interface"

    def __init__(self, name: str = "", title: str = "") -> None:
        super().__init__(name, title)
        TDatabasePDG.Instance()
        self.fPtCut = 0.0
        self.fShowNeutrons = True
        self.fParticles = TObjArray(10000)

    def GenerateEvent(self) -> None:
        """Makes the next event: nothing, until a generator says how."""

    def ImportParticles(self, *args: Any) -> Any:
        """``ImportParticles(particles, option)`` is how many there are; without an array of
        the caller's, the generator's own array of them."""
        if args and isinstance(args[0], TClonesArray):
            args[0].Clear()
            return 0
        self.fParticles.Clear()
        return self.fParticles

    def GetPrimaries(self, option: str = "") -> Any:
        return self.ImportParticles(option)

    def GetListOfParticles(self) -> Any:
        return self.fParticles

    def GetNumberOfParticles(self) -> int:
        return int(self.fParticles.GetLast()) + 1

    def GetParticle(self, index: int) -> Any:
        """``GetParticle(i)``: one of the generator's own, or nothing past the last of them."""
        held = 0 <= index <= self.fParticles.GetLast()
        return self.fParticles.At(index) if held else None

    def GetParameter(self, name: str) -> float:
        return 0.0

    def SetParameter(self, name: str, value: float) -> None:
        """Nothing, until a generator has parameters."""

    def GetPtCut(self) -> float:
        return self.fPtCut

    def SetPtCut(self, cut: float = 0) -> None:
        self.fPtCut = float(cut)

    def ShowNeutrons(self, show: bool = True) -> None:
        self.fShowNeutrons = bool(show)


def _library() -> Any:
    """``pythia8mc``, or the sentence that says how to have it."""
    try:
        import pythia8mc
    except ImportError:
        raise UnsupportedFeatureError(
            "TPythia8 generates its events with Pythia 8 itself, which is not installed: "
            "pip install pythia8mc, or pip install xrdroot[pythia]"
        ) from None
    return pythia8mc


@contextmanager
def _in_order() -> Iterator[None]:
    """What Pythia writes, between what Python wrote before it and what it writes after."""
    sys.stdout.flush()
    try:
        yield
    finally:
        ctypes.CDLL(None).fflush(None)


def _particle(record: Any, offset: int) -> TParticle:
    """One of Pythia's records of an event as a ``TParticle``."""
    family = (record.mother1(), record.mother2(), record.daughter1(), record.daughter2())
    momentum = (record.px(), record.py(), record.pz(), record.e())
    vertex = (record.xProd(), record.yProd(), record.zProd(), record.tProd())
    return TParticle(record.id(), record.isFinal(), *(number + offset for number in family),
                     *momentum, *vertex)  # fmt: skip


class TPythia8(TGenerator):
    """Pythia 8's events, configured by Pythia's own settings and read as ``TParticle``."""

    CLASS_TITLE = "Interface class of Pythia8"
    _instance: TPythia8 | None = None

    def __init__(self, *args: Any) -> None:
        library = _library()
        super().__init__("TPythia8", "TPythia8")
        words = list(args)
        directory = str(words.pop(0)) if words and isinstance(words[0], str) else ""
        self.fParticles = TClonesArray("TParticle", 50)
        self.fNumberOfParticles = 0
        with _in_order():
            self.fPythia = library.Pythia(directory, bool(words[0]) if words else True)

    @classmethod
    def Instance(cls) -> TPythia8:
        """``TPythia8::Instance()``: the one it makes the first time it is asked."""
        if TPythia8._instance is None:
            TPythia8._instance = cls()
        return TPythia8._instance

    def Pythia8(self) -> Any:
        """The ``Pythia8::Pythia`` itself, as ``pythia8mc`` gives it to Python."""
        return self.fPythia

    # -- what it is to generate -------------------------------------------------

    def ReadString(self, setting: str) -> None:
        with _in_order():
            self.fPythia.readString(str(setting))

    def ReadConfigFile(self, name: str) -> None:
        with _in_order():
            self.fPythia.readFile(str(name))

    def Initialize(self, first: int, second: int, *energies: float) -> bool:
        """``Initialize(idA, idB, eCM)``, or with each beam's own energy in its place."""
        table = TDatabasePDG.Instance()
        for name, charge, title, code in STATES:
            table.AddParticle(name, name, 0, True, 0, charge, title, code)
        settings = self.fPythia.settings
        settings.mode("Beams:idA", int(first))
        settings.mode("Beams:idB", int(second))
        settings.mode("Beams:frameType", len(energies))
        names = ("Beams:eCM",) if len(energies) == 1 else ("Beams:eA", "Beams:eB")
        for name, energy in zip(names, energies, strict=True):
            settings.parm(name, float(energy))
        with _in_order():
            return bool(self.fPythia.init())

    # -- its events -------------------------------------------------------------

    def GenerateEvent(self) -> None:
        with _in_order():
            self.fPythia.next()
        self.fNumberOfParticles = self.fPythia.event.size() - 1
        self.ImportParticles()

    def _records(self) -> tuple[list[Any], int]:
        """The event's records but the one of all of it, and what that takes off each place."""
        event = self.fPythia.event
        records = [event[at] for at in range(event.size())]
        offset = -1 if records and records[0].id() == SYSTEM else 0
        self.fNumberOfParticles = len(records) + offset
        return [record for record in records if record.id() != SYSTEM], offset

    def ImportParticles(self, *args: Any) -> Any:
        """The last event's particles into an array given, ``"All"`` or those that are
        ``"Final"``; or, with none given, all of them into the generator's own, from 1."""
        if args and isinstance(args[0], TClonesArray):
            return self._imported(args[0], *args[1:])
        self.fParticles.Clear()
        kept = self.fNumberOfParticles
        records, offset = self._records()
        self.fNumberOfParticles = kept
        for at, record in enumerate(records, 1):
            self.fParticles.AddAt(_particle(record, offset), at)
        return self.fParticles

    def _imported(self, particles: TClonesArray, option: str = "") -> int:
        particles.Clear()
        records, offset = self._records()
        if option in ("", "Final"):
            records = [record for record in records if record.isFinal()]
        elif option != "All":
            return 0
        for at, record in enumerate(records):
            particles.AddAt(_particle(record, offset), at)
        return len(records)

    def GetN(self) -> int:
        """``GetN()``: how many records the last event has."""
        return self.fNumberOfParticles

    # -- what Pythia prints -----------------------------------------------------

    def ListAll(self) -> None:
        with _in_order():
            self.fPythia.settings.listAll()

    def ListChanged(self) -> None:
        with _in_order():
            self.fPythia.settings.listChanged()

    def Plist(self, code: int) -> None:
        with _in_order():
            self.fPythia.particleData.list(int(code))

    def PlistAll(self) -> None:
        with _in_order():
            self.fPythia.particleData.listAll()

    def PlistChanged(self) -> None:
        with _in_order():
            self.fPythia.particleData.listChanged()

    def PrintStatistics(self) -> None:
        with _in_order():
            self.fPythia.stat()

    def EventListing(self) -> None:
        with _in_order():
            self.fPythia.event.list()
