"""A macro's own variables, which the lines ``gROOT->ProcessLine`` is given read and write."""

from __future__ import annotations

import types
from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot import cint
from xrdroot.pycint.runtime.root import ROOT as HOST
from xrdroot.pycxx.runtime.cells import Cell
from xrdroot.pycxx.variables import VARIABLES, Variable, keep_variables, stored

DATA = Path(__file__).parent / "data"


def test_a_line_a_macro_runs_reads_and_writes_the_macros_variables(capsys):
    cint.run(str(DATA / "macro_globals.C"))
    assert capsys.readouterr().out == (DATA / "macro_globals-6.40.txt").read_text()


def test_a_loop_that_waits_for_a_variable_is_ended_by_a_line_that_writes_it(tmp_path):
    macro = tmp_path / "waits.C"
    macro.write_text(
        "Bool_t bGoing = kTRUE;\n"
        "int waits() { int n = 0; while (bGoing) { n++;\n"
        '   if (n == 3) gROOT->ProcessLine("bGoing=kFALSE;"); } return n; }\n'
    )
    assert cint.run(str(macro)) == 3


def test_the_last_macro_to_declare_a_name_has_it_and_the_session_before_any(tmp_path):
    for name, value in (("first", 1), ("second", 2)):
        (tmp_path / f"{name}.C").write_text(f"int shared_n = {value};\nvoid {name}() {{}}\n")
        cint.run(str(tmp_path / f"{name}.C"))
        assert ROOT.gROOT.ProcessLine("shared_n;") == value
    ROOT.gROOT.ProcessLine("int shared_n = 3;")
    ROOT.gROOT.ProcessLine("shared_n++;")
    assert (ROOT.shared_n, VARIABLES["shared_n"].read()) == (4, 2)


def test_python_is_given_the_variable_too_and_what_it_holds_now(tmp_path):
    (tmp_path / "keeps.C").write_text("TH1F *kept_h = nullptr;\nvoid keeps() {}\n")
    cint.run(str(tmp_path / "keeps.C"))
    assert ROOT.kept_h is None
    ROOT.gROOT.ProcessLine('kept_h = new TH1F("other_name", "", 1, 0, 1);')
    assert ROOT.kept_h.GetName() == "other_name"


def test_a_line_takes_the_address_of_what_an_earlier_line_or_a_macro_declared(capfd):
    cint.run(str(DATA / "line_addresses.C"))
    assert capfd.readouterr().out == (DATA / "line_addresses-6.40.txt").read_text()


def test_a_line_in_a_block_is_given_the_address_of_a_name_of_roots_as_the_object_it_is():
    """``gRandom`` is no variable of the session's: its address is the object's own, as is that
    of a name in a namespace, and of an object a line declared."""
    assert ROOT.gROOT.ProcessLine("&gRandom;") is ROOT.gRandom
    assert ROOT.gROOT.ProcessLine("&ROOT::RDataFrame;") is ROOT.RDataFrame
    ROOT.gROOT.ProcessLine('TNamed line_named("n", "t");')
    assert ROOT.gROOT.ProcessLine("&line_named;") is ROOT.line_named


def test_an_address_is_read_through_as_a_cell_is_and_shows_what_it_holds():
    module = {"n": 1}
    where = Variable(module, "n", "int")
    where.value += 2
    where[0] *= 2
    assert (module["n"], where.value, where[0], repr(where), where.ctype) == (
        6, 6, 6, "Cell(6)", "int")  # fmt: skip


def test_a_variable_whose_address_is_taken_is_written_where_it_is():
    module = {"n": Cell(1, "int")}
    keep_variables(module, {"n": "int", "not_there": "int"})
    VARIABLES["n"].write(7.9)
    assert (module["n"].value, VARIABLES["n"].read(), list(VARIABLES)) == (7, 7, ["n"])


@pytest.mark.parametrize(
    ("ctype", "given", "held"),
    [("bool", 2, True), ("unsigned char", 260, 4), ("short", 40000, -25536), ("long", 2.5, 2),
     ("float", 0.1, 0.10000000149011612), ("double", 1, 1.0), ("", "text", "text")],
)  # fmt: skip
def test_what_is_written_becomes_what_the_variable_is(ctype, given, held):
    variable = Variable({"x": 0}, "x", ctype)
    variable.write(given)
    assert (variable.read(), type(variable.read())) == (held, type(held))
    assert stored(given, ctype) == held


def test_a_macro_run_against_a_root_of_its_own_shares_no_variable_with_the_session(tmp_path):
    own = types.SimpleNamespace()
    (tmp_path / "alone.C").write_text("int alone_n = 4;\nint alone() { return alone_n; }\n")
    assert cint.run(str(tmp_path / "alone.C"), root=own) == 4
    assert "alone_n" not in VARIABLES
    with HOST.bind(own):
        HOST.alone_n = 5
    assert own.alone_n == 5


def test_a_macros_globals_are_read_through_groot_at_the_cells_they_live_in(tmp_path):
    """``gROOT->GetGlobal`` knows the variables a macro declares, as the interpreter's own
    globals; the address it gives is the cell the macro took the address of."""
    (tmp_path / "groot_globals.C").write_text(
        "int groot_n = 42;\n"
        "const int groot_const = 13;\n"
        "int groot_globals() { return 0; }\n"
        "int sameAddress() {\n"
        "   int *p = &groot_n;\n"
        '   int *q = (int*)gROOT->GetGlobal("groot_n")->GetAddress();\n'
        "   return p - q;\n"
        "}\n"
        "int readThroughAddress() {\n"
        '   return *(int*)gROOT->GetGlobal("groot_n")->GetAddress()\n'
        '        + *(int*)gROOT->GetGlobal("groot_const")->GetAddress();\n'
        "}\n"
    )
    assert cint.run(str(tmp_path / "groot_globals.C")) == 0
    found = ROOT.gROOT.GetGlobal("groot_n")
    expect(
        (found is ROOT.gROOT.GetListOfGlobals().FindObject("groot_n"), True),
        (found.GetTypeName(), "int"),
        (found.GetAddress() is VARIABLES["groot_n"].module["groot_n"], True),
        (found.GetAddress()[0], 42),
        (ROOT.gROOT.GetGlobal("groot_const").GetTypeName(), "int"),
        (ROOT.gROOT.GetGlobal("groot_const").GetAddress()[0], 13),
    )
    values = (ROOT.gROOT.ProcessLine("sameAddress();"),
              ROOT.gROOT.ProcessLine("readThroughAddress();"))
    assert values == (0, 55)
    VARIABLES.pop("groot_const")
    assert ROOT.gROOT.GetListOfGlobals().FindObject("groot_const") is None
    plain = Cell(3, "int")
    VARIABLES["groot_plain"] = plain
    assert ROOT.gROOT.GetGlobal("groot_plain").GetAddress() is plain
    VARIABLES.pop("groot_plain")
    assert ROOT.gROOT.GetListOfGlobals().FindObject("groot_plain") is None


def test_a_global_constructor_reads_a_global_declared_below_it(tmp_path, capsys):
    """A namespace-scope object is zero-initialised before any constructor runs, as C++ does:
    the early constructor sees the later object's zero fields and its zero number."""
    macro = tmp_path / "globals_before_init.C"
    macro.write_text(
        "#include <cstdio>\n"
        "struct Counter { int count; Counter() : count(0) {} };\n"
        "struct Early { Early() {\n"
        "   probe_later.count += 1;\n"
        '   printf("%d %d\\n", probe_later.count, probe_later_number);\n'
        "} };\n"
        "Early probe_early;\n"
        "Counter probe_later;\n"
        "int probe_later_number = 7;\n"
        "int globals_before_init() { return probe_later.count + probe_later_number; }\n"
    )
    assert cint.run(str(macro)) == 7
    assert capsys.readouterr().out == "1 0\n"


def test_a_set_of_objects_erases_a_range_by_address(tmp_path, capsys):
    """A set's ``erase(begin, end)`` erases through its iterators, and ``this < &c`` orders two
    objects by address instead of calling the class's own ``operator<`` recursively."""
    macro = tmp_path / "erase_range.C"
    macro.write_text(
        "#include <cstdio>\n"
        "#include <set>\n"
        "struct Hit {\n"
        "   int a;\n"
        "   bool operator<(const Hit &c) const { return this < &c; }\n"
        "};\n"
        "int erase_range() {\n"
        "   std::set<Hit> hits;\n"
        "   Hit a, b;\n"
        "   hits.insert(a);\n"
        "   hits.insert(b);\n"
        "   hits.erase(hits.begin(), hits.end());\n"
        '   printf("%d\\n", (int)hits.size());\n'
        "   return 0;\n"
        "}\n"
    )
    assert cint.run(str(macro)) == 0
    assert capsys.readouterr().out == "0\n"
