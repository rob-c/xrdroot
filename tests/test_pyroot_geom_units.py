"""``TGeoUnit``, ``TGeant4Unit``, the system of units in force and the lengths it spells.

ROOT has two of them: ``TGeoUnit``, whose centimetre is 1 and whose gram is 624.15… MeV, and
``TGeant4Unit``, whose centimetre is 10 and whose gram is 6.241…e21 MeV. Which one is in force
decides what a material's radiation and interaction lengths mean, and neither may be chosen
once an element or material exists - ``TGeoManager::SetDefaultUnits`` ends the program if it is
asked for the other one then. ROOT 6.40.04's own ``geom/test/test_material_units.cxx`` checks
G4's numbers against PDG's; every figure here is what ROOT 6.40.04 printed for the same
objects, to every digit it printed.
"""

from __future__ import annotations

import pathlib
import re
import sys
from collections.abc import Iterator
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from xrdroot.pyroot.geom import units

#: A number as ROOT's ``printf`` and Python's ``repr`` both spell one.
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|inf)(?:e[-+]\d+)?")


@pytest.fixture(autouse=True)
def units_restored() -> Iterator[None]:
    """Each test starts in ROOT's own units, unlocked, as a fresh process does, and leaves them
    so: the setting is the module's, not the geometry's, so a test that switches it would
    otherwise decide for every test after it."""
    from xrdroot.pyroot.geom import manager

    root = manager.TGeoManager.kRootUnits

    def settle() -> None:
        manager._SETTINGS.update(units=root, units_locked=False)

    settle()
    yield
    settle()


def alike(ours: float, roots: str) -> None:
    """ROOT's own print of the number, to the digits it printed: 17 significant ones, which
    every machine's ``log`` and ``exp`` agree on here; the rest is the last-place rounding of a
    glibc that is not this one's."""
    assert float(NUMBER.findall(f"{ours:.17g}")[0]) == pytest.approx(
        float(roots), rel=5e-16, abs=0.0
    )


# -- the two systems ---------------------------------------------------------------------------


def test_each_system_is_the_constant_its_header_multiplies() -> None:
    alike(units.TGeoUnit.cm, "1")
    alike(units.TGeoUnit.g, "624.15096471204174122")
    alike(units.TGeoUnit.cm2, "1")
    alike(units.TGeoUnit.joule, "6241509647.1204175949")
    alike(units.TGeant4Unit.cm, "10")
    alike(units.TGeant4Unit.g, "6.2415096471204166369e+21")
    alike(units.TGeant4Unit.cm2, "100")
    alike(units.TGeant4Unit.joule, "6241509647120.4169922")


def test_a_system_derives_the_mass_of_a_nucleon_and_the_fine_structure_from_its_own() -> None:
    """The two headers start from different measurements of the same physics - 0.510998910 MeV
    for the electron in both, but a different classic radius - so a quantity worked out from
    them differs between the systems even where the input reads the same."""
    alike(units.TGeoUnit.amu, "1.0364268824678108279e-21")
    alike(units.TGeoUnit.Avogadro, "6.0221417899999998928e+23")
    alike(units.TGeoUnit.fine_structure_const, "0.0072973512262384061453")
    alike(units.TGeoUnit.alpha_rcl2, "5.7946715103623835951e-28")
    alike(units.TGeant4Unit.amu, "0.010364268824678106451")
    alike(units.TGeant4Unit.fine_structure_const, "0.0072973525367964493099")


def test_the_packages_own_constants_are_root_systems() -> None:
    """``AVOGADRO``, ``AMU``, ``GRAM_PER_CM2`` and the two electromagnetic ones are TGeo's, which
    is the system ROOT's formulas are written in even where a calculation is done in G4's."""
    alike(units.AVOGADRO, "6.0221417899999998928e+23")
    alike(units.AMU, "1.0364268824678108279e-21")
    alike(units.GRAM_PER_CM2, "624.15096471204174122")
    alike(units.FINE_STRUCTURE, "0.0072973512262384061453")
    alike(units.ALPHA_RCL2, "5.7946715103623835951e-28")


# -- which system is in force ------------------------------------------------------------------


def test_the_system_in_force_is_asked_for_by_current() -> None:
    assert units.current() is units.TGeoUnit
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    assert units.current() is units.TGeant4Unit


def test_asking_for_the_units_already_in_force_locks_them() -> None:
    """``SetDefaultUnits`` locks whichever system it is asked for, and ROOT's constructors ask
    for the one in force - so the first element made locks it, and a later change is fatal."""
    assert ROOT.TGeoManager.LockDefaultUnits(True) is False  # nothing has locked them yet
    units.lock()
    assert ROOT.TGeoManager.LockDefaultUnits(True) is True  # it was locked, and stays so


def test_changing_a_locked_system_ends_the_program_and_says_why(
    capsys: pytest.CaptureFixture[str],
) -> None:
    units.lock()
    with pytest.raises(SystemExit):
        ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    said = capsys.readouterr().err
    assert said.startswith("Fatal in <TGeoManager>: ")
    assert "The system of units may only be changed once" in said
    assert "BEFORE any elements and materials are created!" in said


def test_a_locked_system_is_changed_after_unlocking_it() -> None:
    """ROOT's own test does exactly this, and says so in a comment: it unlocks at its own risk
    to check the second system with the same objects."""
    units.lock()
    assert ROOT.TGeoManager.LockDefaultUnits(False) is True
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    assert ROOT.TGeoManager.GetDefaultUnits() == ROOT.TGeoManager.kG4Units
    assert units.current() is units.TGeant4Unit
    assert ROOT.TGeoManager.LockDefaultUnits(True) is False  # it was not locked, and now is


def test_making_an_element_locks_the_units_and_says_so_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ROOT.TGeoManager("g", "units")
    capsys.readouterr()  # the manager's own line, before anything is made of it
    ROOT.TGeoElement("Silicon", "silicon", 14, 28.085)
    assert ROOT.TGeoManager.LockDefaultUnits(True) is True
    assert capsys.readouterr().err == ""


def test_a_switch_to_geant4s_system_is_announced_by_the_manager(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ROOT.TGeoManager("g", "units")
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    assert "Changing system of units to Geant4 units" in capsys.readouterr().err


def test_a_switch_back_to_roots_system_is_announced_too(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Both systems of ROOT's ``SetDefaultUnits`` say which they are changing to, since a
    script that switches twice - out and back - reads both lines."""
    ROOT.TGeoManager("g", "units")
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    capsys.readouterr()
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kRootUnits)
    said = capsys.readouterr().err
    assert "Info in <TGeoManager>: Changing system of units to ROOT units (cm, s, GeV)." in said
    assert ROOT.TGeoManager.GetDefaultUnits() == ROOT.TGeoManager.kRootUnits
    assert units.current() is units.TGeoUnit


def test_a_system_that_is_neither_of_roots_two_is_set_without_a_word(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """ROOT's ``SetDefaultUnits`` announces only the two systems it knows: any other value falls
    past both of its ``else if``s and is stored silently, which is what ours does too."""
    ROOT.TGeoManager("g", "units")
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    capsys.readouterr()
    ROOT.TGeoManager.SetDefaultUnits(7)
    said = capsys.readouterr().err
    assert said == ""
    assert ROOT.TGeoManager.GetDefaultUnits() == 7
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kRootUnits)
    assert ROOT.TGeoManager.GetDefaultUnits() == ROOT.TGeoManager.kRootUnits


# -- the lengths a system spells ---------------------------------------------------------------


LENGTHS = (
    # name, Z, density, root radlen, root intlen, g4 radlen, g4 intlen
    ("Si", 14, 2.329, "9.3536090306327466", "45.772923023754629",
     "93.536090394212437", "457.72923023754629"),
    ("Fe", 26, 7.874, "1.7566576465213248", "16.958919810370734",
     "17.566576525275369", "169.58919810370733"),
    ("U", 92, 18.95, "0.31694818529611868", "11.44731945958053",
     "3.1694819521515001", "114.4731945958053"),
)  # fmt: skip


@pytest.mark.parametrize("row", LENGTHS, ids=[row[0] for row in LENGTHS])
def test_a_materials_lengths_are_the_units_in_force(row: tuple[Any, ...]) -> None:
    """The Geant3 route ``SetRadLen`` takes counts its lengths in TGeo's centimetres and moves
    them into the system in force at the end, so the same material is ten times longer in
    Geant4's - which is what ROOT prints."""
    name, z, density, root_radlen, root_intlen, g4_radlen, g4_intlen = row
    ROOT.TGeoManager("g", "lengths")
    made = ROOT.TGeoMaterial(name, ROOT.gGeoManager.GetElementTable().GetElement(int(z)), density)
    alike(made.GetRadLen(), root_radlen)
    alike(made.GetIntLen(), root_intlen)
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    again = ROOT.TGeoMaterial(
        f"{name}_G4", ROOT.gGeoManager.GetElementTable().GetElement(int(z)), density
    )
    alike(again.GetRadLen(), g4_radlen)
    alike(again.GetIntLen(), g4_intlen)


def test_a_mixtures_lengths_follow_the_same_rule() -> None:
    ROOT.TGeoManager("g", "mixture")
    water = ROOT.TGeoMixture("water", 2, 1.0)
    water.AddElement(1.0, 1.0, 2.0)
    water.AddElement(16.0, 8.0, 1.0)
    alike(water.GetRadLen(), "15.585126145698721")
    alike(water.GetIntLen(), "14.699025234174101")
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    geant4 = ROOT.TGeoMixture("water_g4", 2, 1.0)
    geant4.AddElement(1.0, 1.0, 2.0)
    geant4.AddElement(16.0, 8.0, 1.0)
    alike(geant4.GetRadLen(), "155.8512614769877")
    alike(geant4.GetIntLen(), "146.99025234174101")


# -- Geant4's own route, which is not SetRadLen's ----------------------------------------------


def test_a_mixtures_derived_quantities_are_geant4s_route_not_geant3s() -> None:
    """``ComputeDerivedQuantities`` counts the atoms per volume and sums Tsai's cross-section,
    where ``AddElement`` summed Geant3's formula over the whole mixture: the same water is
    35.7586 cm one way and 36.0830 cm the other, and ROOT has both."""
    ROOT.TGeoManager("g", "derived")
    table = ROOT.gGeoManager.GetElementTable()
    water = ROOT.TGeoMixture("water", 2, 1.0)
    water.AddElement(table.GetElement(1), 2)
    water.AddElement(table.GetElement(8), 1)
    alike(water.GetRadLen(), "35.758566874045264683")
    alike(water.GetIntLen(), "75.516723977091743336")
    water.ComputeDerivedQuantities()
    alike(water.GetRadLen(), "36.083000716247553896")
    alike(water.GetIntLen(), "75.516729284568782532")


def test_a_mixture_derived_in_geant4s_units_is_ten_times_the_metric_one() -> None:
    """Geant4's Tsai factor is a square millimetre's worth, a hundred times TGeo's square
    centimetre's, and both are divided by the system's own squared centimetre - so the sum is
    the same number in either, and only the length's unit, ten, differs."""
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    ROOT.TGeoManager("g", "derived-g4")
    table = ROOT.gGeoManager.GetElementTable()
    water = ROOT.TGeoMixture("water", 2, 1.0)
    water.AddElement(table.GetElement(1), 2)
    water.AddElement(table.GetElement(8), 1)
    alike(water.GetRadLen(), "357.58566883327939")
    alike(water.GetIntLen(), "755.16723977091738")
    water.ComputeDerivedQuantities()
    alike(water.GetRadLen(), "360.82994245419854451")
    alike(water.GetIntLen(), "755.16729284568782532")


def test_elements_made_before_a_switch_leave_a_derived_length_a_hundred_times_too_long() -> None:
    """ROOT's own inconsistency, kept: an element made in TGeo's units carries Tsai's factor in
    square centimetres, and ``ComputeRadiationLength`` in Geant4's units divides it by the square
    millimetre anyway - so the radiation length comes out a hundred times too long. The
    interaction length is unaffected, since it never uses that factor."""
    ROOT.TGeoManager("g", "derived-mixed")
    table = ROOT.gGeoManager.GetElementTable()
    water = ROOT.TGeoMixture("water", 2, 1.0)
    water.AddElement(table.GetElement(1), 2)
    water.AddElement(table.GetElement(8), 1)
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    water.ComputeDerivedQuantities()
    alike(water.GetRadLen(), "36083.000716247559")
    alike(water.GetIntLen(), "755.16729284568783")


def test_a_single_elements_derived_lengths_are_the_elements_tsai_factor(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Silicon on its own: 9.370 cm, which is also PDG's figure for it, where the atom counts of
    a mixture that is not all one thing would be summed. The half-weight mixture says so."""
    ROOT.TGeoManager("g", "single")
    capsys.readouterr()  # the manager's own line, before anything is made of it
    silicon = ROOT.gGeoManager.GetElementTable().GetElement(14)
    alone = ROOT.TGeoMixture("byel", 1, 2.329)
    alone.AddElement(silicon, 1.0)
    alone.ComputeDerivedQuantities()
    alike(alone.GetRadLen(), "9.3701398404675213527")
    alike(alone.GetIntLen(), "45.772928107912932205")
    half = ROOT.TGeoMixture("half", 1, 2.329)
    half.AddElement(silicon, 0.5)
    half.ComputeDerivedQuantities()
    alike(half.GetRadLen(), "18.740279680935042705")
    alike(half.GetIntLen(), "91.54585621582586441")
    assert capsys.readouterr().err == (
        "Warning in <TGeoMixture::ComputeDerivedQuantities>: Mixture half: sum of weights is: 0.5\n"
    )


def test_an_empty_mixture_has_no_length_at_all_which_root_calls_double_max() -> None:
    """``ComputeRadiationLength`` answers ``DBL_MAX`` for a mixture nothing radiates in, where
    ``SetRadLen`` answers ``TGeoMaterial::kBig``, 1e30. Two ROOT sources chose differently."""
    ROOT.TGeoManager("g", "empty")
    nothing = ROOT.TGeoMixture("empty", 0, 1.0)
    nothing.ComputeDerivedQuantities()
    assert nothing.GetRadLen() == sys.float_info.max
    assert nothing.GetIntLen() == sys.float_info.max
    vacuum = ROOT.TGeoMaterial("vac", 0.0, 0.0, 1e-16)
    assert vacuum.GetRadLen() == pytest.approx(1e30, rel=1e-16)
    assert vacuum.GetIntLen() == pytest.approx(1e30, rel=1e-16)


def test_an_elements_coulomb_and_tsai_factors_are_what_they_were_when_it_was_made() -> None:
    """ROOT stores them on the element in its constructor, so switching the system afterwards
    leaves them alone - only an element made in the new one is worked out with its constants."""
    ROOT.TGeoManager("g", "frozen")
    silicon = ROOT.gGeoManager.GetElementTable().GetElement(14)
    alike(silicon.GetfCoulomb(), "0.01243439321385044101")
    alike(silicon.GetfRadTsai(), "2.1370546205956921417e-24")
    ROOT.TGeoManager.LockDefaultUnits(False)
    ROOT.TGeoManager.SetDefaultUnits(ROOT.TGeoManager.kG4Units)
    alike(silicon.GetfCoulomb(), "0.01243439321385044101")
    alike(silicon.GetfRadTsai(), "2.1370546205956921417e-24")
    iron = ROOT.TGeoElement("Fe", "iron", 26, 55.854)
    alike(iron.GetfCoulomb(), "0.041973398173470691241")
    alike(iron.GetfRadTsai(), "6.7010837207067770732e-22")


def test_an_element_with_no_nucleus_radiates_not_at_all() -> None:
    """``_tsai`` has no logarithm of zero to take, and ROOT's ``Z <= 4`` table has no row for
    it: a bare name is a zero-charge element, and both factors are nothing."""
    nothing = ROOT.TGeoElement("nothing", "no nucleus at all")
    assert nothing.GetfCoulomb() == 0.0
    assert nothing.GetfRadTsai() == 0.0
    hydrogen = ROOT.gGeoManager.GetElementTable().GetElement(1) if ROOT.gGeoManager else None
    if hydrogen is not None:
        assert hydrogen.GetfRadTsai() != 0.0


def test_a_material_of_vacuum_keeps_the_lengths_it_was_given_or_answers_they_are_endless() -> None:
    """A material with no nucleus in it is vacuum: asked for its lengths, ROOT ignores a
    positive one and answers ``kBig``, and keeps a negative one's size as it stands."""
    ROOT.TGeoManager("g", "vacuum")
    given = ROOT.TGeoMaterial("thin", 0.0, 0.0, 1e-16, 0.1, 0.2)
    assert given.GetRadLen() == given.GetIntLen() == pytest.approx(1e30, rel=1e-16)
    kept = ROOT.TGeoMaterial("kept", 0.0, 0.0, 1e-16)
    kept.SetRadLen(-0.1, -0.2)
    assert (kept.GetRadLen(), kept.GetIntLen()) == (pytest.approx(0.1), pytest.approx(0.2))


def test_lengths_too_small_for_a_vacuum_are_refused_with_their_numbers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ROOT.TGeoManager("g", "vacuum")
    thin = ROOT.TGeoMaterial("thin", 0.0, 0.0, 1e-16)
    capsys.readouterr()  # the manager's own line, before anything is made of it
    thin.SetRadLen(-1e6, 0.0)
    assert capsys.readouterr().err == (
        "Error in <TGeoMaterial::SetRadLen>: Material thin: user values taken for vacuum: "
        "radlen=1e+06 or intlen=0 - too small\n"
    )


def test_the_units_module_is_where_the_headers_are_read_from() -> None:
    """Every name the two headers declare is on the two classes, and the module says which."""
    assert pathlib.Path(units.__file__).name == "units.py"
    assert "TGeoUnit" in units.__all__ and "TGeant4Unit" in units.__all__
    assert units.TGeoUnit.electron_mass_c2 > 0.0
    assert units.TGeoUnit.k_Boltzmann > 0.0
    assert units.TGeoUnit.STP_Temperature > 0.0
