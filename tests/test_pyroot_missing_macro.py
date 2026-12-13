"""A macro that is not there: ROOT says so, sets the error it was given, and goes on."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.errors import MissingMacroError
from xrdroot.pycint import process_line, run


@pytest.fixture(autouse=True)
def _path() -> Iterator[None]:
    """The path macros are looked for in as a session starts with it."""
    before = ROOT.gROOT.GetMacroPath()
    ROOT.gROOT.SetMacroPath(".")
    yield
    ROOT.gROOT.SetMacroPath(before)


@pytest.mark.parametrize(
    ("asked", "place", "value", "code"),
    [
        (lambda e: ROOT.gROOT.ProcessLine(".x nope.C(3)", e), "TApplication::ExecuteFile", 0, 1),
        (lambda e: ROOT.gROOT.ProcessLine(".x nope.C+", e), "TApplication::ExecuteFile", 0, 1),
        (lambda e: ROOT.gROOT.ProcessLine(".L nope.C", e), "TRint::ProcessLine", 0, 7),
        (lambda e: ROOT.gROOT.Macro("nope.C", e), "TROOT::Macro", 0, 3),
        (lambda e: ROOT.gROOT.LoadMacro("nope.C", e), "TROOT::LoadMacro", -1, 3),
    ],
)
def test_a_missing_macro_is_said_where_root_says_it_and_the_error_set(
    asked: Any, place: str, value: int, code: int, capsys: Any
) -> None:
    error = Cell(7, "int")
    assert asked(error) == value
    assert error.value == code
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", f"Error in <{place}>: macro nope.C not found in path .\n")


def test_a_line_that_runs_clears_the_error_and_a_macro_that_loads_returns_0(
    tmp_path: Path,
) -> None:
    error = Cell(7, "int")
    assert ROOT.gROOT.ProcessLine("int missing_macro_n = 3;", error) == 0
    assert error.value == 0
    (tmp_path / "there.C").write_text("int there() { return 4; }\n")
    assert ROOT.gROOT.LoadMacro(str(tmp_path / "there.C")) == 0
    assert ROOT.gROOT.Macro(str(tmp_path / "there.C")) == 4


def test_the_macro_that_asked_goes_on(tmp_path: Path, capsys: Any) -> None:
    asking = tmp_path / "asking.C"
    asking.write_text('void asking() { gROOT->ProcessLine(".x nope.C"); printf("went on\\n"); }\n')
    run(asking)
    assert capsys.readouterr().out == "went on\n"


def test_asked_of_the_translator_itself_the_missing_macro_is_raised() -> None:
    with pytest.raises(MissingMacroError, match=r"no macro gone/nope\.C") as raised:
        process_line(".x gone/nope.C+(1)")
    assert isinstance(raised.value, FileNotFoundError)
    assert raised.value.path == "gone/nope.C"
