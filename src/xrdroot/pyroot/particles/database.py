"""The PDG's particle table: ``TDatabasePDG``, ``TParticlePDG`` and ``TDecayChannel``.

ROOT 6.40.04's own ``etc/pdg_table.txt``, turned once into the tab-separated
:data:`TABLE` beside this module - its header says how - so that answering what a pion
weighs needs no installation of ROOT. What ROOT's parser keeps of a row is what is
kept: the name, the code, the mass and width in GeV, the charge in units of |e|/3, the
particle class, the tracking code and the decay channels, the antiparticle's channels
being the charge conjugate of its own, as ``TDatabasePDG::ReadPDGTable`` makes them.
What it drops of a row - the spin, the isospin, the flavour - is dropped here too, so
``Spin()`` and ``I3()`` answer zero for every particle, as they do in ROOT.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from importlib.resources import files
from typing import Any

from ..core.cformat import printf
from ..core.messages import Warning
from ..core.objects import TNamed, TObject

__all__ = ["TDecayChannel", "TParticlePDG", "TDatabasePDG"]

#: ROOT's ``pdg_table.txt``, tab-separated and read once - see the file's own header.
TABLE = files(__package__).joinpath("pdg_table.tsv")

#: ``kHbar`` in GeV s, which turns a width into a lifetime as ``TParticlePDG`` does.
HBAR = 6.58211889e-25


#: One decay channel as the table states it: PYTHIA's matrix-element code, the branching
#: ratio and the daughters' codes.
CHANNEL = tuple[int, float, list[int]]


def _rows() -> Iterator[list[str]]:
    """The table's rows, comments and blank lines aside."""
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            yield line.split("\t")


def _appended(current: list[CHANNEL] | None, row: list[str]) -> list[CHANNEL] | None:
    """The channel list a ``decay`` row is added to - or nothing, where the row before it was
    a particle the table could not add, whose decay lines therefore belong to no particle."""
    if current is None:
        return None
    current.append((int(row[1]), float(row[2]), [int(code) for code in row[3].split(",")]))
    return current


class TDecayChannel(TObject):
    """One decay channel of a particle: its branches' branching ratio and their PDG codes."""

    def __init__(
        self,
        number: int = 0,
        matrix_element_code: int = 0,
        branching_ratio: float = 1.0,
        daughters: Sequence[int] = (),
    ) -> None:
        super().__init__()
        self.fNumber = int(number)
        self.fMatrixElementCode = int(matrix_element_code)
        self.fBranchingRatio = float(branching_ratio)
        self.fDaughters = [int(code) for code in daughters]

    def Number(self) -> int:
        return self.fNumber

    def MatrixElementCode(self) -> int:
        return self.fMatrixElementCode

    def BranchingRatio(self) -> float:
        return self.fBranchingRatio

    def NDaughters(self) -> int:
        return len(self.fDaughters)

    def DaughterPdgCode(self, i: int) -> int:
        return self.fDaughters[i]


class TParticlePDG(TNamed):
    """What a particle with a PDG code *is*: its mass, width, charge and decay channels."""

    def __init__(
        self,
        name: Any = "",
        title: Any = "",
        mass: float = 0.0,
        stable: bool = False,
        width: float = 0.0,
        charge: float = 0.0,
        particle_class: str = "",
        pdg_code: int = 0,
        anti: int = 0,
        tracking_code: int = 0,
    ) -> None:
        super().__init__(name, title)
        self.fPdgCode = int(pdg_code)
        self.fMass = float(mass)
        self.fCharge = float(charge)
        self.fWidth = float(width)
        self.fLifetime = HBAR / self.fWidth if self.fWidth != 0.0 else 0.0
        self.fStable = 1 if stable else 0
        self.fParticleClass = str(particle_class)
        self.fTrackingCode = int(tracking_code)
        # ROOT's parser fills none of these from the table, and neither does this.
        self.fParity = 0
        self.fSpin = 0.0
        self.fIsospin = 0.0
        self.fI3 = 0.0
        self.fStrangeness = 0
        self.fCharm = 0
        self.fBeauty = 0
        self.fTop = 0
        self.fY = 0
        self.fX = 0
        #: The decay channels, made on the first one added.
        self.fDecayList: list[TDecayChannel] | None = None
        #: ``fAntiParticle``: this particle when it is its own antiparticle, else the other.
        self.fAntiParticle: TParticlePDG | None = self if anti else None

    # -- what it is -----------------------------------------------------------

    def PdgCode(self) -> int:
        return self.fPdgCode

    def Mass(self) -> float:
        return self.fMass

    def Charge(self) -> float:
        return self.fCharge

    def Lifetime(self) -> float:
        return self.fLifetime

    def Width(self) -> float:
        return self.fWidth

    def Parity(self) -> int:
        return self.fParity

    def Spin(self) -> float:
        return self.fSpin

    def Isospin(self) -> float:
        return self.fIsospin

    def I3(self) -> float:
        return self.fI3

    def Strangeness(self) -> int:
        return self.fStrangeness

    def Charm(self) -> int:
        return self.fCharm

    def Beauty(self) -> int:
        return self.fBeauty

    def Top(self) -> int:
        return self.fTop

    def X(self) -> int:
        return self.fX

    def Y(self) -> int:
        return self.fY

    def Stable(self) -> int:
        return self.fStable

    def IsStable(self) -> bool:
        """``IsStable``: the boolean a script asks for where C++ has ``Stable()``."""
        return bool(self.fStable)

    def ParticleClass(self) -> str:
        return self.fParticleClass

    def TrackingCode(self) -> int:
        return self.fTrackingCode

    def AntiParticle(self) -> TParticlePDG | None:
        return self.fAntiParticle

    def SetAntiParticle(self, other: TParticlePDG | None) -> None:
        self.fAntiParticle = other

    # -- what it decays into --------------------------------------------------

    def DecayList(self) -> list[TDecayChannel] | None:
        return self.fDecayList

    def NDecayChannels(self) -> int:
        return 0 if self.fDecayList is None else len(self.fDecayList)

    def DecayChannel(self, i: int) -> TDecayChannel | None:
        if self.fDecayList is None:
            return None
        return self.fDecayList[i]

    def AddDecayChannel(
        self, matrix_element_code: int, branching_ratio: float, daughters: Sequence[int]
    ) -> int:
        """Add one channel, as ``AddDecayChannel(type, br, ndau, codes)`` does; 0 as ROOT does."""
        if self.fDecayList is None:
            self.fDecayList = []
        self.fDecayList.append(
            TDecayChannel(
                len(self.fDecayList), matrix_element_code, branching_ratio, daughters
            )
        )
        return 0

    def PrintDecayChannel(self, channel: TDecayChannel, option: str = "") -> None:
        if "banner" in option:
            printf(" Channel Code BranchingRatio Nd  ")
            printf(" ...................Daughters.................... \n")
        if "data" in option:
            db = TDatabasePDG.Instance()
            printf("%7i %5i %12.5e %5i  ", channel.Number(), channel.MatrixElementCode(),
                   channel.BranchingRatio(), channel.NDaughters())  # fmt: skip
            for i in range(channel.NDaughters()):
                code = channel.DaughterPdgCode(i)
                daughter = db.GetParticle(code)
                # A daughter the table has not got is ROOT's null pointer, which it would
                # follow and crash on; the code's particle answers the XXX for it here.
                name = "XXX" if daughter is None else daughter.GetName()
                print(f" {name:>15s}({code:8d})", end="")
            print()

    def Print(self, option: str = "") -> None:
        printf("%-20s  %6d\t", self.GetName(), self.fPdgCode)
        if not self.fStable:
            printf(
                "Mass:%9.4f Width (GeV):%11.4e\tCharge: %5.1f\n",
                self.fMass,
                self.fWidth,
                self.fCharge,
            )
        else:
            printf("Mass:%9.4f Width (GeV): Stable\tCharge: %5.1f\n", self.fMass, self.fCharge)
        if self.fDecayList:
            self.PrintDecayChannel(self.fDecayList[0], "banner")
            for channel in self.fDecayList:
                self.PrintDecayChannel(channel, "data")


class TDatabasePDG(TNamed):
    """The PDG's particle table: ``Instance()``, then ``GetParticle(code or name)``."""

    #: The one table, made by the first ``Instance()`` as ROOT's singleton is.
    _instance: TDatabasePDG | None = None

    def __init__(self, name: Any = "PDGDB", title: Any = "The PDG particle data base") -> None:
        super().__init__(name, title)
        #: ``fParticleList``: every particle, in the table's own order, once it is read.
        self.fParticleList: list[TParticlePDG] | None = None
        self._by_code: dict[int, TParticlePDG] = {}
        self._by_name: dict[str, TParticlePDG] = {}
        if TDatabasePDG._instance is None:
            TDatabasePDG._instance = self

    @staticmethod
    def Instance() -> TDatabasePDG:
        """``TDatabasePDG::Instance()``: the one table, made if it is not there yet."""
        if TDatabasePDG._instance is None:
            TDatabasePDG()
        made = TDatabasePDG._instance
        assert made is not None  # the constructor above sets it
        return made

    def _read(self) -> None:
        """Read :data:`TABLE` once, as ``ReadPDGTable`` reads ROOT's own file."""
        if self.fParticleList is not None:
            return
        self.fParticleList = []
        waiting: list[tuple[TParticlePDG, list[CHANNEL]]] = []
        current: list[CHANNEL] | None = None
        for row in _rows():
            if row[0] == "decay":
                current = _appended(current, row)
                continue
            particle = self._row(row)
            current = [] if particle is not None else None
            if particle is not None and current is not None:
                waiting.append((particle, current))
        for particle, channels in waiting:
            for code, ratio, daughters in channels:
                particle.AddDecayChannel(code, ratio, daughters)
        self._conjugate()

    def _row(self, row: list[str]) -> TParticlePDG | None:
        """One particle of the table, added - or, for a particle whose code is negative, the
        antiparticle an earlier row already defined, made on its own row as ROOT makes it.

        The channel list this row's decay lines go into is the one this returns beside it, so
        it is the same object the caller keeps.
        """
        name, code, anti = row[0], int(row[1]), int(row[2])
        if code < 0:
            return self.AddAntiParticle(name, code)
        particle = self.AddParticle(
            name, name, float(row[5]), float(row[6]) <= 1e-10, float(row[6]), float(row[4]),
            row[3], code, anti, int(row[7]),
        )  # fmt: skip
        return particle

    def _conjugate(self) -> None:
        """Give every antiparticle its particle's decay channels, each daughter charge
        conjugated, as ``ReadPDGTable`` does once the whole table is in."""
        assert self.fParticleList is not None
        for particle in self.fParticleList:
            if particle.PdgCode() < 0:
                self._conjugated_channels(particle)

    def _conjugated_channels(self, antiparticle: TParticlePDG) -> None:
        """One antiparticle's channels, and the two records' pointers to each other, where the
        table has both: a code whose particle the table never wrote gets neither."""
        own = self._by_code.get(-antiparticle.PdgCode())
        if own is None:
            return
        for channel in own.DecayList() or ():
            antiparticle.AddDecayChannel(
                channel.MatrixElementCode(),
                channel.BranchingRatio(),
                [self._conjugated(channel, i) for i in range(channel.NDaughters())],
            )
        antiparticle.SetAntiParticle(own)
        own.SetAntiParticle(antiparticle)

    def _conjugated(self, channel: TDecayChannel, i: int) -> int:
        """One daughter's code under charge conjugation: negated where it has an antiparticle
        of its own, as ``ReadPDGTable`` conserves CPT."""
        code = channel.DaughterPdgCode(i)
        daughter = self._by_code.get(code)
        return -code if daughter is not None and daughter.AntiParticle() else code

    def ParticleList(self) -> list[TParticlePDG]:
        self._read()
        assert self.fParticleList is not None
        return self.fParticleList

    def GetParticle(self, which: Any) -> TParticlePDG | None:
        """``GetParticle(code)`` or ``GetParticle(name)``: the particle, or ``None``."""
        self._read()
        if isinstance(which, str):
            return self._by_name.get(str(which))
        return self._by_code.get(int(which))

    def AddParticle(
        self,
        name: str,
        title: str,
        mass: float,
        stable: bool,
        decay_width: float,
        charge: float,
        particle_class: str,
        pdg_code: int,
        anti: int = -1,
        tracking_code: int = 0,
    ) -> TParticlePDG | None:
        """Add a particle; ``None``, as ROOT's null pointer, when its code is already known."""
        self._read()
        if self.GetParticle(pdg_code) is not None:
            Warning(
                "TDatabasePDG::AddParticle", "Particle with PDGcode=%d already defined", pdg_code
            )
            return None
        if pdg_code < 0 and stable:
            # ROOT-6889: the table marks an antiparticle stable whatever its particle is.
            own = self._by_code.get(-pdg_code)
            stable = bool(own.Stable()) if own is not None else stable
        particle = TParticlePDG(
            name, title, mass, stable, decay_width, charge, particle_class, pdg_code, anti,
            tracking_code,
        )  # fmt: skip
        assert self.fParticleList is not None
        self.fParticleList.append(particle)
        self._by_code[pdg_code] = particle
        self._by_name.setdefault(str(name), particle)
        return particle

    def AddAntiParticle(self, name: str, pdg_code: int) -> TParticlePDG | None:
        """The antiparticle of the particle whose code is ``-pdg_code``, as the table names it."""
        if self.GetParticle(pdg_code) is not None:
            Warning("TDatabasePDG::AddAntiParticle", "Can't redefine parameters")
            return None
        own = self.GetParticle(abs(int(pdg_code)))
        if own is None:
            Warning(
                "TDatabasePDG::AddAntiParticle", "Particle with pdg code %d not known",
                abs(int(pdg_code)),
            )
            return None
        return self.AddParticle(
            name, name, own.Mass(), True, own.Width(), -own.Charge(), own.ParticleClass(),
            int(pdg_code), 1, own.TrackingCode(),
        )  # fmt: skip

    def Print(self, option: str = "") -> None:
        for particle in self.ParticleList():
            particle.Print(option)
