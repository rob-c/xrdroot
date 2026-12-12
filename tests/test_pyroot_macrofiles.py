"""Macros that are not where they are looked for: ROOT says so, hands an error back, goes on.

The messages, the values and the errors are ROOT 6.40.04's for the same calls.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell


@pytest.fixture(autouse=True)
def _looked_for_here(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ROOT.gROOT, "_macro_path", ".:macros")


@pytest.mark.parametrize(
    ("called", "spec", "by", "value", "error"),
    [
        (ROOT.gROOT.Macro, "nofile.C", "TROOT::Macro", 0, 3),
        (ROOT.gROOT.Macro, "nofile.C+(1,2)", "TROOT::Macro", 0, 3),
        (ROOT.gROOT.LoadMacro, "nofile.C+", "TROOT::LoadMacro", -1, 3),
        (ROOT.gROOT.ProcessLine, ".x nofile.C(3)", "TApplication::ExecuteFile", 0, 1),
        (ROOT.gROOT.ProcessLine, ".L nofile.C", "TRint::ProcessLine", 0, 7),
        (ROOT.gInterpreter.ExecuteMacro, "nofile.C", "TApplication::ExecuteFile", 0, 1),
    ],
)
def test_a_macro_that_is_not_there_is_said_not_to_be(
    called: Any, spec: str, by: str, value: int, error: int, capsys: pytest.CaptureFixture[str]
) -> None:
    given = Cell(7)
    assert (called(spec, given), given.value) == (value, error)
    said = f"Error in <{by}>: macro nofile.C not found in path .:macros\n"
    assert capsys.readouterr() == ("", said)
    assert called(spec) == value  # a caller that gave nowhere to put the error


def test_loading_can_be_only_a_look_whether_the_macro_is_there(tmp_path, capsys) -> None:
    (tmp_path / "here.C").write_text('int here() { printf("run\\n"); return 4; }')
    missing, there = Cell(7), Cell(7)
    ROOT.gROOT.LoadMacro("nofile.C", missing, True)
    assert ROOT.gROOT.LoadMacro("here.C", there, True) == 0
    assert (missing.value, there.value, capsys.readouterr()) == (3, 7, ("", ""))


def test_a_macro_on_the_macro_path_is_run_where_it_is(tmp_path, capsys) -> None:
    (tmp_path / "macros").mkdir()
    (tmp_path / "macros" / "there.C").write_text('void there(int n) { printf("%d\\n", n); }')
    ROOT.gROOT.Macro("there.C(5)")
    assert capsys.readouterr().out == "5\n"


def test_a_macro_that_is_not_there_has_not_been_loaded() -> None:
    ROOT.gInterpreter.LoadMacro("nofile.C")
    assert not ROOT.gInterpreter.IsLoaded("nofile.C")


def test_what_names_no_source_file_is_left_to_the_loader(capsys) -> None:
    ROOT.gROOT.ProcessLine(".L libHist.so")
    assert "macro" not in capsys.readouterr().err
