"""``TMacro``: a text macro, read from a file, written into one, read back.

The round trip is checked against the oracle's own file: ``macro.root`` beside
this (``macro.C`` wrote it with ROOT 6.40) holds a three-line macro named
``hello``, and what xrdroot writes from the same lines reads back as the same
name, title, parameters and text - as ROOT would read it, and as
``importCode.C`` relies on when it files a directory tree of source away.
"""

from __future__ import annotations

import pathlib

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cstdio import fopen

DATA = pathlib.Path(__file__).parent / "data"
DONOR = DATA / "macro.root"
SOURCE = DATA / "macro.C"


def test_a_macro_built_a_line_at_a_time_holds_them_in_order():
    found = ROOT.TMacro("hello", "a macro for the file")
    found.AddLine("void hello() {")
    found.AddLine('  printf("hi\\n");')
    found.AddLine("}")
    assert found.GetName() == "hello" and found.GetTitle() == "a macro for the file"
    assert [str(line) for line in found.GetListOfLines()] == [
        "void hello() {",
        '  printf("hi\\n");',
        "}",
    ]
    assert str(found.GetLineWith("printf")) == '  printf("hi\\n");'
    assert found.GetLineWith("no such text") is None
    found.SetParams("(int n)")
    assert found._params == "(int n)"


def test_a_name_that_is_a_file_reads_it_and_takes_the_files_name():
    found = ROOT.TMacro(str(SOURCE))
    assert found.GetName() == "macro"  # the file's own name, less its extension
    assert found.GetTitle() == str(SOURCE)  # the whole name, as importCode.C's file has it
    lines = [str(line) for line in found.GetListOfLines()]
    assert lines[0].startswith("// Writes macro.root")
    assert len(lines) == len(SOURCE.read_text().splitlines())
    assert ROOT.TMacro(str(SOURCE), "given").GetTitle() == "given"


def test_a_files_name_is_cut_at_its_first_dot_and_a_name_with_none_is_only_a_name(tmp_path):
    (tmp_path / "m.x.C").write_text("a\nb")  # the last line has no newline, so is not read
    found = ROOT.TMacro(str(tmp_path / "m.x.C"))
    assert found.GetName() == "m" and [str(line) for line in found.GetListOfLines()] == ["a"]
    plain = ROOT.TMacro("plain")
    assert (plain.GetName(), plain.GetTitle()) == ("plain", "")


def test_a_files_name_that_will_not_open_says_so_and_is_still_cut(capfd):
    found = ROOT.TMacro("nosuchfile.C")
    assert (found.GetName(), found.GetTitle()) == ("nosuchfile", "nosuchfile.C")
    assert found.GetListOfLines().GetEntries() == 0
    assert "Error in <TMacro::ReadFile>: Cannot open file: nosuchfile.C" in capfd.readouterr().err


def test_a_macro_written_reads_back_as_the_oracle_writes_one(tmp_path):
    made = ROOT.TMacro("hello", "a macro for the file")
    made.AddLine("void hello() {")
    made.AddLine('  printf("hi\\n");')
    made.AddLine("}")
    made.SetParams("(int n)")
    with ROOT.TFile(str(tmp_path / "ours.root"), "recreate") as held:
        assert made.Write("macro") == 1
    with ROOT.TFile(str(tmp_path / "ours.root"), "read") as held:
        back = held.Get("macro")
        assert type(back).__name__ == "TMacro" and back.GetName() == "hello"
        assert back.GetTitle() == "a macro for the file" and back._params == "(int n)"
        ours = [str(line) for line in back.GetListOfLines()]
    with ROOT.TFile(str(DONOR), "read") as oracle:
        theirs = [str(line) for line in oracle.Get("macro").GetListOfLines()]
    assert ours == theirs == [
        "void hello() {",
        '  printf("hi\\n");',
        "}",
    ]


def test_the_oracles_own_macro_file_reads_back_whole():
    with ROOT.TFile(str(DONOR), "read") as held:
        found = held.Get("macro")
    assert found.GetName() == "hello"
    assert found.GetTitle() == "a macro for the file"
    assert [str(line) for line in found.GetListOfLines()] == [
        "void hello() {",
        '  printf("hi\\n");',
        "}",
    ]


def test_a_macro_of_no_lines_writes_an_empty_list_not_no_list(tmp_path):
    made = ROOT.TMacro("nothing", "no lines at all")
    with ROOT.TFile(str(tmp_path / "empty.root"), "recreate") as held:
        made.Write("empty")
    with ROOT.TFile(str(tmp_path / "empty.root"), "read") as held:
        back = held.Get("empty")
        assert back.GetName() == "nothing" and back.GetTitle() == "no lines at all"
        assert back.GetListOfLines().GetEntries() == 0


def test_print_lays_the_lines_out_one_to_a_line(capsys):
    made = ROOT.TMacro("hello", "")
    made.AddLine("one")
    made.AddLine("two")
    made.Print()
    assert capsys.readouterr().out == "one\ntwo\n"


def test_readfile_adds_after_what_was_held_and_keeps_the_macros_name(tmp_path):
    (tmp_path / "two.C").write_text("a\nb\n")
    found = ROOT.TMacro("first", "")
    found.AddLine("old")
    assert found.ReadFile(str(tmp_path / "two.C")) == 2
    assert (found.GetName(), found.GetTitle()) == ("first", "")
    assert [str(line) for line in found.GetListOfLines()] == ["old", "a", "b"]


def test_a_macro_is_saved_as_a_source_file_by_name_or_into_one_that_is_open(tmp_path, capfd):
    made = ROOT.TMacro("script")
    made.AddLine("import sys\nprint(1)")
    made.AddLine("print(2)")
    path = tmp_path / "script.py"
    made.SaveSource(str(path))
    assert path.read_text() == "import sys\nprint(1)\nprint(2)\n"
    opened = fopen(tmp_path / "again.py", "w")
    made.SaveSource(opened)
    assert opened.stream.closed and (tmp_path / "again.py").read_text() == path.read_text()
    made.SaveSource(str(tmp_path / "none" / "script.py"))
    assert "Error in <TMacro::SaveSource>: cannot open file: " in capfd.readouterr().err
