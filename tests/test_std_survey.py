"""``tools/std_survey.py``: which of C++'s standard library a corpus uses, and which are here."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tools import std_survey

#: A program that uses two names this project answers and one it does not, spelled twice.
USES = """
#include <vector>
#include <string_view>
std::vector<int> v;
std::vector<int> w;
std::string_view sv;
std::format("{}", 1);
std::format("{}", 2);
"""


def test_a_survey_counts_each_use_and_the_files_each_name_is_used_in(tmp_path: Path) -> None:
    """Two files use ``std::vector``; one of them also uses ``std::format``, twice."""
    (tmp_path / "a.cpp").write_text(USES)
    (tmp_path / "b.h").write_text("#include <vector>\nstd::vector<int> *p;\n")
    (tmp_path / "notes.txt").write_text("std::format is not in this file\n")
    names, name_files, headers, header_files = std_survey.scan([tmp_path])
    assert names["vector"] == 3 and names["format"] == 2
    assert name_files["vector"] == 2 and name_files["format"] == 1
    assert headers["vector"] == 2 and header_files["vector"] == 2
    assert "is" not in names  # a text file is never read


def test_the_names_this_project_answers_are_the_ones_a_translation_has() -> None:
    """The names the survey treats as provided are the runtime's, the translator's and the
    standard's traits - so a gap is a name no translated program has."""
    provided = std_survey.provided_names()
    assert {"vector", "string", "cout", "sqrt", "int32_t", "is_same_v", "optional"} <= provided
    assert "format" not in provided and "ranges" not in provided


def test_the_report_lists_the_worst_gaps_first_and_the_headers_after_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The names used in the most files come first, and ``--missing`` leaves the rest out."""
    (tmp_path / "a.cpp").write_text(USES)
    (tmp_path / "b.cpp").write_text(USES)
    (tmp_path / "c.cpp").write_text("std::vector<int> v;\n")
    assert std_survey.main([str(tmp_path), "--missing", "--top", "3"]) == 0
    report = capsys.readouterr().out
    lines = report.splitlines()
    assert lines[0].split() == ["files", "uses", "state", "name"]
    assert lines[2].split() == ["2", "4", "MISSING", "format"]
    assert "provided" not in report
    assert "names: 3 distinct, 1 missing" in report
    assert "headers included: 2 distinct, 4 files" in report


def test_a_baseline_is_what_is_missing_and_a_ratchet_fails_when_it_grows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The JSON a survey writes is the baseline; a later run that uses a missing name in more
    files, or a new one, fails - and one that closed a gap fails until the baseline is updated."""
    one = tmp_path / "one"
    one.mkdir()
    (one / "a.cpp").write_text(USES)
    (one / "b.cpp").write_text("std::format(\"x\");\n")  # two files: a gap the ratchet keeps
    base = tmp_path / "base.json"
    assert std_survey.main([str(one), "--json", str(base)]) == 0
    written = json.loads(base.read_text())
    assert written == {"format": {"files": 2}}

    assert std_survey.main([str(one), "--ratchet", str(base)]) == 0
    (one / "c.cpp").write_text("std::format(\"y\");\nstd::ranges::all_of;\n")
    (one / "d.cpp").write_text("std::ranges::all_of;\n")
    capsys.readouterr()
    assert std_survey.main([str(one), "--ratchet", str(base)]) == 1
    said = capsys.readouterr().out
    assert "format: used in 3 files, was 2" in said
    assert "ranges: missing and new, used in 2 files" in said


def test_a_gap_that_closed_is_reported_until_the_baseline_drops_it() -> None:
    """A name the baseline calls missing and the survey now provides is a stale baseline."""
    before = {"format": {"files": 3}, "vector": {"files": 9}}
    after = {"vector": {"files": 9}}
    dropped = std_survey.lost(before, after)
    assert dropped == ["format: no longer missing - drop it from the baseline"]
    assert std_survey.lost(before, before) == []


def test_a_name_in_only_a_few_files_is_left_out_of_the_baseline() -> None:
    """A single experiment - a comment, a ``#if`` branch - does not fail a ratchet."""
    found = std_survey.baseline({"format": 1, "ranges": 3, "__1": 9}, set())
    assert found == {"ranges": {"files": 3}}
