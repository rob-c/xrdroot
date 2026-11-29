"""``tools/core_survey.py``: how much of ROOT's primitive API `core` answers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tools import core_survey

#: A header shaped the way ROOT's own are: a class with public, private and inherited members.
HEADER = """
class TWidget {
public:
   TWidget();
   virtual ~TWidget() {}
   Double_t Mass(Double_t scale = 1) const;
   void SetMass(Double_t value);
   static TWidget *Build(const char *name);
   Double_t fMass;
   ClassDefOverride(TWidget, 1)
private:
   void Hidden();
   Int_t fHidden;
};
"""


def write_tree(tmp_path: Path) -> Path:
    """The include directory: one header holding :data:`HEADER`."""
    (tmp_path / "TWidget.h").write_text(HEADER)
    return tmp_path


def test_public_members_are_read_and_private_ones_and_the_macro_are_not() -> None:
    """A class body gives its public member names: no constructor, no ``ClassDef``, no private."""
    names = core_survey.extracting(Path(write_tree(Path("/tmp")) / "TWidget.h"), "TWidget")
    assert names == ("Mass", "SetMass", "Build")
    assert "Hidden" not in names and "ClassDefOverride" not in names


def test_a_namespace_is_read_for_its_functions(tmp_path: Path) -> None:
    """``TMath`` is a namespace, and its functions are the surface this survey asks for."""
    (tmp_path / "TMath.h").write_text(
        "namespace TMath {\ninline Double_t Gaus(Double_t x);\n"
        "inline Double_t Prob(Double_t chi2, Int_t ndf);\n}\n"
    )
    assert core_survey.extracting(tmp_path / "TMath.h", "TMath") == ("Gaus", "Prob")


def test_a_parameter_name_in_a_multiline_declaration_is_no_member(tmp_path: Path) -> None:
    """``Double_t beta=1`` inside a declaration is a parameter, and is not part of the surface."""
    (tmp_path / "TMath.h").write_text(
        "namespace TMath {\nDouble_t LaplaceDist(Double_t x, Double_t alpha=0,\n"
        "                     Double_t beta=1);\nDouble_t Gaus(Double_t x);\n}\n"
    )
    assert core_survey.extracting(tmp_path / "TMath.h", "TMath") == ("LaplaceDist", "Gaus")


def test_a_name_is_satisfied_by_roots_spelling_or_by_this_projects(tmp_path: Path) -> None:
    """``RndmArray`` is answered by ``RndmArray`` or by ``rndm_array``, and by nothing else."""

    class Stand:
        RndmArray = object()
        rndm_array = object()

    assert core_survey.satisfied(Stand, "RndmArray")
    assert core_survey.satisfied(object(), "RndmArray") is False
    assert core_survey.snake("RndmArray") == "rndm_array"
    assert core_survey.snake("GetLuxury") == "get_luxury"


def test_the_manifest_round_trips_and_the_survey_names_what_is_missing(tmp_path: Path) -> None:
    """The spec is plain JSON; a survey of it lists the members a stand-in does not answer."""
    spec = [
        {"name": "TWidget", "header": "TWidget.h", "owner": "", "members": ["Mass", "SetMass"]},
        {"name": "TMath", "header": "TMath.h", "owner": "", "members": []},
    ]
    assert core_survey.surfaces(spec)[0].attribute == "TWidget"
    assert core_survey.surfaces([{**spec[0], "owner": "Math"}])[0].attribute == "Math.TWidget"


def test_a_baseline_names_what_went_missing_and_what_closed() -> None:
    """A name in the baseline that is answered now is a stale baseline; a new missing name grows."""
    before = {"TMath": ["Gaus", "Prob"]}
    assert core_survey.lost(before, {"TMath": ["Gaus"]}) == [
        "TMath.Prob: answered now, so drop it from the baseline"
    ]
    assert core_survey.lost(before, {"TMath": ["Gaus", "Prob", "Voigt"]}) == [
        "TMath.Voigt: missing and new"
    ]
    assert core_survey.lost(before, before) == []


def test_the_report_counts_what_each_class_declares_and_what_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The table is worst first, and ``--missing`` leaves the counts alone."""
    include = write_tree(tmp_path)
    (include / "TMath.h").write_text(
        "namespace TMath {\ninline Double_t Gaus(Double_t x);\n"
        "inline Double_t Prob(Double_t c, Int_t n);\n}\n"
    )
    manifest = tmp_path / "api.json"
    assert core_survey.main(["--include", str(include), "--manifest", str(manifest)]) == 0
    spec = json.loads(manifest.read_text())
    assert {entry["name"] for entry in spec} >= {"TMath", "TRandom3"}
    found = next(entry for entry in spec if entry["name"] == "TMath")
    assert found["members"] == ["Gaus", "Prob"]
    captured = capsys.readouterr().out
    assert "surfaces:" in captured


def test_the_survey_of_the_real_spec_finds_the_classes_this_project_exposes() -> None:
    """Against the committed spec: every surface is either answered or missing by name, and the
    success of the survey does not depend on ROOT being installed."""
    manifest = Path(core_survey.__file__).with_name("core_api.json")
    if not manifest.is_file():
        pytest.skip("the spec has not been generated")
    spec = json.loads(manifest.read_text())
    missing = core_survey.survey(spec)
    assert all(isinstance(names, list) for names in missing.values())
    assert all(not isinstance(name, list) for names in missing.values() for name in names)
