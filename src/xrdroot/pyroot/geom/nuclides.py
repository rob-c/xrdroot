"""``TGeoElementRN``, its ``TGeoDecayChannel`` s and the ``TGeoBatemanSol`` of a chain of them.

A radionuclide decays by its channels, each a set of the fifteen modes ROOT knows with its
branching ratio, into another of the table's. How much of each there is as time goes by is
Bateman's solution for the chain that leads to it: a sum of exponentials, one for each
nuclide of the chain. :class:`TGeoElemIter` walks every chain from a nuclide whose branching
ratios multiply up to a given limit, and the solutions of those that end at the same nuclide
are added together in it - its ``Ratio()``.
"""

from __future__ import annotations

import math
from typing import Any

from ...random import libm
from ..core.cformat import printf
from ..core.collections import TObjArray
from ..core.objects import TAttFill, TAttLine, TAttMarker, TObject
from ..core.refs import store
from ..core.tmaths import CONSTANTS
from .elements import TGeoElement, element_table
from .iterators import _put

__all__ = ["TGeoBatemanSol", "TGeoDecayChannel", "TGeoElemIter", "TGeoElementRN"]

#: The elements' symbols, the first of them number one.
SYMBOLS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se "
    "Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb "
    "Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm "
    "Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds"
).split()
#: The letter each level above the ground state is named by.
LEVELS = " mnpqrs"
#: Each mode a nuclide decays by - a bit of a channel's number - and what it adds to the
#: nucleons and to the protons; ``None`` for one that leaves no single nuclide behind.
MODES: tuple[tuple[str, tuple[int, int] | None], ...] = (
    ("2BetaMinus", (0, 2)), ("BetaMinus", (0, 1)), ("NeutronEm", (-1, 0)),
    ("ProtonEm", (-1, -1)), ("Alpha", (-4, -2)), ("ECF", None), ("ElecCapt", (0, -1)),
    ("IsoTrans", (0, 0)), ("I", None), ("SpontFiss", None), ("2ProtonEm", (-2, -2)),
    ("2NeutronEm", (-2, 0)), ("2Alpha", (-8, -4)), ("Carbon12", (-12, -6)),
    ("Carbon14", (-14, -6)),
)  # fmt: skip
#: A half-life of nothing, as ROOT divides by it.
INSTANT = 1.0e-30


def _hexadecimal(value: float) -> str:
    """A number as C's ``%a`` writes it: Python's own, without the noughts that end it."""
    mantissa, exponent = value.hex().split("p")
    return f"{mantissa.rstrip('0').rstrip('.') if '.' in mantissa else mantissa}p{exponent}"


def _modes(decay: int) -> list[tuple[str, tuple[int, int] | None]]:
    return [mode for bit, mode in enumerate(MODES) if decay & (1 << bit)]


class TGeoDecayChannel(TObject):
    """``TGeoDecayChannel(decay, diso, branchingRatio, qValue)``: one way a nuclide decays."""

    def __init__(self, decay: int = 0, diso: int = 0, ratio: float = 0.0, q: float = 0.0) -> None:
        super().__init__()
        self._decay, self._diso = int(decay), int(diso)
        self._ratio, self._q = float(ratio), float(q)
        self._parent: TGeoElementRN | None = None
        self._daughter: TGeoElementRN | None = None

    def GetName(self) -> str:
        return "+".join(name for name, _shift in _modes(self._decay)) or "Stable"

    @staticmethod
    def DecayName(decay: int, name: Any) -> None:
        """``DecayName(decay, name)``: the modes of a channel's number, into ``name``."""
        _put(name, TGeoDecayChannel(decay).GetName())

    def Decay(self) -> int:
        return self._decay

    def BranchingRatio(self) -> float:
        """How many in a hundred decay this way."""
        return self._ratio

    def Qvalue(self) -> float:
        return self._q

    def DeltaIso(self) -> int:
        return self._diso

    def Parent(self) -> Any:
        return self._parent

    def Daughter(self) -> Any:
        return self._daughter

    def SetParent(self, parent: Any) -> None:
        self._parent = parent

    def SetDaughter(self, daughter: Any) -> None:
        self._daughter = daughter

    def GetIndex(self) -> int:
        """Which of its parent's channels it is."""
        return int(self._parent.Decays().IndexOf(self)) if self._parent is not None else -1

    def shift(self) -> tuple[int, int, int] | None:
        """What decaying this way adds to ``A``, ``Z`` and the level, if one nuclide is left."""
        shifts = [shift for _name, shift in _modes(self._decay)]
        if None in shifts:
            return None
        known = [shift for shift in shifts if shift is not None]
        return sum(a for a, _z in known), sum(z for _a, z in known), self._diso

    def DecayShift(self, da: Any, dz: Any, di: Any) -> None:
        """``DecayShift``: :meth:`shift` into its arguments, -99 for what leaves no nuclide."""
        for into, value in zip((da, dz, di), self.shift() or (-99, -99, self._diso), strict=True):
            store(into, value)

    def line(self) -> str:
        """Its line of the file ``ExportElementsRN`` writes."""
        return (f"{self.GetName():>50}{self._decay:10d}{self._diso:10d}"
                f"{_hexadecimal(self._ratio):>12}{_hexadecimal(self._q):>12}")  # fmt: skip

    def Print(self, option: str = "") -> None:
        printf("%-20s Diso: %3d BR: %9.3f%% Qval: %g\n", self.GetName(), self._diso, self._ratio,
               self._q)  # fmt: skip


class TGeoElementRN(TGeoElement):
    """``TGeoElementRN(A, Z, iso, level, deltaM, halfLife, JP, natAbun, ...)``: a radionuclide.

    The level and the mass it has over ``A`` units are in MeV and the half-life is in seconds,
    below nothing for one that is stable; the four numbers after its natural abundance are
    its toxicities, breathed in and swallowed, by two reckonings.
    """

    def __init__(self, a: int = 0, z: int = 0, iso: int = 0, level: float = 0.0,
                 excess: float = 0.0, half_life: float = 0.0, spin: str = "",
                 abundance: float = 0.0, *rest: float) -> None:  # fmt: skip
        super().__init__("", spin or "?", z, float(a))
        self._iso, self._level, self._excess = int(iso), float(level), float(excess)
        self._half_life, self._abundance = float(half_life), float(abundance)
        self._toxicity = [float(value) for value in (*rest[:4], *[0.0] * (4 - len(rest[:4])))]
        self._status = int(rest[4]) if len(rest) > 4 else 0
        self._decays: Any = None
        self._ratio: TGeoBatemanSol | None = None
        self._checked = False
        self.MakeName(int(a), int(z), int(iso))
        if a and (abs(self._half_life) < INSTANT or self._half_life < -1):
            self.Warning("ctor", "Element %s has T1/2=%g [s]", self.GetName(), self._half_life)

    def MakeName(self, a: int, z: int, iso: int) -> None:
        """``6-C-014``, and the letter of a level above the ground state."""
        if z == 0 and a == 1:
            self.SetName("neutron")
            return
        symbol = f"{z}-{SYMBOLS[z - 1]}-" if 1 <= z <= len(SYMBOLS) else "??-??-"
        nucleons = f"{a:03d}" if 1 <= a <= 999 else "??"
        self.SetName(symbol + nucleons + (LEVELS[iso] if 0 < iso < len(LEVELS) else ""))

    # -- what it is -------------------------------------------------------------------

    @staticmethod
    def ENDF(a: int, z: int, iso: int) -> int:
        return 10000 * int(z) + 10 * int(a) + int(iso)

    def ENDFCode(self) -> int:
        return self.ENDF(int(self.A()), self.Z(), self._iso)

    def IsRadioNuclide(self) -> bool:
        return True

    def Stable(self) -> bool:
        """Whether it has no way to decay, whatever its half-life."""
        return self._decays is None

    def AtomicNo(self) -> int:
        return self.Z()

    def MassNo(self) -> int:
        return int(self.A())

    def IsoNo(self) -> int:
        return self._iso

    def Level(self) -> float:
        return self._level

    def HalfLife(self) -> float:
        return self._half_life

    def NatAbundance(self) -> float:
        return self._abundance

    def TitleJP(self) -> str:
        return str(self.GetTitle())

    def GetSpecificActivity(self) -> float:
        """Decays a second in a gram of it."""
        if self._half_life <= 0 or self.A() <= 0:
            return 0.0
        return math.log(2.0) * CONSTANTS["Na"] / self._half_life / self.A()

    def rate(self) -> float:
        """Its decay constant: nothing for a stable one."""
        return 0.0 if self.Stable() else math.log(2.0) / (self._half_life or INSTANT)

    def lines(self, first: str = "") -> list[str]:
        """Its line of ROOT's file and one for each decay: its level and mass as ``first``
        formats them, if it does, and every other number in hexadecimal."""
        ahead = [first % value if first else _hexadecimal(value)
                 for value in (self._level, self._excess)]  # fmt: skip
        numbers = [*ahead, _hexadecimal(self._half_life)]
        after = [_hexadecimal(value) for value in (self._abundance, *self._toxicity)]
        whole = f"{self.GetName():>11}{int(self.A()):5d}{self.Z():5d}{self._iso:5d}"
        whole += "".join(f"{text:>10}" for text in numbers) + f"{self.GetTitle():>13}"
        whole += "".join(f"{text:>10}" for text in after)
        decays = list(self._decays or ())
        return [f"{whole}{self._status:5d}{len(decays):5d}", *(one.line() for one in decays)]

    # -- how it decays ------------------------------------------------------------------

    def AddDecay(self, *args: Any) -> None:
        """``AddDecay(channel)``, or ``(decay, diso, branchingRatio, qValue)`` of a new one."""
        channel = args[0] if len(args) == 1 else TGeoDecayChannel(*args)
        if len(args) > 1 and channel.BranchingRatio() < 1e-20:
            self.Warning("AddDecay", "Decay %s of %s has BR=0. Not added.", channel.GetName(),
                    self.GetName())  # fmt: skip
            return
        channel.SetParent(self)
        if self._decays is None:
            self._decays = TObjArray(5)
        self._decays.Add(channel)

    def Decays(self) -> Any:
        return self._decays

    def GetNdecays(self) -> int:
        return 0 if self._decays is None else int(self._decays.GetEntriesFast())

    def DecayResult(self, channel: TGeoDecayChannel) -> int:
        """The ENDF code of what ``channel`` leaves, or 0 when that is no one nuclide."""
        shift = channel.shift()
        if shift is None:
            return 0
        return self.ENDF(int(self.A()) + shift[0], self.Z() + shift[1], self._iso + shift[2])

    def CheckDecays(self) -> bool:
        """Each channel is joined to the nuclide it leaves, and their ratios make a hundred."""
        if self._checked:
            return True
        table, right, total = element_table(), True, 0.0
        if table is None:
            self.Error("CheckDecays", "Element table not present")
            return False
        for channel in self._decays or ():
            total += channel.BranchingRatio()
            left = self.DecayResult(channel)
            if not left:
                continue
            channel.SetDaughter(table.GetElementRN(left))
            if channel.Daughter() is None:
                self.Error("CheckDecays", "Element after decay %s of %s not found in DB",
                      channel.GetName(), self.GetName())  # fmt: skip
                return False
            right = channel.Daughter().CheckDecays()
        if self._decays is not None and abs(total - 100) > 1e-3:
            self.Warning("CheckDecays", "BR for decays of element %s sum-up = %f", self.GetName(),
                         total)  # fmt: skip
            right = False
        self._checked = True
        return right

    # -- how much of it there is, in time -------------------------------------------------

    def Ratio(self) -> Any:
        return self._ratio

    def ResetRatio(self) -> None:
        self._ratio = None

    def AddRatio(self, ratio: TGeoBatemanSol) -> None:
        """One more chain that leads here."""
        if self._ratio is None:
            self._ratio = TGeoBatemanSol(ratio)
        else:
            self._ratio.add(ratio)

    def FillPopulation(self, population: Any, precision: float = 0.001,
                       factor: float = 1.0) -> None:  # fmt: skip
        """Every nuclide its chains reach, into ``population``, each with its ``Ratio()``."""
        walked = TGeoElemIter(self, precision)
        found: Any = self
        solution = TGeoBatemanSol(self)
        while found is not None:
            solution.Normalize(factor)
            found.AddRatio(solution)
            if population.FindObject(found) is None:
                population.Add(found)
            found = walked.Next()
            if found is not None:
                solution = TGeoBatemanSol(walked.GetBranch())

    # -- as text ----------------------------------------------------------------------

    def Print(self, option: str = "") -> None:
        life = f"Hlife={self._half_life:g}[s]" if self._half_life > 0 else "Hlife=INF"
        printf("\n%-12s ENDF=%d; A=%d; Z=%d; Iso=%d; ", self.GetName(), self.ENDFCode(),
               int(self.A()), self.Z(), self._iso)  # fmt: skip
        printf("Level=%g[MeV]; Dmass=%g[MeV]; %s\n", self._level, self._excess, life)
        printf("%13sJ/P=%s; Abund=%g; ", " ", self.GetTitle(), self._abundance)
        printf("Htox=%g; Itox=%g; Stat=%d\n", self._toxicity[0], self._toxicity[1], self._status)
        if self._decays is not None:
            print("Decay modes:")
            for channel in self._decays:
                channel.Print(option)

    @staticmethod
    def from_record(words: list[str]) -> TGeoElementRN:
        """The nuclide a line of ``RadioNuclides.txt`` says, less the decays on those after."""
        a, z, iso = (int(word) for word in words[1:4])
        level, excess, half_life = (float(word) for word in words[4:7])
        rest = [float(word) for word in words[8:14]]
        return TGeoElementRN(a, z, iso, level, excess, half_life, words[7], *rest)


class TGeoElemIter:
    """Every chain from a nuclide down which ``limit`` of it or more goes, one at a time."""

    def __init__(self, top: Any, limit: float = 1.0e-4) -> None:
        self._top = top
        self._at: Any = top
        self._limit, self._ratio = float(limit), 1.0
        self._branch: list[Any] = []

    def Next(self) -> Any:
        """The nuclide at the end of the next chain, or nothing after the last of them."""
        if self._at is None:
            return None
        return self._down(0) or self._up()

    __call__ = Next

    def _down(self, first: int) -> Any:
        """One step down the first channel, from ``first`` on, that enough goes by."""
        for at in range(first, self._at.GetNdecays()):
            channel = self._at.Decays().At(at)
            ratio = 0.01 * self._ratio * channel.BranchingRatio()
            if channel.Daughter() is not None and ratio >= self._limit:
                self._ratio = ratio
                self._branch.append(channel)
                self._at = channel.Daughter()
                return self._at
        return None

    def _up(self) -> Any:
        """Back up to the last nuclide with another way down, and down that."""
        while self._branch:
            channel = self._branch.pop()
            self._ratio /= 0.01 * channel.BranchingRatio()
            self._at = channel.Parent()
            found = self._down(channel.GetIndex() + 1)
            if found is not None:
                return found
        self._at = None
        return None

    def GetBranch(self) -> Any:
        """The channels of the chain, from the top."""
        branch = TObjArray(10)
        for channel in self._branch:
            branch.Add(channel)
        return branch

    def GetTop(self) -> Any:
        return self._top

    def GetElement(self) -> Any:
        return self._at

    def GetLevel(self) -> int:
        return len(self._branch)

    def GetRatio(self) -> float:
        return self._ratio

    def SetLimitRatio(self, limit: float) -> None:
        self._limit = float(limit)

    def Print(self, option: str = "") -> None:
        printf("=== Chain with %g %%\n", 100 * self._ratio)
        for depth, channel in enumerate(self._branch):
            parent = channel.Parent()
            printf("%s%s (%g%% %s) T1/2=%g\n", " " * depth, parent.GetName(),
                   channel.BranchingRatio(), channel.GetName(), parent.HalfLife())  # fmt: skip
        if self._branch:
            print(" " * len(self._branch) + self._branch[-1].Daughter().GetName())


class TGeoBatemanSol(TObject, TAttLine, TAttFill, TAttMarker):
    """``TGeoBatemanSol(nuclide)``, or of a chain's channels: how much there is, in time.

    The amount is of the nuclide at the chain's end, for one of that at its top to begin with.
    """

    def __init__(self, source: Any = None) -> None:
        super().__init__()
        self._terms: list[tuple[float, float]] = []
        self._element: Any = None
        self._top: Any = None
        self._factor, self._range = 1.0, (0.0, 0.0)
        if isinstance(source, TGeoBatemanSol):
            self._copied(source)
        elif isinstance(source, TGeoElementRN):
            self._element = self._top = source
            self._terms = [(1.0, source.rate())]
        elif source is not None and source.GetEntriesFast():
            self._top = source.At(0).Parent()
            self._element = source.At(source.GetEntriesFast() - 1).Daughter()
            self.FindSolution(source)

    def _copied(self, other: TGeoBatemanSol) -> None:
        for name in ("LineColor", "LineStyle", "LineWidth", "FillColor", "FillStyle",
                     "MarkerColor", "MarkerStyle", "MarkerSize"):  # fmt: skip
            getattr(self, f"Set{name}")(getattr(other, f"Get{name}")())
        self._element, self._top, self._terms = other._element, other._top, list(other._terms)
        self._factor, self._range = other._factor, other._range

    def FindSolution(self, chain: Any) -> None:
        """Bateman's solution for a chain of channels.

        Two nuclides of the same half-life, which it has no answer for, are parted by
        a thousandth of their decay constant.
        """
        channels = list(chain)
        self._terms = []
        if not channels:
            return
        if channels[-1].Daughter() is not self._element:
            self.Error("FindSolution", "Last element in the list must be %s\n",
                       self._element.GetName())  # fmt: skip
            return
        rates = [channel.Parent().rate() for channel in channels]
        rates.append(channels[-1].Daughter().rate())
        _parted(rates)
        through = 1.0
        for rate, channel in zip(rates, channels, strict=False):
            through *= rate * (0.01 * channel.BranchingRatio())
        for at, rate in enumerate(rates):
            apart = math.prod(other - rate for other in (*rates[:at], *rates[at + 1 :]))
            if apart == 0.0:
                self.Error("FindSolution", "pdlambda=0 !!!")
                self._terms = []
                return
            self._terms.append((through / apart, rate))
        self.Normalize(self._factor)

    def add(self, other: TGeoBatemanSol) -> None:
        """``operator+=``: another chain that ends at the same nuclide."""
        if other._element is not self._element:
            self.Error("operator+=", "Cannot add 2 solutions for different elements")
            return
        own = [rate for _amount, rate in self._terms]
        for amount, rate in other._terms:
            if rate in own:
                at = own.index(rate)
                self._terms[at] = (self._terms[at][0] + self._factor * amount, rate)
            else:
                self._terms.append((self._factor * amount, rate))

    def __iadd__(self, other: TGeoBatemanSol) -> TGeoBatemanSol:
        self.add(other)
        return self

    def Normalize(self, factor: float) -> None:
        self._terms = [(amount * factor, rate) for amount, rate in self._terms]

    def SetFactor(self, factor: float) -> None:
        self._factor = float(factor)

    def Concentration(self, time: float) -> float:
        total = 0.0
        for amount, rate in self._terms:
            total += amount * float(libm.exp(-rate * time))
        return total

    def GetElement(self) -> Any:
        return self._element

    def GetTopElement(self) -> Any:
        return self._top

    def GetNcoeff(self) -> int:
        return len(self._terms)

    def GetCoeff(self, index: int, amount: Any, rate: Any) -> None:
        store(amount, self._terms[index][0])
        store(rate, self._terms[index][1])

    def SetRange(self, low: float = 0.0, high: float = 0.0) -> None:
        self._range = (float(low), float(high))

    def GetRange(self, low: Any, high: Any) -> None:
        store(low, self._range[0])
        store(high, self._range[1])

    def _formula(self, variable: str, between: str) -> str:
        return between.join(
            f"{amount:g}*exp(-{rate:g}*{variable})" for amount, rate in self._terms
        )

    def Print(self, option: str = "") -> None:
        print(f"N[{self._element.GetName()}]/N[{self._top.GetName()}] = "
              f"{self._formula('t', ' + ')}")  # fmt: skip

    def Draw(self, option: str = "") -> None:
        """``TGeoPainter::DrawBatemanSol``: a ``TF1`` called ``conc`` and the nuclide's name,
        over the range set or else ten times the longest of the chain's lives."""
        from ..core.funcs import TF1

        if not self._terms:
            return
        low, high = self._range
        if high == 0.0:
            rates = [rate for _amount, rate in self._terms]
            slowest = min([rates[0], *(rate for rate in rates if rate > 0)])
            low, high = 0.0, 10.0 / slowest if slowest else math.inf
        name, formula = self._element.GetName(), self._formula("x", "+")
        drawn = TF1(f"conc{name}", formula, low, high)
        drawn.SetTitle(f"{formula};time[s];Concentration_of_{name}")
        drawn.SetMinimum(1.0e-3)
        drawn.SetMaximum(1.25 * max(self.Concentration(low), self.Concentration(high)))
        for attribute in ("LineColor", "LineStyle", "LineWidth", "MarkerColor", "MarkerStyle",
                          "MarkerSize"):  # fmt: skip
            getattr(drawn, f"Set{attribute}")(getattr(self, f"Get{attribute}")())
        drawn.Draw(option)


def _parted(rates: list[float]) -> None:
    """Each rate the same as one before it, made a thousandth more."""
    for at in range(len(rates) - 1):
        for later in range(at + 1, len(rates)):
            if rates[later] == rates[at]:
                rates[later] += 0.001 * rates[later]
