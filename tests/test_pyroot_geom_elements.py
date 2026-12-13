"""``TGeoElementTable``, its radionuclides and the materials made of them, as ROOT 6.40.04 has them.

``data/geo-materials.C`` makes one of everything, and ``data/geo-materials.txt`` is what ROOT
printed for it; the rest are the corners that macro does not reach.
"""

from __future__ import annotations

import hashlib
import math
import pathlib
import re
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from pyrootsupport import expect
from refmachine import ORACLES_MACHINE

NUMBER = re.compile(r"[-+]?\d+\.?\d*(?:e[-+]\d+)?")


def alike(said: str, roots: str) -> bool:
    """The same text, to the digit where ROOT printed it. Elsewhere the concentration left of a
    nuclide, 9e-10, is what remains of terms of 1 whose ``exp`` is another C library's: their
    last places, 1e-16 each, are the seventh digit of it."""
    if ORACLES_MACHINE:
        return said == roots
    ours, theirs = NUMBER.findall(said), NUMBER.findall(roots)
    return NUMBER.sub("#", said) == NUMBER.sub("#", roots) and [
        float(number) for number in ours
    ] == pytest.approx([float(number) for number in theirs], rel=1e-11, abs=1e-15)


@pytest.fixture
def table() -> Any:
    ROOT.TGeoManager("g", "elements")
    return ROOT.gGeoManager.GetElementTable()


@pytest.mark.parametrize("name", ["materials", "nuclides"])
def test_elements_nuclides_and_materials_print_as_root_prints_them(
    name: str, capfd: pytest.CaptureFixture[str]
) -> None:
    ROOT.gROOT.ProcessLine(f".L {DATA / f'geo-{name}.C'}")
    capfd.readouterr()
    ROOT.gROOT.ProcessLine(f"geo_{name}()")
    assert alike(capfd.readouterr().out, (DATA / f"geo-{name}.txt").read_text())


def test_what_is_wrong_with_a_nuclide_or_a_material_is_said_as_root_says_it(
    capfd: pytest.CaptureFixture[str],
) -> None:
    ROOT.gROOT.ProcessLine(f".L {DATA / 'geo-nuclides.C'}")
    ROOT.gROOT.ProcessLine("geo_nuclides()")
    said = [line for line in capfd.readouterr().err.splitlines() if "created" not in line]
    assert said == (DATA / "geo-nuclides.err").read_text().splitlines()


def test_the_radionuclides_are_exported_byte_for_byte_as_root_exports_them(
    table: Any, tmp_path: pathlib.Path, capfd: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out.txt"
    table.ExportElementsRN(str(out))
    assert not out.exists()  # nothing has been read yet
    assert table.HasRNElements() is False and table.CheckTable() is True
    table.ImportElementsRN()
    table.ImportElementsRN()
    table.ExportElementsRN(str(out))
    assert hashlib.sha256(out.read_bytes()).hexdigest() == SHA
    capfd.readouterr()
    table.ExportElementsRN(str(tmp_path / "nowhere" / "out.txt"))
    assert "Cannot open file" in capfd.readouterr().err


#: ``shasum -a 256`` of the file ROOT's own ``ExportElementsRN`` wrote.
SHA = "ff7d8d3a64817cdf17a7e5789bd87e543c5e20dde9224b0462eb663a14e28247"


def test_an_element_is_found_by_symbol_by_name_and_by_number(table: Any) -> None:
    table.BuildDefaultElements()
    expect((table.FindElement("fe").Z(), 26), (table.FindElement("Iron").Z(), 26),
           (table.FindElement("unobtainium"), None), (table.GetElement(-1), None),
           (table.GetElement(113), None), (table.GetNelements(), 113),
           (ROOT.TGeoElement.GetElementTable(), table))  # fmt: skip


def test_an_element_is_added_once_under_its_name(
    table: Any, capfd: pytest.CaptureFixture[str]
) -> None:
    table.AddElement("XX", "NEW", 114, 289, 289.0)
    table.AddElement(ROOT.TGeoElement("YY", "NEWER", 115, 290.0))
    table.AddElement(ROOT.TGeoElement("YY", "AGAIN", 115, 290.0))
    assert "Found element with same name: YY (NEWER)" in capfd.readouterr().err
    table.Print("U")
    assert (table.GetNelements(), capfd.readouterr().out.count("Element: ")) == (115, 2)


def test_an_isotope_is_added_once_under_its_name(
    table: Any, capfd: pytest.CaptureFixture[str]
) -> None:
    first = ROOT.TGeoIsotope("U235", 92, 235, 235.044)
    ROOT.TGeoIsotope("U235", 92, 235, 235.0)
    assert "Isotope with the same name: U235 already in table" in capfd.readouterr().err
    expect((table.FindIsotope("U235"), first), (ROOT.TGeoIsotope().GetZ(), 0))


def test_a_stable_nuclide_prints_no_decays(
    table: Any, capfd: pytest.CaptureFixture[str]
) -> None:
    table.GetElementRN(12, 6).Print()
    said = capfd.readouterr().out
    assert "Hlife=INF" in said and "Decay modes" not in said


def test_a_nuclide_is_asked_for_by_its_numbers_or_its_code(table: Any) -> None:
    carbon = table.GetElementRN(14, 6)
    table.AddElementRN(ROOT.TGeoElementRN(14, 6))  # already there
    expect((table.GetElementRN(60140), carbon), (table.GetElementRN(999, 1), None),
           (table.GetNelementsRN(), 3162), (table.GetElementsRN().GetEntriesFast(), 3162),
           (carbon.AtomicNo(), 6), (carbon.MassNo(), 14), (carbon.IsoNo(), 0),
           (carbon.Level(), 0.0), (carbon.HalfLife(), 1.81e11), (carbon.NatAbundance(), 0.0),
           (carbon.TitleJP(), "0+"), (carbon.Stable(), False),
           (table.GetElementRN(12, 6).GetSpecificActivity(), 0.0))  # fmt: skip


def test_without_a_geometry_there_is_no_table_and_root_complains(
    capfd: pytest.CaptureFixture[str],
) -> None:
    expect((ROOT.TGeoElement.GetElementTable(), None), (ROOT.TGeoIsotope.FindIsotope("U"), None),
           (ROOT.TGeoIsotope("C12", 6, 12, 12.0).GetN(), 12),
           (ROOT.TGeoElementRN(14, 6).CheckDecays(), False))  # fmt: skip
    said = capfd.readouterr().err
    assert said.count("Create a geometry manager first") == 4
    assert "Error in <TGeoElementRN::CheckDecays>: Element table not present" in said


#: What ends ROOT's program, with what it says of each first.
FATAL = (
    (lambda: ROOT.TGeoIsotope("none", 0, 1, 1.0), "Not allowed Z=0 (<1) for isotope: none"),
    (lambda: ROOT.TGeoIsotope("few", 6, 5, 5.0), "Not allowed Z=6 < N=5 for isotope: few"),
    (lambda: _mixed(ROOT.TGeoIsotope("He4", 2, 4, 4.0)), "isotope He4 with different Z"),
    (lambda: ROOT.TGeoMixture("m", 1, 1.0).AddElement(12.0, 6, -1.0), "negative weight -1 to"),
    (lambda: ROOT.TGeoMixture("m", 1, 1.0).AddElement(12.0, 200, 1.0), "element having Z=200"),
    (lambda: _by_weight_and_then_by_atoms(), "by natoms in mixture m after defining elements by"),
)


def _mixed(other: Any) -> None:
    element = ROOT.TGeoElement("H", "hydrogen", 2)
    element.AddIsotope(ROOT.TGeoIsotope("H1", 1, 1, 1.0), 0.5)
    element.AddIsotope(other, 0.5)


def _by_weight_and_then_by_atoms() -> None:
    mixture = ROOT.TGeoMixture("m", 2, 1.0)
    mixture.AddElement(12.0, 6, 1.0)
    mixture.DefineElement(1, 8, 2)


@pytest.mark.parametrize(("call", "said"), FATAL)
def test_what_cannot_be_is_fatal(
    table: Any, call: Any, said: str, capfd: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        call()
    assert said in capfd.readouterr().err


def test_a_vacuum_has_no_cross_section_for_radiating_and_an_element_no_code(table: Any) -> None:
    vacuum = table.GetElement(0)
    vacuum.ComputeDerivedQuantities()
    vacuum.SetDefined()
    expect((vacuum.GetfRadTsai(), 0.0), (vacuum.ENDFCode(), 0), (vacuum.IsDefined(), True),
           (vacuum.IsRadioNuclide(), False), (vacuum.GetSpecificActivity(), 0.0),
           (vacuum.HasIsotopes(), False), (vacuum.GetNisotopes(), 0),
           (vacuum.GetIsotope(0), None), (vacuum.GetRelativeAbundance(0), 0.0))  # fmt: skip


def test_a_chain_that_ends_elsewhere_or_is_empty_has_no_solution(
    table: Any, capfd: pytest.CaptureFixture[str]
) -> None:
    carbon = table.GetElementRN(14, 6)
    solution = ROOT.TGeoBatemanSol(table.GetElementRN(99, 42))
    solution.FindSolution(carbon.Decays())
    assert "Last element in the list must be 42-Mo-099" in capfd.readouterr().err
    solution.FindSolution(ROOT.TObjArray())
    solution.Draw()
    expect((solution.GetNcoeff(), 0), (ROOT.TGeoBatemanSol().GetNcoeff(), 0),
           (ROOT.gPad.GetListOfPrimitives().GetSize() if ROOT.gPad else 0, 0))  # fmt: skip


def test_two_stable_ends_of_a_chain_have_no_solution(
    table: Any, capfd: pytest.CaptureFixture[str]
) -> None:
    """Parted by a thousandth of nothing they are the same still, which ROOT says it divides by."""
    table.ImportElementsRN()
    channel = ROOT.TGeoDecayChannel(2, 0, 100.0, 1.0)
    channel.SetParent(table.GetElementRN(1, 1))
    channel.SetDaughter(table.GetElementRN(2, 1))
    chain = ROOT.TObjArray()
    chain.Add(channel)
    assert ROOT.TGeoBatemanSol(chain).GetNcoeff() == 0
    assert "pdlambda=0 !!!" in capfd.readouterr().err


def test_nuclides_of_one_half_life_are_parted_by_a_thousandth(table: Any) -> None:
    table.ImportElementsRN()
    first, second = (ROOT.TGeoElementRN(a, 6, 0, 0.0, 0.0, 10.0) for a in (14, 15))
    first.AddDecay(2, 0, 100.0, 1.0)
    second.AddDecay(2, 0, 100.0, 1.0)
    first.Decays().At(0).SetDaughter(second)
    solution = ROOT.TGeoBatemanSol(first.Decays())
    amount, rate = np.zeros(1), np.zeros(1)
    solution.GetCoeff(1, amount, rate)
    assert rate[0] == pytest.approx(1.001 * math.log(2) / 10)
    assert solution.Concentration(10.0) == pytest.approx(0.5 * math.log(2), rel=1e-3)


def test_a_solution_is_drawn_over_the_range_set_for_it(table: Any) -> None:
    solution = ROOT.TGeoBatemanSol(table.GetElementRN(14, 6))
    solution.SetRange(1.0, 5.0)
    ROOT.TCanvas("c", "c")
    solution.Draw()
    drawn = ROOT.gPad.GetPrimitive("conc6-C-014")
    assert (drawn.GetXmin(), drawn.GetXmax(), drawn.GetMinimumStored()) == (1.0, 5.0, 1e-3)
    ROOT.TGeoElemIter(table.GetElementRN(14, 6)).Print()


def test_a_mixture_says_its_parts_and_evolves_into_what_they_are(table: Any) -> None:
    water = ROOT.TGeoMixture("water", 2, 1.0)
    assert water.DecayMaterial(1.0) is water
    water.AddElement(table.GetElement(8), 1)
    water.AddElement(table.GetElement(1), 0)
    expect((water.GetAmixt().tolist(), [15.9994, 1.00794]), (water.GetZmixt().tolist(), [8.0, 1.0]),
           (water.GetWmixt().tolist(), [1.0, 0.0]), (water.GetA(), 15.9994))  # fmt: skip
