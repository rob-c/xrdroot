"""A name's functions are one overload set, whichever way the session was given them.

``Declare``, ``ProcessLine``, ``.L`` and a macro each declare functions, and cling lets a call
choose among all of one name by its arguments. Where it refuses a *file's* function as a
redefinition of the same one of another file, the later takes the earlier one's place here, as a
later prompt line's does in ROOT 6.40.04 too.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT
from xrdroot.pycint.execute import load, process_line, run, run_source
from xrdroot.pycint.interactive import Interpreter
from xrdroot.pycint.interactive import lines as session
from xrdroot.pycint.library.build import build_aclic
from xrdroot.pycint.library.loading import load_library
from xrdroot.pycxx import cache
from xrdroot.pycxx.errors import MacroError
from xrdroot.pycxx.runtime.namespace import DECLARED

#: What each way declares first: ``one()``.
EARLIER = "int one() { return 1; }"

#: A macro that declares ``one(Int_t)``, and calls both itself, by a line and by a fast line.
MACRO = """
void one(Int_t e) { printf("one %d\\n", e); }
void sig() {
   one(5);
   gROOT->ProcessLine("one(6);");
   printf("%d\\n", one());
   printf("%d\\n", (int)gROOT->ProcessLineFast("one()"));
}
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(cache.ENVIRONMENT, str(tmp_path / "cache"))
    monkeypatch.setattr(session, "_UNITS", [])
    before = dict(DECLARED)
    for name in ("one", "of"):
        DECLARED.pop(name, None)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(before)


def by_declare(source: str, _: Path) -> None:
    assert ROOT.gInterpreter.Declare(source)


def by_line(source: str, _: Path) -> None:
    process_line(source)


def by_load(source: str, where: Path) -> None:
    (where / "earlier.C").write_text(source)
    process_line(f".L {where / 'earlier.C'}")


def by_macro(source: str, where: Path) -> None:
    (where / "done.C").write_text(source + "\nvoid done() {}\n")
    run(where / "done.C")


def by_library(source: str, where: Path) -> None:
    (where / "built.C").write_text(source)
    load_library(build_aclic(where / "built.C", "built_C", where))


WAYS = [by_declare, by_line, by_load, by_macro, by_library]
ways = pytest.mark.parametrize("declared", WAYS, ids=lambda way: way.__name__)


@ways
def test_a_running_macro_and_its_lines_choose_between_its_function_and_an_earlier_one(
    declared: Callable[[str, Path], None], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    declared(EARLIER, tmp_path)
    run_source(MACRO, "sig.C")
    assert capsys.readouterr().out == "one 5\none 6\n1\n1\n"
    process_line("one(3);")
    assert process_line("one();") == 1
    assert capsys.readouterr().out == "one 3\n"


@ways
def test_a_later_function_with_the_same_parameters_takes_the_earlier_ones_place(
    declared: Callable[[str, Path], None], tmp_path: Path
) -> None:
    process_line("int of(int a) { return 1; }")
    process_line("int of(double a) { return 2; }")
    declared("double of(int a) { return 3.5; }", tmp_path)
    assert (process_line("of(7);"), process_line("of(7.5);")) == (3.5, 2)
    process_line("int of(int a) { return 4; }")
    assert (process_line("of(7);"), process_line("of(7.5);")) == (4, 2)


@ways
def test_a_function_called_on_the_line_that_defines_it_is_there_with_the_others(
    declared: Callable[[str, Path], None], tmp_path: Path
) -> None:
    declared("int of(int a) { return 1; }", tmp_path)
    line = 'int of(const char *text) { return 10; } int sum = of("a") + of(2);'
    process_line(line)
    assert process_line("sum;") == 11


@ways
def test_python_calls_the_set_by_the_functions_name(
    declared: Callable[[str, Path], None], tmp_path: Path
) -> None:
    declared("int of(int a) { return 1; }", tmp_path)
    process_line("int of(double a) { return 2; }")
    assert (ROOT.of(7), ROOT.of(7.5)) == (1, 2)


def test_a_program_run_after_a_library_leaves_its_functions_overloads(tmp_path: Path) -> None:
    by_library("int of(int a) { return 1; }", tmp_path)
    process_line("int of(const char *text) { return 10; }")
    run_source("void nothing() {}", "nothing.C")
    ROOT.gInterpreter.Declare("int of(int a, int b) { return 2; }")
    process_line("int of(double a) { return 3; }")
    assert (ROOT.of(7), ROOT.of("a"), ROOT.of(7, 7), ROOT.of(7.5)) == (1, 10, 2, 3)
    assert process_line('of(7) + of("a") + of(7, 7) + of(7.5);') == 16


def test_a_declared_function_hides_roots_own_of_that_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ROOT, "gone", "ROOT's own", raising=False)
    ROOT.gInterpreter.Declare("int gone() { return 8; }")
    assert ROOT.gone() == 8


def test_a_line_is_printed_and_computed_as_the_function_chosen_returns(
    capsys: pytest.CaptureFixture[str],
) -> None:
    process_line("int of(int a) { return a; }")
    run_source("double of(double x) { return x; }\nvoid of(const char *) {}\nvoid m() {}", "m.C")
    for line in ("of(5)", "of(5.0)", "of(5.0) / 2", "of(5) / 2", 'of("nothing")'):
        process_line(line)
    assert capsys.readouterr().out == (
        "(int) 5\n(double) 5.0000000\n(double) 2.5000000\n(int) 2\n"
    )


def test_a_slot_takes_the_macros_function_though_a_line_declared_another(
    capsys: pytest.CaptureFixture[str],
) -> None:
    process_line(EARLIER)
    run_source("""
        void one(Int_t e) { printf("slot %d\\n", e); }
        void slots() {
           TCanvas *c = new TCanvas("c0", "t", 300, 300);
           c->Connect("ProcessedEvent(Int_t,Int_t,Int_t,TObject*)", 0, 0, "one(Int_t)");
           c->ProcessedEvent(7, 2, 3, c);
        }""", "slots.C")  # fmt: skip
    assert capsys.readouterr().out == "slot 7\n"


def test_unloading_a_macro_or_undoing_a_line_leaves_the_others_functions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "lib.C").write_text("int of(double x) { return 2; }\n")
    prompt = Interpreter()
    for line in ("int of(const char *text) { return 3; }", ".L lib.C"):
        assert list(prompt.feed(line)) == []
    load(tmp_path / "lib.C")
    assert [said.text for said in prompt.feed('of(1.5) + of("a")')] == ["(int) 5"]
    assert list(prompt.feed(".undo 2")) == []
    assert process_line("of(1.5);") == 2
    assert list(prompt.feed(".U lib.C")) == []
    with pytest.raises(MacroError, match="of"):
        process_line("of(1.5);")


def test_a_dataframes_own_function_is_no_function_of_the_session() -> None:
    frame = ROOT.RDataFrame(3).Define("y", "int twice = 2; return twice * (int)rdfentry_;")
    assert frame.AsNumpy(["y"])["y"].tolist() == [0, 2, 4]
    assert "rdf_jitted" not in DECLARED
