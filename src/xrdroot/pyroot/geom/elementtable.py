"""``TGeoElementTable``: the elements, and the radionuclides, a geometry is made of.

The 113 elements - a vacuum, and hydrogen to the hundred and twelfth - are there from the start.
The 3,000 and more radionuclides are in ``radionuclides.txt.gz``, ROOT 6.40.04's own
``etc/RadioNuclides.txt``, and are read when the first of them is asked for.
"""

from __future__ import annotations

import gzip
from importlib import resources
from pathlib import Path
from typing import Any

from ..core.collections import TObjArray
from ..core.objects import TObject
from .elements import TGeoElement
from .nuclides import TGeoDecayChannel, TGeoElementRN

__all__ = ["TGeoElementTable"]

#: What is written over every forty-eight radionuclides.
HEADER = "\n".join((
    f"#{'=' * 132}",
    "#   Name      A    Z   ISO    LEV[MeV]  DM[MeV]   T1/2[s]        J/P     ABUND[%]    "
    "HTOX      ITOX      HTOX      ITOX    STAT NDCY",
    f"#{'=' * 132}",
))  # fmt: skip
#: Each element's symbol, name, nucleons and grams a mole, from the vacuum at nought.
ELEMENTS = """\
VACUUM VACUUM 0 0; H HYDROGEN 1 1.00794; HE HELIUM 4 4.002602; LI LITHIUM 7 6.941;
BE BERYLLIUM 9 9.01218; B BORON 11 10.811; C CARBON 12 12.0107; N NITROGEN 14 14.00674;
O OXYGEN 16 15.9994; F FLUORINE 19 18.9984032; NE NEON 20 20.1797; NA SODIUM 23 22.98977;
MG MAGNESIUM 24 24.305; AL ALUMINIUM 27 26.981538; SI SILICON 28 28.0855;
P PHOSPHORUS 31 30.973761; S SULFUR 32 32.066; CL CHLORINE 35 35.4527; AR ARGON 40 39.948;
K POTASSIUM 39 39.0983; CA CALCIUM 40 40.078; SC SCANDIUM 45 44.95591; TI TITANIUM 48 47.867;
V VANADIUM 51 50.9415; CR CHROMIUM 52 51.9961; MN MANGANESE 55 54.938049; FE IRON 56 55.845;
CO COBALT 59 58.9332; NI NICKEL 59 58.6934; CU COPPER 64 63.546; ZN ZINC 65 65.39;
GA GALLIUM 70 69.723; GE GERMANIUM 73 72.61; AS ARSENIC 75 74.9216; SE SELENIUM 79 78.96;
BR BROMINE 80 79.904; KR KRYPTON 84 83.8; RB RUBIDIUM 85 85.4678; SR STRONTIUM 88 87.62;
Y YTTRIUM 89 88.90585; ZR ZIRCONIUM 91 91.224; NB NIOBIUM 93 92.90638; MO MOLYBDENUM 96 95.94;
TC TECHNETIUM 98 98; RU RUTHENIUM 101 101.07; RH RHODIUM 103 102.9055; PD PALLADIUM 106 106.42;
AG SILVER 108 107.8682; CD CADMIUM 112 112.411; IN INDIUM 115 114.818; SN TIN 119 118.71;
SB ANTIMONY 122 121.76; TE TELLURIUM 128 127.6; I IODINE 127 126.90447; XE XENON 131 131.29;
CS CESIUM 133 132.90545; BA BARIUM 137 137.327; LA LANTHANUM 139 138.9055; CE CERIUM 140 140.116;
PR PRASEODYMIUM 141 140.90765; ND NEODYMIUM 144 144.24; PM PROMETHIUM 145 145;
SM SAMARIUM 150 150.36; EU EUROPIUM 152 151.964; GD GADOLINIUM 157 157.25;
TB TERBIUM 159 158.92534; DY DYSPROSIUM 162 162.5; HO HOLMIUM 165 164.93032; ER ERBIUM 167 167.26;
TM THULIUM 169 168.93421; YB YTTERBIUM 173 173.04; LU LUTETIUM 175 174.967; HF HAFNIUM 178 178.49;
TA TANTALUM 181 180.9479; W TUNGSTEN 184 183.84; RE RHENIUM 186 186.207; OS OSMIUM 190 190.23;
IR IRIDIUM 192 192.217; PT PLATINUM 195 195.078; AU GOLD 197 196.96655; HG MERCURY 200 200.59;
TL THALLIUM 204 204.3833; PB LEAD 207 207.2; BI BISMUTH 209 208.98038; PO POLONIUM 209 209;
AT ASTATINE 210 210; RN RADON 222 222; FR FRANCIUM 223 223; RA RADIUM 226 226;
AC ACTINIUM 227 227; TH THORIUM 232 232.0381; PA PROTACTINIUM 231 231.03588;
U URANIUM 238 238.0289; NP NEPTUNIUM 237 237; PU PLUTONIUM 244 244; AM AMERICIUM 243 243;
CM CURIUM 247 247; BK BERKELIUM 247 247; CF CALIFORNIUM 251 251; ES EINSTEINIUM 252 252;
FM FERMIUM 257 257; MD MENDELEVIUM 258 258; NO NOBELIUM 259 259; LR LAWRENCIUM 262 262;
RF RUTHERFORDIUM 261 261; DB DUBNIUM 262 262; SG SEABORGIUM 263 263; BH BOHRIUM 262 262;
HS HASSIUM 265 265; MT MEITNERIUM 266 266; UUN UNUNNILIUM 269 269; UUU UNUNUNIUM 272 272;
UUB UNUNBIUM 277 277
"""


class TGeoElementTable(TObject):
    """``TGeoManager::GetElementTable()``: every element by its number, and nuclide by its code."""

    def __init__(self, nelements: int = 0) -> None:
        super().__init__()
        self._list, self._nuclides, self._isotopes = TObjArray(128), TObjArray(3600), TObjArray()
        self._codes: dict[int, TGeoElementRN] = {}
        self._defaults = self._imported = False
        self.BuildDefaultElements()

    # -- elements ---------------------------------------------------------------------

    def BuildDefaultElements(self) -> None:
        if self._defaults:
            return
        for z, entry in enumerate(ELEMENTS.split(";")):
            name, title, nucleons, mass = entry.split()
            self._list.Add(TGeoElement(name, title, z, int(nucleons), float(mass)))
        self._defaults = True

    def HasDefaultElements(self) -> bool:
        return self._defaults

    def AddElement(self, *args: Any) -> None:
        """``AddElement(element)``, whose name no other has, or the words one is made from."""
        element = args[0] if len(args) == 1 else TGeoElement(*args)
        found = self.FindElement(element.GetName()) if len(args) == 1 else None
        if found is not None:
            self.Error("AddElement", "Found element with same name: %s (%s). Cannot add to table.",
                  found.GetName(), found.GetTitle())  # fmt: skip
            return
        self._list.Add(element)

    def GetElement(self, z: int) -> Any:
        return self._list.At(int(z)) if 0 <= int(z) < self.GetNelements() else None

    def GetNelements(self) -> int:
        return int(self._list.GetEntriesFast())

    def FindElement(self, name: str) -> Any:
        """By its symbol, in either case, or by its name."""
        capital = str(name).upper()
        found = self._list.FindObject(str(name)) or self._list.FindObject(capital)
        return found or next((one for one in self._list if one.GetTitle() == capital), None)

    # -- isotopes ---------------------------------------------------------------------

    def AddIsotope(self, isotope: Any) -> None:
        if self.FindIsotope(isotope.GetName()) is not None:
            self.Error("AddIsotope", "Isotope with the same name: %s already in table. Not adding.",
                  isotope.GetName())  # fmt: skip
            return
        self._isotopes.Add(isotope)

    def FindIsotope(self, name: str) -> Any:
        return self._isotopes.FindObject(str(name))

    # -- radionuclides ----------------------------------------------------------------

    def ImportElementsRN(self) -> None:
        """Every nuclide of ROOT's file, and the ways each of them decays."""
        if self._imported:
            return
        packed = resources.files(__package__).joinpath("radionuclides.txt.gz").read_bytes()
        lines = gzip.decompress(packed).decode("ascii").splitlines()
        words = iter([line.split() for line in lines if not line.startswith("#")])
        for record in words:
            nuclide = TGeoElementRN.from_record(record)
            for _decay in range(int(record[14])):
                _name, modes, diso, ratio, q = next(words)
                nuclide.AddDecay(TGeoDecayChannel(int(modes), int(diso), float(ratio), float(q)))
            self.AddElementRN(nuclide)
        self._imported = True
        self.CheckTable()

    def HasRNElements(self) -> bool:
        return self._imported

    def AddElementRN(self, nuclide: TGeoElementRN) -> None:
        if self._imported and self.GetElementRN(nuclide.ENDFCode()) is not None:
            return
        self._nuclides.Add(nuclide)
        self._codes.setdefault(nuclide.ENDFCode(), nuclide)

    def GetElementRN(self, a: int, z: int | None = None, iso: int = 0) -> Any:
        """``GetElementRN(a, z, iso)``, or ``GetElementRN(code)`` by its ENDF code."""
        self.ImportElementsRN()
        return self._codes.get(int(a) if z is None else TGeoElementRN.ENDF(a, z, iso))

    def GetElementsRN(self) -> Any:
        return self._nuclides

    def GetNelementsRN(self) -> int:
        return int(self._nuclides.GetEntriesFast())

    def CheckTable(self) -> bool:
        """Whether every nuclide's decays are right, each joined to what it leaves."""
        if not self._imported:
            return self._defaults
        right = [nuclide.CheckDecays() for nuclide in self._nuclides]  # each, whatever the last
        return all(right)

    def ExportElementsRN(self, filename: str = "") -> None:
        """The radionuclides, once they are read, as the text ROOT writes them as.

        That is not the text it reads: its stream is asked for fixed and then for scientific
        numbers, and has both from the first half-life on, which is C++'s hexadecimal. Its
        columns are too narrow for most of those, so they run together.
        """
        if not self._imported:
            return
        lines: list[str] = []
        for at, nuclide in enumerate(self._nuclides):
            lines += [HEADER] if at % 48 == 0 else []
            lines += nuclide.lines("%.5f" if at == 0 else "")
        try:
            Path(filename or "RadioNuclides.txt").write_text("\n".join(lines) + "\n", "ascii")
        except OSError:
            self.Error("ExportElementsRN", "Cannot open file %s", filename or "RadioNuclides.txt")

    # -- as text ----------------------------------------------------------------------

    def Print(self, option: str = "") -> None:
        """``""`` for all of it, or ``D``, ``I``, ``R`` or ``U``: the elements there from the
        start, the isotopes, the radionuclides once they are read, and the elements added."""
        chosen, start = str(option).upper(), len(ELEMENTS.split(";"))
        elements = list(self._list)
        isotopes = [self._isotopes] if self._isotopes.GetEntriesFast() else []
        parts = (
            ("D", "Default elements", elements[:start]),
            ("I", "Isotopes", isotopes),
            ("R", "Radio-nuclides", [self._nuclides] if self._imported else []),
            ("U", "User elements", elements[start:]),
        )
        for letter, heading, held in parts:
            if held and chosen in ("", letter):
                print(f"================\n{heading}\n================")
                for one in held:
                    one.Print()
