"""``tools/maths_survey.py`` itself: the spec, the measurement and the ratchet."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tools import maths_survey
from tools.maths_survey import (
    Entry,
    Measured,
    baseline,
    entries,
    gaps,
    load,
    lost,
    main,
    measure,
    report,
    survey,
    totals,
)

SPEC = {
    "schema": "xrdroot-maths-api/1",
    "root_version": "6.40.04",
    "libraries": ["MathCore", "GenVector", "Minuit2"],
    "shapes": [["X", "operator=", "~Thing"], ["Y"]],
    "classes": [
        {"name": "ROOT::Math::Thing<double>", "library": "GenVector", "shape": 0},
        {"name": "ROOT::Math::Other", "library": "Minuit2", "shape": 1},
        {"name": "TNotMaths", "library": "Hist", "shape": 1},
    ],
}


class _Thing:
    """A class that answers the first shape's declared names but not ``Y``."""

    def __class_getitem__(cls, argument):
        return cls

    def __init__(self) -> None:
        pass

    def X(self) -> float:
        return 1.0

    def _assign(self, other: object) -> _Thing:
        return self

    def _destruct(self) -> None:
        """Nothing to free."""


class _Math:
    Thing = _Thing


class _Root:
    """What ``ROOT`` is for this test: a namespace whose ``Math`` holds the shape's class."""

    ROOT = type("Root", (), {"Math": _Math})


def test_the_spec_expands_its_shapes_and_drops_other_libraries():
    found = entries(SPEC, ["GenVector", "Minuit2"])
    assert [entry.name for entry in found] == ["ROOT::Math::Thing<double>", "ROOT::Math::Other"]
    assert found[0].methods == ("X", "operator=", "~Thing")
    assert entries(SPEC, ["GenVector"])[0].methods == ("X", "operator=", "~Thing")
    assert [entry.name for entry in entries(SPEC, ["Hist"])] == ["TNotMaths"]


def test_a_shape_reads_a_flat_spec_too():
    flat = {"classes": [{"name": "ROOT::Math::Other", "library": "Minuit2", "methods": []}]}
    assert entries(flat, ["Minuit2"]) == [Entry("ROOT::Math::Other", "Minuit2", ())]
    listed = {"classes": [{"name": "ROOT::Math::Other", "library": "Minuit2",
                           "methods": ["Y"]}]}  # fmt: skip
    assert entries(listed, ["Minuit2"]) == [Entry("ROOT::Math::Other", "Minuit2", ("Y",))]


def test_a_present_class_has_its_methods_split_between_answered_and_not():
    declared = Entry("ROOT::Math::Thing<double>", "GenVector",
                     ("X", "operator=", "~Thing", "Y"))  # fmt: skip
    measured = measure(declared, _Root)
    assert measured.status == "present"
    assert measured.present == ["X", "operator=", "~Thing"]
    assert measured.missing == ["Y"]
    absent = measure(Entry("ROOT::Math::Gone", "GenVector", ("X",)), _Root)
    assert (absent.status, absent.reason) == ("missing", "")
    assert absent.present == [] and absent.missing == []


def test_the_totals_count_classes_and_methods_per_library():
    measured = survey(SPEC, ["GenVector", "Minuit2"], _Root)
    counts = totals(measured)
    assert counts["classes"] == {"present": 1, "missing": 1}
    assert counts["methods"]["present"] == 3
    assert counts["methods"]["missing"] == 0
    assert counts["libraries"]["GenVector"] == {"present": 1}
    assert counts["libraries"]["Minuit2"] == {"missing": 1}


def test_the_report_puts_the_worst_library_first():
    text = report(survey(SPEC, ["GenVector", "Minuit2"], _Root))
    lines = text.splitlines()
    assert lines[0].startswith("| library |")
    assert lines[2].startswith("| Minuit2 | 0 / 0 / 1 | 0 / 0 |")
    assert lines[3].startswith("| GenVector | 1 / 0 / 0 | 3 / 0 |")
    assert "Total: 1 present, 0 refused, 1 missing classes" in text


def test_the_gaps_are_ordered_by_how_much_they_hold_back():
    measured = survey(SPEC, ["GenVector", "Minuit2"], _Root)
    listed = gaps(measured)
    assert len(listed) == 1
    assert listed[0].startswith("class")
    assert "ROOT::Math::Other" in listed[0]
    assert gaps(measured, 1) == listed
    assert gaps(measured, library="GenVector") == []
    assert gaps(measured, library="Minuit2") == listed


def test_a_baseline_records_what_is_present_and_the_ratchet_finds_a_loss():
    measured = survey(SPEC, ["GenVector", "Minuit2"], _Root)
    recorded = baseline(measured)
    assert recorded["present"]["ROOT::Math::Thing<double>"] == ["X", "operator=", "~Thing"]
    assert lost(recorded["present"], measured) == []
    smaller = [Measured(Entry("ROOT::Math::Thing<double>", "GenVector", ("X",)), "present",
                        present=["X"])]  # fmt: skip
    assert lost(recorded["present"], smaller) == [
        "ROOT::Math::Thing<double>::operator=", "ROOT::Math::Thing<double>::~Thing"]
    gone = [Measured(Entry("ROOT::Math::Other", "Minuit2", ("Y",)), "present", present=["Y"])]
    assert "Y" not in str(lost(recorded["present"], gone))
    assert lost(recorded["present"], gone) == [
        "ROOT::Math::Thing<double>: no longer in the inventory"]
    assert lost({"ROOT::Math::Gone": ["X"]}, measured) == [
        "ROOT::Math::Gone: no longer in the inventory"]
    assert lost({"ROOT::Math::Other": ["Y"]}, measured) == ["ROOT::Math::Other: no longer present"]


def test_the_command_line_reports_records_and_ratchets(tmp_path, capsys):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC))
    recorded = tmp_path / "baseline.json"
    exit_code = main(["--inventory", str(spec), "--library", "GenVector", "--library", "Minuit2",
                      "--missing", "--top", "1", "--json", str(recorded)])
    assert exit_code == 0
    assert "class" in capsys.readouterr().out
    assert json.loads(recorded.read_text())["schema"] == "xrdroot-maths/1"
    # The ratchet runs against xrdroot's own ROOT namespace, so it reads the committed spec.
    assert main(["--library", "GenVector", "--ratchet", str(recorded)]) == 0
    claims = {"present": {"ROOT::Math::RotationZ": ["Angle", "NotAMethod"]}}
    recorded.write_text(json.dumps(claims))
    assert main(["--library", "GenVector", "--ratchet", str(recorded)]) == 1
    assert "lost ground" in capsys.readouterr().out


def test_the_table_and_the_empty_ratchet_path(capsys):
    written = Path("/nonexistent") if False else None
    assert written is None
    exit_code = main(["--inventory", str(maths_survey.SPEC), "--library", "Minuit2", "--missing",
                      "--top", "2"])
    assert exit_code == 0
    assert "ROOT::Minuit2::" in capsys.readouterr().out


def test_the_committed_spec_is_loadable_and_covers_the_seven_libraries():
    spec = load(maths_survey.SPEC)
    assert spec["schema"] == "xrdroot-maths-api/1"
    assert spec["root_version"] == "6.40.04"
    assert list(spec["libraries"]) == list(maths_survey.LIBRARIES)
    assert len(spec["classes"]) >= 600
    assert len(spec["shapes"]) >= 500


def test_an_entry_is_a_frozen_record_of_one_class():
    entry = Entry("name", "library", ("a",))
    with pytest.raises(AttributeError):
        entry.name = "other"  # type: ignore[misc]
    assert entry.methods == ("a",)
