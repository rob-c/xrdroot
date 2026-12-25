"""``TGeoUnit`` and ``TGeant4Unit``: the constants ROOT works a material's lengths out with.

ROOT carries the HEP coherent system of units twice, once based on the centimetre, the
second and the GeV (``TGeoSystemOfUnits.h``, ``TGeoPhysicalConstants.h``) and once on the
millimetre, the nanosecond and the MeV (``TGeant4SystemOfUnits.h``,
``TGeant4PhysicalConstants.h``), each with its own physical constants. A material's
radiation and interaction lengths are worked out in TGeo units and then multiplied by the
unit system's centimetre - one there, ten there - so the same material reads its lengths in
cm under ``kRootUnits`` and in mm under ``kG4Units``.

Each namespace is built here the way the header builds it: every constant from the three
bases by the arithmetic written above it, step for step, as the last figure of a product
depends on the order it was taken in. The names are ROOT's own, ``Avogadro`` and ``amu`` and
``fine_structure_const`` included, since a macro may spell any of them.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "ALPHA_RCL2",
    "AMU",
    "AVOGADRO",
    "FINE_STRUCTURE",
    "GRAM_PER_CM2",
    "TGeant4Unit",
    "TGeoUnit",
    "current",
]


def _particles(names: dict[str, float], planck: float) -> None:
    """The first half of ``TGeoPhysicalConstants.h``: the mole, the speed of light, Planck's
    constant, and the masses of the electron, the proton, the neutron and the nucleon."""
    names["Avogadro"] = 6.02214179e23 / names["mole"]
    names["c_light"] = 2.99792458e8 * names["m"] / names["s"]
    names["c_squared"] = names["c_light"] * names["c_light"]
    names["h_Planck"] = planck * names["joule"] * names["s"]
    names["hbar_Planck"] = names["h_Planck"] / names["twopi"]
    names["hbarc"] = names["hbar_Planck"] * names["c_light"]
    names["hbarc_squared"] = names["hbarc"] * names["hbarc"]
    names["electron_charge"] = -names["eplus"]
    names["e_squared"] = names["eplus"] * names["eplus"]
    names["electron_mass_c2"] = 0.510998910 * names["MeV"]
    names["proton_mass_c2"] = 938.272013 * names["MeV"]
    names["neutron_mass_c2"] = 939.56536 * names["MeV"]
    names["amu_c2"] = 931.494028 * names["MeV"]
    names["amu"] = names["amu_c2"] / names["c_squared"]


def _field(names: dict[str, float]) -> None:
    """What a nucleus's Coulomb and Tsai factors are made of: the coupling and the two radii.

    ``alpha_rcl2`` is the one the geometry's radiation lengths need, and it is a square of the
    system's length - so Geant4's, whose length is a millimetre, is a hundred times TGeo's.
    """
    names["mu0"] = 4 * names["pi"] * 1.0e-7 * names["henry"] / names["m"]
    names["epsilon0"] = 1.0 / (names["c_squared"] * names["mu0"])
    names["elm_coupling"] = names["e_squared"] / (4 * names["pi"] * names["epsilon0"])
    names["fine_structure_const"] = names["elm_coupling"] / names["hbarc"]
    names["classic_electr_radius"] = names["elm_coupling"] / names["electron_mass_c2"]
    names["electron_Compton_length"] = names["hbarc"] / names["electron_mass_c2"]
    names["Bohr_radius"] = names["electron_Compton_length"] / names["fine_structure_const"]
    radius2 = names["classic_electr_radius"] * names["classic_electr_radius"]
    names["alpha_rcl2"] = names["fine_structure_const"] * radius2
    names["twopi_mc2_rcl2"] = names["twopi"] * names["electron_mass_c2"] * radius2


def _conditions(names: dict[str, float]) -> None:
    """The rest of the header: Boltzmann's constant and the three densities of a gas."""
    names["k_Boltzmann"] = 8.617343e-11 * names["MeV"] / names["kelvin"]
    names["STP_Temperature"] = 273.15 * names["kelvin"]
    names["STP_Pressure"] = 1.0 * names["atmosphere"]
    names["kGasThreshold"] = 10.0 * names["mg"] / names["cm3"]
    names["universe_mean_density"] = 1.0e-25 * names["g"] / names["cm3"]


def _length(names: dict[str, float], millimeter: float) -> None:
    """Length, area and volume, as ``TGeoSystemOfUnits.h`` lays them out."""
    names["millimeter"] = millimeter
    names["millimeter2"] = millimeter * millimeter
    names["millimeter3"] = millimeter * millimeter * millimeter
    names["centimeter"] = 10.0 * millimeter
    names["centimeter2"] = names["centimeter"] * names["centimeter"]
    names["centimeter3"] = names["centimeter"] * names["centimeter"] * names["centimeter"]
    names["meter"] = 1000.0 * millimeter
    names["meter2"] = names["meter"] * names["meter"]
    names["meter3"] = names["meter"] * names["meter"] * names["meter"]
    names["kilometer"] = 1000.0 * names["meter"]
    names["kilometer2"] = names["kilometer"] * names["kilometer"]
    names["kilometer3"] = names["kilometer"] * names["kilometer"] * names["kilometer"]
    names["parsec"] = 3.0856775807e16 * names["meter"]
    names["micrometer"] = 1.0e-6 * names["meter"]
    names["nanometer"] = 1.0e-9 * names["meter"]
    names["angstrom"] = 1.0e-10 * names["meter"]
    names["fermi"] = 1.0e-15 * names["meter"]
    names["barn"] = 1.0e-28 * names["meter2"]
    names["millibarn"] = 1.0e-3 * names["barn"]
    names["microbarn"] = 1.0e-6 * names["barn"]
    names["nanobarn"] = 1.0e-9 * names["barn"]
    names["picobarn"] = 1.0e-12 * names["barn"]
    for symbol, full in (
        ("nm", "nanometer"),
        ("um", "micrometer"),
        ("mm", "millimeter"),
        ("mm2", "millimeter2"),
        ("mm3", "millimeter3"),
        ("cm", "centimeter"),
        ("cm2", "centimeter2"),
        ("cm3", "centimeter3"),
        ("m", "meter"),
        ("m2", "meter2"),
        ("m3", "meter3"),
        ("km", "kilometer"),
        ("km2", "kilometer2"),
        ("km3", "kilometer3"),
        ("pc", "parsec"),
    ):
        names[symbol] = names[full]
    names["liter"] = 1.0e3 * names["cm3"]
    names["L"] = names["liter"]
    names["dL"] = 1.0e-1 * names["liter"]
    names["cL"] = 1.0e-2 * names["liter"]
    names["mL"] = 1.0e-3 * names["liter"]


def _angle_time_charge(names: dict[str, float], nanosecond: float) -> None:
    """Angles, times and the positron's charge, whose two bases are the second and the GeV."""
    names["degree"] = 1.0
    names["radian"] = (180.0 / names["pi"]) * names["degree"]
    names["milliradian"] = 1.0e-3 * names["radian"]
    names["steradian"] = 1.0
    names["rad"] = names["radian"]
    names["mrad"] = names["milliradian"]
    names["sr"] = names["steradian"]
    names["deg"] = names["degree"]
    names["nanosecond"] = nanosecond
    names["second"] = 1.0e9 * nanosecond
    names["millisecond"] = 1.0e-3 * names["second"]
    names["microsecond"] = 1.0e-6 * names["second"]
    names["picosecond"] = 1.0e-12 * names["second"]
    names["hertz"] = 1.0 / names["second"]
    names["kilohertz"] = 1.0e3 * names["hertz"]
    names["megahertz"] = 1.0e6 * names["hertz"]
    for symbol, full in (
        ("ns", "nanosecond"),
        ("s", "second"),
        ("ms", "millisecond"),
        ("us", "microsecond"),
        ("ps", "picosecond"),
    ):
        names[symbol] = names[full]
    names["eplus"] = 1.0
    names["e_SI"] = 1.602176487e-19
    names["coulomb"] = names["eplus"] / names["e_SI"]


def _energy_and_mass(names: dict[str, float], megaelectronvolt: float) -> None:
    """Energy, mass, power, force and pressure, from the MeV and the charge."""
    names["megaelectronvolt"] = megaelectronvolt
    names["electronvolt"] = 1.0e-6 * megaelectronvolt
    names["kiloelectronvolt"] = 1.0e-3 * megaelectronvolt
    names["gigaelectronvolt"] = 1.0e3 * megaelectronvolt
    names["teraelectronvolt"] = 1.0e6 * megaelectronvolt
    names["petaelectronvolt"] = 1.0e9 * megaelectronvolt
    names["joule"] = names["electronvolt"] / names["e_SI"]
    for symbol, full in (
        ("MeV", "megaelectronvolt"),
        ("eV", "electronvolt"),
        ("keV", "kiloelectronvolt"),
        ("GeV", "gigaelectronvolt"),
        ("TeV", "teraelectronvolt"),
        ("PeV", "petaelectronvolt"),
    ):
        names[symbol] = names[full]
    names["kilogram"] = (
        names["joule"] * names["second"] * names["second"] / (names["meter"] * names["meter"])
    )
    names["gram"] = 1.0e-3 * names["kilogram"]
    names["milligram"] = 1.0e-3 * names["gram"]
    names["kg"] = names["kilogram"]
    names["g"] = names["gram"]
    names["mg"] = names["milligram"]
    names["watt"] = names["joule"] / names["second"]
    names["newton"] = names["joule"] / names["meter"]
    names["pascal"] = names["newton"] / names["m2"]
    names["bar"] = 100000 * names["pascal"]
    names["atmosphere"] = 101325 * names["pascal"]


def _electromagnetic(names: dict[str, float]) -> None:
    """Current, potential, resistance, capacitance, flux and field, and what they derive."""
    names["ampere"] = names["coulomb"] / names["second"]
    names["milliampere"] = 1.0e-3 * names["ampere"]
    names["microampere"] = 1.0e-6 * names["ampere"]
    names["nanoampere"] = 1.0e-9 * names["ampere"]
    names["megavolt"] = names["megaelectronvolt"] / names["eplus"]
    names["kilovolt"] = 1.0e-3 * names["megavolt"]
    names["volt"] = 1.0e-6 * names["megavolt"]
    names["ohm"] = names["volt"] / names["ampere"]
    names["farad"] = names["coulomb"] / names["volt"]
    names["millifarad"] = 1.0e-3 * names["farad"]
    names["microfarad"] = 1.0e-6 * names["farad"]
    names["nanofarad"] = 1.0e-9 * names["farad"]
    names["picofarad"] = 1.0e-12 * names["farad"]
    names["weber"] = names["volt"] * names["second"]
    names["tesla"] = names["volt"] * names["second"] / names["meter2"]
    names["gauss"] = 1.0e-4 * names["tesla"]
    names["kilogauss"] = 1.0e-1 * names["tesla"]
    names["henry"] = names["weber"] / names["ampere"]
    names["kelvin"] = 1.0
    names["mole"] = 1.0


def _activity_and_light(names: dict[str, float]) -> None:
    """Activity, absorbed dose, luminous intensity and the miscellany the header adds."""
    names["becquerel"] = 1.0 / names["second"]
    names["curie"] = 3.7e10 * names["becquerel"]
    names["kilobecquerel"] = 1.0e3 * names["becquerel"]
    names["megabecquerel"] = 1.0e6 * names["becquerel"]
    names["gigabecquerel"] = 1.0e9 * names["becquerel"]
    names["millicurie"] = 1.0e-3 * names["curie"]
    names["microcurie"] = 1.0e-6 * names["curie"]
    for symbol, full in (
        ("Bq", "becquerel"),
        ("kBq", "kilobecquerel"),
        ("MBq", "megabecquerel"),
        ("GBq", "gigabecquerel"),
        ("Ci", "curie"),
        ("mCi", "millicurie"),
        ("uCi", "microcurie"),
    ):
        names[symbol] = names[full]
    names["gray"] = names["joule"] / names["kilogram"]
    names["kilogray"] = 1.0e3 * names["gray"]
    names["milligray"] = 1.0e-3 * names["gray"]
    names["microgray"] = 1.0e-6 * names["gray"]
    names["candela"] = 1.0
    names["lumen"] = names["candela"] * names["steradian"]
    names["lux"] = names["lumen"] / names["meter2"]
    names["perCent"] = 0.01
    names["perThousand"] = 0.001
    names["perMillion"] = 0.000001


def _system(millimeter: float, nanosecond: float, mev: float, planck: float) -> dict[str, float]:
    """Every constant of one system of units, from the four bases it is built on."""
    names: dict[str, float] = {}
    names["pi"] = 3.14159265358979323846
    names["twopi"] = 2 * names["pi"]
    names["halfpi"] = names["pi"] / 2
    names["pi2"] = names["pi"] * names["pi"]
    _length(names, millimeter)
    _angle_time_charge(names, nanosecond)
    _energy_and_mass(names, mev)
    _electromagnetic(names)
    _activity_and_light(names)
    _particles(names, planck)
    _field(names)
    _conditions(names)
    return names


def _namespace(name: str, names: dict[str, float]) -> Any:
    """One system as a namespace does: its name, none of its own, and the constants on it."""
    made = type(name, (), names)
    made.__doc__ = f"``{name}``: ROOT's constants in that system of units."
    return made


#: ROOT's own system: the centimetre, the second and the GeV.
TGeoUnit = _namespace("TGeoUnit", _system(0.1, 1.0e-9, 1.0e-3, 6.62607015e-34))
#: Geant4's: the millimetre, the nanosecond and the MeV, each ten or a billion times larger.
TGeant4Unit = _namespace("TGeant4Unit", _system(1.0, 1.0, 1.0, 6.62606896e-34))

#: The constants this package's own material and element code reads, as ``TGeoUnit`` has them.
AVOGADRO = TGeoUnit.Avogadro
AMU = TGeoUnit.amu
GRAM_PER_CM2 = TGeoUnit.g / TGeoUnit.cm2
FINE_STRUCTURE = TGeoUnit.fine_structure_const
ALPHA_RCL2 = TGeoUnit.alpha_rcl2


def current() -> Any:
    """The system the geometry is in: ``TGeant4Unit`` only if a manager switched to it."""
    from .manager import TGeoManager

    return TGeant4Unit if TGeoManager.GetDefaultUnits() == TGeoManager.kG4Units else TGeoUnit


def lock() -> None:
    """Lock the system of units the way an element's or a material's constructor does.

    ``TGeoElement`` and ``TGeoMaterial`` each end with
    ``TGeoManager::SetDefaultUnits(TGeoManager::GetDefaultUnits())``, which answers the value
    already in force by locking it: once an element or a material exists, the system can only
    be changed by unlocking it first, and a geometry made before that switch keeps the lengths
    it was worked out with.
    """
    from .manager import TGeoManager

    TGeoManager.SetDefaultUnits(TGeoManager.GetDefaultUnits())
