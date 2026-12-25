"""``TGeoElement`` and ``TGeoIsotope``: what a material is made of.

An element has an atomic number, a number of nucleons and an atomic mass, its own or - given
isotopes - the average of theirs by abundance, and from them the two factors Geant4 works a
radiation length out with. An isotope is listed in the current geometry's table as it is made.
"""

from __future__ import annotations

import math
from typing import Any

from ..core.messages import Error, Fatal
from ..core.objects import TNamed
from .units import current as _the_units
from .units import lock as _lock_units

__all__ = ["TGeoElement", "TGeoIsotope", "coulomb", "element_table"]

#: Tsai's radiation logarithms of the four lightest elements, which the formula does not give.
LIGHT = ((5.31, 6.144), (4.79, 5.621), (4.74, 5.805), (4.71, 5.924))


def coulomb(z: float) -> float:
    """``TGeoMaterial::Coulomb``: the correction for an electron being near a nucleus's charge,
    EGS's formula 2.7.17."""
    az = float(_the_units().fine_structure_const) * z
    square = az * az
    fourth = square * square
    return (0.0083 * fourth + 0.20206 + 1.0 / (1.0 + square)) * square - (
        0.0020 * fourth + 0.0369
    ) * fourth


def _tsai(z: int, correction: float) -> float:
    """The element's cross-section per atom for radiating, as Geant4 has it from Tsai."""
    if z == 0:
        return 0.0
    third = math.log(z) / 3.0
    if z <= len(LIGHT):
        radiating, pairs = LIGHT[z - 1]
    else:
        radiating, pairs = math.log(184.15) - third, math.log(1194.0) - 2 * third
    constant = float(_the_units().alpha_rcl2)
    return 4 * constant * z * (z * (radiating - correction) + pairs)


def element_table() -> Any:
    """The current geometry's table; without a geometry, ROOT's complaint and nothing."""
    from .manager import gGeoManager

    if not gGeoManager:
        Error("TGeoElementTable::GetElementTable", "Create a geometry manager first")
        return None
    return gGeoManager.GetElementTable()


class TGeoElement(TNamed):
    """``TGeoElement(name, title, z, a)``, ``(name, title, z, n, a)``, or ``(name, title,
    nisotopes)`` of an element to be given its isotopes."""

    def __init__(self, name: Any = "", title: Any = "", z: int = 0, *masses: float) -> None:
        super().__init__(name, title)
        _lock_units()
        self._z = int(z) if masses else 0
        self._a = float(masses[-1]) if masses else 0.0
        self._n = int(masses[0]) if masses else 0
        #: How many isotopes were said to be coming, and each that has, by its abundance.
        self._expected = 0 if masses else int(z)
        self._isotopes: list[tuple[TGeoIsotope, float]] = []
        self._defined = self._used = False
        #: The Coulomb correction and Tsai's cross-section, as they stood when it was made.
        self._coulomb = self._radtsai = 0.0
        self.ComputeDerivedQuantities()

    def Z(self) -> int:
        return self._z

    def A(self) -> float:
        return self._a

    def N(self) -> int:
        """How many nucleons it has: as given, or the whole number in its atomic mass."""
        return self._n

    def ENDFCode(self) -> int:
        return 0

    def IsRadioNuclide(self) -> bool:
        return False

    def GetSpecificActivity(self) -> float:
        return 0.0

    # -- isotopes ---------------------------------------------------------------

    def AddIsotope(self, isotope: TGeoIsotope, abundance: float) -> None:
        """One more isotope; once those expected are here the element is their average."""
        if self._z and isotope.GetZ() != self._z:
            Fatal("TGeoElement::AddIsotope",
                  "Trying to add isotope %s with different Z to the same element %s",
                  isotope.GetName(), self.GetName())  # fmt: skip
        self._z = isotope.GetZ()
        self._isotopes.append((isotope, float(abundance)))
        if len(self._isotopes) >= self._expected:
            self._expected = len(self._isotopes)
            weight = sum(share for _isotope, share in self._isotopes)
            self._a = sum(share * one.GetA() for one, share in self._isotopes) / weight
            self._n = int(self.Neff())
        self.ComputeDerivedQuantities()

    def Neff(self) -> float:
        """The number of nucleons, averaged over the isotopes there are."""
        if not self._isotopes:
            return float(self._n)
        weight = sum(share for _isotope, share in self._isotopes)
        return sum(share * one.GetN() for one, share in self._isotopes) / weight

    def HasIsotopes(self) -> bool:
        return self._expected > 0

    def GetNisotopes(self) -> int:
        return self._expected

    def GetIsotope(self, index: int) -> Any:
        return self._isotopes[index][0] if 0 <= index < len(self._isotopes) else None

    def GetRelativeAbundance(self, index: int) -> float:
        return self._isotopes[index][1] if 0 <= index < len(self._isotopes) else 0.0

    # -- what is worked out from it -----------------------------------------------

    def ComputeDerivedQuantities(self) -> None:
        """What is worked out once, when the element is made: the Coulomb correction and Tsai's
        cross-section, from the units' fine-structure and radiation constants as they stood at
        that moment. A later switch of units leaves them as they are, as in ROOT, and so the
        Tsai factors belong to the element rather than to the call."""
        self._coulomb = coulomb(self._z)
        self._radtsai = _tsai(self._z, self._coulomb)

    def GetfCoulomb(self) -> float:
        return self._coulomb

    def GetfRadTsai(self) -> float:
        return self._radtsai

    # -- whether a material has it --------------------------------------------------

    def IsDefined(self) -> bool:
        return self._defined

    def SetDefined(self, flag: bool = True) -> None:
        self._defined = bool(flag)

    def IsUsed(self) -> bool:
        return self._used

    def SetUsed(self, flag: bool = True) -> None:
        self._used = bool(flag)

    @staticmethod
    def GetElementTable() -> Any:
        return element_table()

    def Print(self, option: str = "") -> None:
        print(f"Element: {self.GetName()}      Z={self._z}   N={self.Neff():f}   "
              f"A={self._a:f} [g/mole]")  # fmt: skip
        for isotope, share in self._isotopes:
            print(f"=>Isotope {isotope.GetName()}, abundance={share:f} :")
            isotope.Print(option)


class TGeoIsotope(TNamed):
    """``TGeoIsotope(name, z, n, a)``: so many protons, nucleons and grams a mole."""

    def __init__(self, name: Any = "", z: int = 0, n: int = 0, a: float = 0.0) -> None:
        super().__init__(name, "")
        self._z, self._n, self._a = int(z), int(n), float(a)
        _lock_units()
        if not str(name):
            return
        if self._z < 1:
            Fatal("TGeoIsotope::ctor", "Not allowed Z=%d (<1) for isotope: %s", self._z,
                  self.GetName())  # fmt: skip
        if self._n < self._z:
            Fatal("TGeoIsotope::ctor", "Not allowed Z=%d < N=%d for isotope: %s", self._z, self._n,
                  self.GetName())  # fmt: skip
        table = element_table()
        if table is not None:
            table.AddIsotope(self)

    def GetZ(self) -> int:
        return self._z

    def GetN(self) -> int:
        return self._n

    def GetA(self) -> float:
        return self._a

    @staticmethod
    def FindIsotope(name: str) -> Any:
        table = element_table()
        return None if table is None else table.FindIsotope(name)

    def Print(self, option: str = "") -> None:
        print(f"Isotope: {self.GetName()}     Z={self._z}   N={self._n}   A={self._a:f} [g/mole]")
