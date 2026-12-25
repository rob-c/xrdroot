"""``TGeoMaterial``, ``TGeoMixture`` and ``TGeoMedium``: what a volume is made of.

A material is an atomic mass, an atomic number and a density; a mixture is
several elements by weight or by how many atoms of each a molecule has; a
medium is a material with a number and the tracking parameters a transport
code reads. Each is listed with the current geometry as it is made - making
the first one makes a default ``TGeoManager``, as ROOT does - and indexed in
the order it was listed. The radiation length is worked out by Geant3's
formula and the interaction length by Geant4's, unless they are given as
negative numbers, which is how a script says to take them as they are.

A material of a radionuclide decays: ``FillMaterialEvolution`` lists all it turns into, and
``DecayMaterial`` is the material it has become after some time.
"""

from __future__ import annotations

import math
import sys
from typing import Any

import numpy as np

from ..core.cformat import printf
from ..core.collections import TObjArray
from ..core.messages import Fatal
from ..core.objects import TAttFill, TNamed
from .elements import TGeoElement, coulomb
from .optical import Propertied
from .units import AMU, AVOGADRO, GRAM_PER_CM2
from .units import current as _the_units
from .units import lock as _lock_units

__all__ = ["TGeoMaterial", "TGeoMixture", "TGeoMedium"]

#: The value ROOT gives the lengths of a vacuum.
BIG = 1.0e30
#: Geant3's constants for a radiation length: ``alpha r_e^2 N_A`` and the two logarithms.
ALR2AV, AL183, AL1440 = 1.39621e-03, 5.20948, 7.27239
#: What an interaction length of one nucleon is taken as, in grams over a square centimetre.
LAMBDA0 = 35.0 * GRAM_PER_CM2
#: The temperature and pressure a material is at when it is not said: ROOT's standard ones.
STP = (273.15, 6.32420e8)


#: What a derived length is when nothing in the mixture makes one: ROOT's ``DBL_MAX``, which its
#: ``ComputeRadiationLength`` uses where ``SetRadLen`` uses :data:`BIG`. They are different
#: numbers because two ROOT sources chose different ones.
LARGEST = sys.float_info.max


def _centimetre() -> float:
    """The current unit system's centimetre, which lengths worked out here are counted in."""
    return float(_the_units().cm)


def _manager() -> Any:
    from .manager import current_manager

    return current_manager()


def _screened(z: float) -> float:
    """How many electrons' worth of charge radiates: the nucleus's, and its own electrons'."""
    logarithm = AL183 - math.log(z) / 3.0 - coulomb(z)
    screening = (AL1440 - 2 * (math.log(z) / 3.0)) / logarithm
    return z * (z + screening) * logarithm


def _interaction(atoms: float) -> float:
    """The interaction length of nucleons' worth of target in a cubic centimetre."""
    inverse = atoms * (AMU / LAMBDA0)
    return BIG if inverse <= 0 else 1.0 / inverse


def _target(density: float, element: Any) -> float:
    """Nucleons' worth of target an element is, in a cubic centimetre, by Geant4's power."""
    return float(AVOGADRO * density / element.A() * math.pow(element.Neff(), 0.6666667))


#: The fill style of nothing showing through; the percent that does is added to it.
CLEAR = 3000


def filled(obj: Any) -> None:
    """Give ``obj`` the fill of the style in force, which ``TAttFill()`` starts with."""
    from ..graphics.style import gStyle

    obj.SetFillColor(gStyle.GetFillColor())
    obj.SetFillStyle(gStyle.GetFillStyle())


class TGeoMaterial(Propertied, TAttFill):
    """``TGeoMaterial(name, a, z, rho[, radlen, intlen])``, ``(name, element, rho)``, or
    ``(name, a, z, rho, state, temperature, pressure)``."""

    KIND = "material"
    #: ``EGeoMaterialState``.
    kMatStateUndefined, kMatStateSolid, kMatStateLiquid, kMatStateGas = range(4)

    def __init__(self, name: Any = "", *args: Any) -> None:
        super().__init__(str(name).strip(), "")
        filled(self)
        #: The element given as ``(name, element, rho)``, if one was.
        self._element = args[0] if args and isinstance(args[0], TGeoElement) else None
        if self._element is not None:
            args = (self._element.A(), self._element.Z(), *args[1:])
        numbers = [float(value) for value in args] + [0.0] * (3 - len(args))
        self._a, self._z, self._density = numbers[:3]
        self._radlen = self._intlen = 0.0
        self._temperature, self._pressure, self._state = (*STP, 0)
        if len(numbers) > 5:
            self._state, self._temperature, self._pressure = int(numbers[3]), *numbers[4:6]
            numbers = numbers[:3]
        manager = _manager()
        if args:
            self.SetRadLen(*(numbers[3:5] or [0.0]))
            if self._z - int(self._z) > 1e-3:
                self.Warning("ctor", "Material %s defined with fractional Z=%f",
                             self.GetName(), self._z)  # fmt: skip
            self.GetElement().SetUsed()
        self._index = manager.AddMaterial(self)
        _lock_units()

    def GetA(self) -> float:
        return self._a

    def GetZ(self) -> float:
        return self._z

    def GetDensity(self) -> float:
        return self._density

    def SetDensity(self, density: float) -> None:
        self._density = float(density)

    def GetTemperature(self) -> float:
        return self._temperature

    def GetPressure(self) -> float:
        return self._pressure

    def GetState(self) -> int:
        return self._state

    def SetRadLen(self, radlen: float, intlen: float = 0.0) -> None:
        """``SetRadLen``: the lengths as given when they are negative, and worked out if not."""
        self._radlen, self._intlen = abs(float(radlen)), abs(float(intlen))
        if self._a < 0.9 or self._z < 0.9:
            self._vacuum(float(radlen), float(intlen))
            return
        if radlen >= 0:
            self._radlen = self._a / (ALR2AV * self._density * _screened(self._z))
        if intlen >= 0:
            self._intlen = _interaction(_target(self._density, self.GetElement()))
        self._lengths_are_worked_out(radlen, intlen)

    def _lengths_are_worked_out(self, radlen: float, intlen: float) -> None:
        """What ``SetRadLen`` works out is in TGeo's own lengths: say it in the units in force."""
        centimetre = _centimetre()
        if radlen >= 0:
            self._radlen *= centimetre
        if intlen >= 0:
            self._intlen *= centimetre

    def _vacuum(self, radlen: float, intlen: float) -> None:
        if radlen < -1e5 or intlen < -1e-5:
            self.Error("SetRadLen", "Material %s: user values taken for vacuum: radlen=%g "
                       "or intlen=%g - too small", self.GetName(), self._radlen,
                       self._intlen)  # fmt: skip
            return
        self._radlen = BIG if radlen >= 0 else self._radlen
        self._intlen = BIG if intlen >= 0 else self._intlen

    def GetRadLen(self) -> float:
        return self._radlen

    def GetIntLen(self) -> float:
        return self._intlen

    @staticmethod
    def Coulomb(z: float) -> float:
        return coulomb(z)

    @staticmethod
    def ScreenFactor(z: float) -> float:
        return (AL1440 - 2 * (math.log(z) / 3.0)) / (AL183 - math.log(z) / 3.0 - coulomb(z))

    def GetIndex(self) -> int:
        return int(self._index)

    def SetIndex(self, index: int) -> None:
        self._index = int(index)

    def IsMixture(self) -> bool:
        return False

    def GetNelements(self) -> int:
        return 1

    def GetBaseElement(self) -> Any:
        """The element it was made of, as ``(name, element, rho)`` states it, if it was."""
        return self._element

    def GetElement(self, index: int = 0) -> Any:
        """The element it is made of: the one given, or the table's for its atomic number."""
        return self._element or _manager().GetElementTable().GetElement(int(self._z))

    def GetSpecificActivity(self, index: int) -> float:
        """Nothing, whatever it is made of: only a mixture of ROOT's says how active it is."""
        return 0.0

    def SetTransparency(self, transparency: int = 0) -> None:
        """``SetTransparency(percent)``: kept in the fill style, as hatches are."""
        fill: Any = self
        fill.SetFillStyle(CLEAR + int(transparency))

    def GetTransparency(self) -> int:
        fill: Any = self
        style = int(fill.GetFillStyle())
        return style - CLEAR if CLEAR <= style <= CLEAR + 100 else 0

    def Print(self, option: str = "") -> None:
        self._described("Material %s %s   A=%g Z=%g rho=%g radlen=%g intlen=%g index=%i\n")

    def _described(self, line: str) -> None:
        printf(line, self.GetName(), self.GetTitle(), self._a, self._z, self._density,
               self._radlen, self._intlen, self.GetIndex())  # fmt: skip

    # -- what it decays into ----------------------------------------------------------

    def _parts(self) -> list[tuple[Any, float]]:
        """Each element it is made of, and its atoms for one of the first of them."""
        return [(self.GetElement(), 1.0)]

    def FillMaterialEvolution(self, population: Any, precision: float = 0.001) -> None:
        """Every element it is or turns into, into an empty array: a radionuclide with how much
        of it there is in time, its ``Ratio()``, for what ``precision`` or more of it becomes."""
        if population.GetEntriesFast():
            self.Error("FillMaterialEvolution", "Provide an empty array !")
            return
        for nuclide in _manager().GetElementTable().GetElementsRN():
            nuclide.ResetRatio()
        for element, atoms in self._parts():
            if element.IsRadioNuclide():
                element.FillPopulation(population, precision, atoms)
            else:
                population.Add(element)

    def _mass(self, element: Any, time: float) -> float:
        """An element's mass after ``time``, for one atom of the first of the material's."""
        return float(element.Ratio().Concentration(time) * element.A())

    def _first(self) -> tuple[float, float]:
        """The share of the material's mass its first element is, and that one's atomic mass."""
        return 1.0, self._a

    def DecayMaterial(self, time: float, precision: float = 0.001) -> Any:
        """The material this has become after ``time`` seconds, less what there is next to
        none of: a mixture of all it is then, or the one element that is left."""
        if not self.IsMixture() and not self.GetElement().IsRadioNuclide():
            return self
        population = TObjArray()
        self.FillMaterialEvolution(population, precision)
        if not population.GetEntriesFast():
            return self
        elements = list(population)
        masses = [self._mass(element, time) for element in elements]
        share, mass = self._first()
        density = self._density * share * sum(masses) / mass
        total, left = _left(masses, precision)
        if left < 2:
            return TGeoMaterial(f"{self.GetName()}-evol", elements[0], density) if left else None
        mixture = TGeoMixture(f"{self.GetName()}-evol", len(elements), density)
        for element, part in zip(elements, masses, strict=True):
            if part / total >= precision:
                mixture.AddElement(element, float(part / total))
        return mixture


def _left(masses: list[float], precision: float) -> tuple[float, int]:
    """The mass of the parts there is enough of, and how many they are: each part that is too
    little is out of the total before the next one is compared with it, as in ROOT."""
    total, left = sum(masses), len(masses)
    for part in masses:
        if part / total < precision:
            total, left = total - part, left - 1
    return total, left


class TGeoMixture(TGeoMaterial):
    """``TGeoMixture(name, nelements, rho)``: elements by weight, added one by one."""

    def __init__(self, name: Any = "", nelements: int = 0, rho: float = 0.0) -> None:
        super().__init__(name)
        self._density = 0.001 if rho < 0 else float(rho)
        #: Each part's atomic mass and number and its proportion by mass, and how many of its
        #: atoms a molecule has when it was said so.
        self._as: list[float] = []
        self._zs: list[float] = []
        self._weights: list[float] = []
        self._natoms: list[int] = []
        #: The element each part was given as; ``None`` for one given as ``(a, z)`` so far,
        #: and no list at all before any was given as an element.
        self._held: list[Any] | None = None
        #: How many atoms of each part a cubic centimetre holds, once asked for.
        self._per_volume: list[float] = []

    # -- its parts --------------------------------------------------------------------

    def AddElement(self, *args: Any) -> None:
        """``AddElement(a, z, weight)``, ``(element, weight)``, ``(element, natoms)`` with a whole
        number of atoms, or ``(material, weight)`` of all that is in another."""
        if isinstance(args[0], TGeoMaterial):
            self._add_material(args[0], float(args[1]))
        elif not isinstance(args[0], TGeoElement):
            self._add_numbers(*(float(value) for value in args[:3]))
        elif isinstance(args[1], int):
            self._add_atoms(args[0], args[1])
        else:
            self._add_element(args[0], float(args[1]))

    def _refused(self, weight: float) -> bool:
        """Whether a part is none at all, or - which ends the program in ROOT - less."""
        if weight < 0:
            Fatal("TGeoMixture::AddElement", "Cannot add element with negative weight %g to "
                  "mixture %s", weight, self.GetName())  # fmt: skip
        return weight < sys.float_info.epsilon

    def _add_numbers(self, a: float, z: float, weight: float) -> None:
        if self._refused(weight):
            return
        table = _manager().GetElementTable()
        if z < 1 or z > table.GetNelements() - 1:
            Fatal("TGeoMixture::AddElement", "Cannot add element having Z=%d to mixture %s", int(z),
                  self.GetName())  # fmt: skip
        for at, (other_a, other_z) in enumerate(zip(self._as, self._zs, strict=True)):
            if self._held is None and abs(z - other_z) < 1e-6 and abs(a - other_a) < 1e-6:
                self._weights[at] += weight
                self.AverageProperties()
                return
        if z - int(z) > 1e-3:
            self.Warning("DefineElement", "Mixture %s has element defined with fractional Z=%f",
                    self.GetName(), z)  # fmt: skip
        self._append(a, z, weight)
        table.GetElement(int(z)).SetDefined()
        self.AverageProperties()

    def _append(self, a: float, z: float, weight: float) -> None:
        self._as.append(a)
        self._zs.append(z)
        self._weights.append(weight)
        self.GetElement(len(self._as) - 1).SetDefined()

    def _elements_held(self) -> list[Any]:
        """Each part's element, the table's for one that was given as numbers."""
        table, held = _manager().GetElementTable(), self._held or []
        held += [None] * (len(self._as) - len(held))
        self._held = [one or table.GetElement(int(z))
                      for one, z in zip(held, self._zs, strict=True)]  # fmt: skip
        return self._held

    def _add_element(self, element: TGeoElement, weight: float) -> None:
        if self._refused(weight):
            return
        held = self._elements_held()
        if element in held:
            self._weights[held.index(element)] += weight
            self.AverageProperties()
            return
        held.append(element)
        self._add_numbers(element.A(), float(element.Z()), weight)

    def _add_atoms(self, element: TGeoElement, natoms: int) -> None:
        """So many atoms more of an element in a molecule, which makes every weight anew."""
        if self._as and not self._natoms:
            Fatal("TGeoMixture::AddElement", "Cannot add element by natoms in mixture %s after "
                  "defining elements by weight", self.GetName())  # fmt: skip
        held = self._elements_held()
        if element in held:
            self._natoms[held.index(element)] += natoms
        else:
            held.append(element)
            self._natoms.append(natoms)
            self._append(element.A(), float(element.Z()), 0.0)
        masses = [a * count for a, count in zip(self._as, self._natoms, strict=True)]
        total = sum(masses)
        self._weights = [mass / total for mass in masses]
        self.AverageProperties()

    def _add_material(self, material: TGeoMaterial, weight: float) -> None:
        if not isinstance(material, TGeoMixture):
            element = material.GetBaseElement()
            if element is not None:
                self._add_element(element, weight)
            else:
                self._add_numbers(material.GetA(), material.GetZ(), weight)
            return
        for at, share in enumerate(material._weights):
            element, own = material.GetElement(at), range(len(self._as))
            found = next((one for one in own if self.GetElement(one) is element), None)
            if found is None:
                self._add_element(element, weight * share)
            else:  # ROOT averages nothing anew for more of what it has, until the next part
                self._weights[found] += weight * share

    def DefineElement(self, index: int, *args: Any) -> None:
        """``DefineElement(i, a, z, weight)``, ``(i, element, weight)``, or ``(i, z, natoms)``."""
        if len(args) == 2 and not isinstance(args[0], TGeoElement):
            args = (_manager().GetElementTable().GetElement(args[0]), int(args[1]))
        self.AddElement(*args)

    def AverageProperties(self) -> None:
        """Its mass, number and lengths, from its parts'."""
        self._a = self._z = 0.0
        inverse = target = 0.0
        for at, (a, z, weight) in enumerate(zip(self._as, self._zs, self._weights, strict=True)):
            if weight <= 0:
                continue
            self._a += weight * a
            self._z += weight * z
            target += _target(self._density * weight, self.GetElement(at))
            inverse += _screened(z) / a * weight
        inverse *= ALR2AV * self._density
        centimetre = _centimetre()
        self._radlen = BIG if inverse <= 0 else 1.0 / inverse * centimetre
        self._intlen = _interaction(target) * centimetre

    def _atoms_per_volume(self) -> list[float]:
        """How many atoms of each part a cubic centimetre of the mixture holds, as Geant4 counts
        them: the density, the part's share of it by mass, and the mass of one mole of it.

        ROOT reads Avogadro from the system in force here; both systems spell it the same
        number, so the one constant stands for either."""
        return [AVOGADRO * self._density * weight / element.A()
                for weight, element in zip(self._weights, self._elements_held(),
                                           strict=True)]  # fmt: skip

    def ComputeDerivedQuantities(self) -> None:
        """Count the atoms and work both lengths out Geant4's way, which is a different route
        from the one ``AddElement`` takes: Tsai's cross-section per atom rather than Geant3's
        formula over the whole mixture. The two answers differ, and a mixture asks for this one
        itself."""
        self._per_volume = self._atoms_per_volume()
        weight = sum(self._weights)
        if abs(weight - 1) > 0.001:
            self.Warning("ComputeDerivedQuantities", "Mixture %s: sum of weights is: %g",
                    self.GetName(), weight)  # fmt: skip
        self.ComputeRadiationLength()
        self.ComputeNuclearInterLength()

    def ComputeRadiationLength(self) -> None:
        """Geant4's radiation length: each part's atoms per volume times Tsai's cross-section,
        which is a square centimetre's worth, so it is divided by the centimetre squared of the
        system in force before the length is said in that system's centimetres."""
        square = float(_the_units().cm2)
        inverse = sum(atoms * element.GetfRadTsai() / square
                      for atoms, element in zip(self._per_volume, self._elements_held(),
                                                strict=True))  # fmt: skip
        self._radlen = LARGEST if inverse <= 0 else 1.0 / inverse * _centimetre()

    def ComputeNuclearInterLength(self) -> None:
        """Geant4's interaction length: a hydrogen nucleus is one nucleon and every other is the
        two-thirds power of its effective number, which is what a nucleus looks like to a
        hadron."""
        two_thirds = 2.0 / 3.0
        inverse = 0.0
        for atoms, element in zip(self._per_volume, self._elements_held(), strict=True):
            nucleons = element.Neff()
            first = int(element.Z() + 0.5) == 1
            inverse += atoms * (nucleons if first else math.exp(two_thirds * math.log(nucleons)))
        inverse *= AMU / LAMBDA0
        self._intlen = LARGEST if inverse <= 0 else 1.0 / inverse * _centimetre()

    def GetNelements(self) -> int:
        return len(self._as)

    def IsMixture(self) -> bool:
        return True

    def GetElement(self, index: int = 0) -> Any:
        """The element at ``index``: the one given, or the table's for its atomic number."""
        if not 0 <= index < len(self._as):
            self.Error("GetElement", "Mixture %s has only %d elements", self.GetName(),
                       len(self._as))  # fmt: skip
            return None
        held = (self._held or [])[index : index + 1]
        return (held and held[0]) or _manager().GetElementTable().GetElement(int(self._zs[index]))

    def GetAmixt(self) -> Any:
        return np.array(self._as, dtype=float)

    def GetZmixt(self) -> Any:
        return np.array(self._zs, dtype=float)

    def GetWmixt(self) -> Any:
        """The elements' proportions by mass, the array ROOT's ``Double_t *`` points at."""
        return np.array(self._weights, dtype=float)

    def GetNmixt(self) -> Any:
        """How many atoms of each a molecule has, when it was said; nothing otherwise."""
        return np.array(self._natoms, dtype=np.int32) if self._natoms else None

    def GetSpecificActivity(self, index: int = -1) -> float:
        """Decays a second in a gram of it, or those of one of its parts alone."""
        activities = [weight * self.GetElement(at).GetSpecificActivity()
                      for at, weight in enumerate(self._weights)]  # fmt: skip
        return activities[index] if 0 <= index < len(activities) else sum(activities, 0.0)

    def Print(self, option: str = "") -> None:
        self._described("Mixture %s %s   Aeff=%g Zeff=%g rho=%g radlen=%g intlen=%g index=%i\n")
        for at, (a, z, weight) in enumerate(zip(self._as, self._zs, self._weights, strict=True)):
            printf("   Element #%i : %s  Z=%6.2f A=%6.2f w=%6.3f\n", at,
                   self.GetElement(at).GetName(), z, a, weight)  # fmt: skip

    # -- what it decays into ----------------------------------------------------------

    def _parts(self) -> list[tuple[Any, float]]:
        if not self._as:
            return []
        mass, share, rows = self._as[0], self._weights[0], zip(self._as, self._weights, strict=True)
        return [(self.GetElement(at), weight * mass / (share * a))
                for at, (a, weight) in enumerate(rows)]  # fmt: skip

    def _mass(self, element: Any, time: float) -> float:
        if element.IsRadioNuclide():
            return super()._mass(element, time)
        at = self._elements_held().index(element)
        return self._weights[at] * self._as[0] / self._weights[0]

    def _first(self) -> tuple[float, float]:
        return self._weights[0], self._as[0]


class TGeoMedium(TNamed):
    """``TGeoMedium(name, number, material[, params])``: a material with its tracking numbers."""

    def __init__(self, name: Any = "", numed: int = 0, material: Any = None,
                 params: Any = None) -> None:  # fmt: skip
        super().__init__(str(name).strip(), "")
        self._id = int(numed)
        self._material = material
        self._params = [float(v) for v in (params if params is not None else [])][:10]
        _manager().AddMedium(self)

    def GetId(self) -> int:
        return self._id

    def GetMaterial(self) -> Any:
        return self._material

    def GetParam(self, index: int) -> float:
        return self._params[index] if index < len(self._params) else 0.0
