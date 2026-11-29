"""The C++ prompt's dot commands, its terminal, and ``xrdroot root`` on the command line."""

from __future__ import annotations

import io
import re
import sys
import types
from collections.abc import Iterator
from pathlib import Path

import pytest

from pyrootsupport import fresh
from xrdroot.cli import main
from xrdroot.pycint.interactive import Interpreter, commands, interact, terminal
from xrdroot.pycint.interactive.terminal import Completer, say
from xrdroot.pycxx import cache

#: A ROOT file of the test data, with one tree in it.
SIMPLE = Path(__file__).parent / "data" / "simple.root"

#: A pointer as cling prints one: an address, which differs from run to run.
ADDRESS = r"0x[0-9a-f]+"


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(cache.ENVIRONMENT, str(tmp_path / "cache"))
    monkeypatch.setattr(terminal, "HISTORY", tmp_path / "history")
    yield from fresh(tmp_path)


def typed(prompt: Interpreter, *lines: str) -> list[str]:
    return [said.text for line in lines for said in prompt.feed(line)]


def write(name: str, text: str) -> Path:
    path = Path(name)
    path.write_text(text)
    return path


def piped(text: str) -> io.StringIO:
    return io.StringIO(text)


class Terminal(io.StringIO):
    """Standard input that says it is a terminal."""

    def isatty(self) -> bool:
        return True


# -- running macros --------------------------------------------------------------------


def test_dot_x_runs_a_macro_and_prints_what_it_returns(capsys: pytest.CaptureFixture[str]) -> None:
    write("fill.C", 'double fill(int n = 3) { printf("filled %d\\n", n); return n * 1.5; }')
    prompt = Interpreter()
    assert typed(prompt, ".x fill.C(4)", ".X fill.C+") == []
    assert capsys.readouterr().out == "filled 4\n(double) 6.0000000\nfilled 3\n(double) 4.5000000\n"


def test_a_macros_define_is_kept_for_the_macro_it_runs_itself(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Cling finishes the preprocessor pass over a macro before its statements run, so a macro
    that guards a second run on its own ``#define`` does not re-read itself for ever."""
    write("inner.C", 'void inner() {\n#ifdef ONCE\nprintf("once\\n");\n#endif\n}\n')
    write(
        "outer.C",
        '#define ONCE\nvoid outer() { gROOT->ProcessLine(".x inner.C"); }\n',
    )
    prompt = Interpreter()
    assert typed(prompt, ".x outer.C", ".x inner.C") == []
    assert capsys.readouterr().out == "once\nonce\n"


def test_dot_x_reports_a_missing_macro_as_root_does_and_a_failing_one_at_its_line() -> None:
    write("bad.C", "int bad() { return 1 / 0; }")
    write("unnamed.C", "{ }")
    prompt = Interpreter()
    assert typed(prompt, ".x", ".x nothere.C") == [
        "error: .x needs a macro to run: .x file.C, or .x file.C(arguments)",
        "Error in <TApplication::ExecuteFile>: macro nothere.C not found in path .",
    ]
    (failed,) = typed(prompt, ".x bad.C")
    assert failed.startswith("bad.C:1:1: error: ZeroDivisionError")
    (refused,) = typed(prompt, ".x unnamed.C(1)")
    assert refused == "error: unnamed.C is an unnamed macro, which takes no arguments"


def test_dot_l_declares_a_macros_functions_and_dot_u_forgets_them() -> None:
    write("lib.C", "int twice(int x) { return 2 * x; }")
    prompt = Interpreter()
    assert typed(prompt, ".L lib.C+", "twice(21)") == ["(int) 42"]
    assert typed(prompt, ".U lib.C", "twice(1)") == [
        "ROOT_prompt_3:1:1: error: use of undeclared identifier 'twice'"
    ]  # fmt: skip
    assert typed(prompt, ".U lib.C", ".U") == [
        "error: lib.C was not loaded with .L, so there is nothing to unload",
        "error: nothing was not loaded with .L, so there is nothing to unload",
    ]


def test_dot_l_reports_a_missing_or_refused_macro() -> None:
    write("broken.C", "int broken() { return ; ; }}")
    prompt = Interpreter()
    assert typed(prompt, ".L", ".L gone.C") == [
        "Error in <TRint::ProcessLine>: macro (none) not found in path .",
        "Error in <TRint::ProcessLine>: macro gone.C not found in path .",
    ]
    (refused,) = typed(prompt, ".L broken.C")
    assert refused.startswith("broken.C:1:1: error: ")


# -- the session's files -------------------------------------------------------------------


def test_a_root_file_is_attached_as_file0_and_listed_by_dot_ls(
    capsys: pytest.CaptureFixture[str],
) -> None:
    prompt = Interpreter()
    (attached,) = [said.text for said in prompt.given(str(SIMPLE))]
    assert capsys.readouterr().out == f"Attaching file {SIMPLE} as _file0...\n"
    assert re.fullmatch(rf"\(TFile \*\) {ADDRESS}", attached)
    assert prompt.status == 255  # a pointer's value, as root -q exits with it
    assert typed(prompt, ".ls", "_file0->GetListOfKeys()->GetSize()") == ["(int) 1"]
    assert "KEY: TTree\ttree;1\tfake data" in capsys.readouterr().out
    assert typed(prompt, ".files") == ["Files open:", f"  {SIMPLE}", "Macros loaded:"]


def test_dot_cd_and_dot_pwd_move_through_the_current_file(
    capsys: pytest.CaptureFixture[str],
) -> None:
    dirs = Path(__file__).parent / "data" / "dirs-6.14.00.root"
    prompt = Interpreter()
    prompt.attach(str(dirs))
    capsys.readouterr()
    assert typed(prompt, ".cd dir1", ".pwd", ".cd", ".pwd") == [
        f"Current directory: {dirs}:/dir1", "Current style:     Modern",
        "Current directory: PyROOT:/", "Current style:     Modern",
    ]  # fmt: skip
    assert prompt.status == 1  # what ROOT's ProcessLine hands back for .pwd


def test_dot_files_lists_the_macros_loaded() -> None:
    write("lib.C", "int one() { return 1; }")
    prompt = Interpreter()
    typed(prompt, ".L lib.C")
    assert typed(prompt, ".files")[-1] == "  lib.C"


# -- the other commands -------------------------------------------------------------------


def test_dot_bang_runs_a_shell_command() -> None:
    prompt = Interpreter()
    assert prompt.feed(".! echo out; echo err 1>&2") == [("out", False), ("err", True)]


def test_dot_greater_sends_standard_output_to_a_file_until_it_is_given_alone() -> None:
    prompt = Interpreter()
    before = sys.stdout
    typed(prompt, ".> out.txt", 'printf("kept\\n");')
    assert sys.stdout is not before
    typed(prompt, ".>")
    assert sys.stdout is before
    assert Path("out.txt").read_text() == "kept\n"
    typed(prompt, ".> again.txt")
    prompt.close()
    assert sys.stdout is before


def test_dot_help_lists_the_commands() -> None:
    said = typed(Interpreter(), ".help")
    assert said[0].startswith("This is xrdroot's C++ prompt")
    assert any(line.lstrip().startswith(".x file.C") for line in said)
    assert typed(Interpreter(), ".?") == said


def test_dot_q_and_its_spellings_end_the_session() -> None:
    for command in (".q", ".qqq", ".qqqqq", ".qqqqqqq", ".exit", ".quit"):
        prompt = Interpreter()
        typed(prompt, command)
        assert prompt.finished


def test_the_raw_input_and_optimization_settings_are_kept() -> None:
    prompt = Interpreter()
    # A bare ``.rawInput`` toggles and says which way; ``0`` and ``1`` set it and, as
    # ROOT 6.40's own does, say nothing.
    assert typed(prompt, ".rawInput", ".rawInput 0", ".rawInput 1") == ["Using raw input"]
    assert prompt.raw is True
    assert typed(prompt, ".O", ".O 3", ".O", ".O fast") == [
        "Current cling optimization level: 2",
        "Current cling optimization level: 3",
        "error: .O takes a level, a number such as 2, not 'fast'",
    ]


def test_dot_g_lists_the_variables_declared_at_the_prompt() -> None:
    prompt = Interpreter()
    typed(prompt, "int i = 1;", "auto r = gRandom->Gaus();")
    assert typed(prompt, ".g", ".g i", ".g nope") == [
        "int i", "auto r", "int i", "error: no variable nope was declared at the prompt"
    ]  # fmt: skip


def test_dot_class_shows_a_classes_bases_and_methods_or_says_there_is_none() -> None:
    prompt = Interpreter()
    said = typed(prompt, ".class TH1F")
    assert said[0].startswith("class TH1F : TH1, ")
    assert "Fill" in " ".join(said[2:])
    typed(prompt, "class Mine { public: int get() { return 1; } };")
    assert typed(prompt, ".class Mine")[:2] == ["class Mine", "  1 public methods:"]
    assert typed(prompt, ".class Nothing", ".class") == [
        "error: there is no class Nothing here: .class shows the classes declared at the "
        "prompt and those xrdroot.pyroot provides, by their ROOT names",
        "error: there is no class (none given) here: .class shows the classes declared at the "
        "prompt and those xrdroot.pyroot provides, by their ROOT names",
    ]


def test_dot_Class_prints_the_layout_of_a_class_a_compiled_macro_declared() -> None:
    write("equal.C", "class privateOp2 {\nprivate:\n   privateOp2& operator=(const int&);\n"
                     "public:\n   int c;\n};\n")
    prompt = Interpreter()
    typed(prompt, ".L equal.C+")
    assert typed(prompt, ".Class privateOp2") == [
        "=" * 75,
        "class privateOp2",
        "SIZE: 4 FILE: equal.C LINE: 1",
        "List of member functions: " + "-" * 49,
        "filename     line:size busy function type and name",
        "(compiled)     (NA):(NA) 0 private: privateOp2 &operator=(const int &);",
    ]


def test_dot_Class_reads_a_class_out_of_a_library_s_sources_and_skips_ones_it_cannot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from xrdroot.pycint.library import loading
    from xrdroot.pycint.library.manifest import Library

    gone = tmp_path / "gone.hh"
    kept = write("kept.hh", "class Kept { public: void f(); };\n")
    refused = write("refused.hh", "struct S { int bits : 3; };\n")
    other = write("other.hh", "class Other { public: int a; };\n")
    monkeypatch.setattr(
        loading, "LOADED",
        {
            "gone": loading.Loaded(Library("libgone", "dictionary", "", str(gone),
                                           classes=["Kept", "S"]), {}),
            "kept": loading.Loaded(Library("libkept", "dictionary", "", str(refused),
                                           sources=[str(refused)], classes=["Kept"]), {}),
            "other": loading.Loaded(Library("libother", "dictionary", "", str(other),
                                            sources=[str(other)], classes=["Kept"]), {}),
            "third": loading.Loaded(Library("libthird", "dictionary", "", str(kept),
                                            classes=["Kept"]), {}),
        },
    )
    assert typed(Interpreter(), ".Class Kept")[1:4] == [
        "class Kept",
        "SIZE: 1 FILE: kept.hh LINE: 1",
        "List of member functions: " + "-" * 49,
    ]


def test_dot_Class_prints_a_base_class_and_leaves_out_a_size_it_does_not_know(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from xrdroot.pycint.library import loading
    from xrdroot.pycint.library.manifest import Library

    shapes = write("shapes.hh", "class Base { public: int a; };\n"
                                "class Kid : public Base { public: int x; };\n"
                                "class E { public: TGraph g; };\n")
    monkeypatch.setattr(loading, "LOADED", {
        "shapes": loading.Loaded(Library("libshapes", "dictionary", "", str(shapes),
                                         classes=["Kid", "E"]), {})})  # fmt: skip
    prompt = Interpreter()
    assert typed(prompt, ".Class Kid")[1:6] == [
        "class Kid",
        "SIZE: 8 FILE: shapes.hh LINE: 2",
        "Base classes: " + "-" * 61,
        "0x0        public Base",
        "List of member functions: " + "-" * 49,
    ]
    assert "SIZE:" not in " ".join(typed(prompt, ".Class E"))


def test_dot_Class_says_a_class_nothing_declares_is_not_found_and_needs_a_name() -> None:
    assert typed(Interpreter(), ".Class Nowhere", ".Class") == [
        "Class Nowhere not found",
        "error: .Class needs the name of a class to describe, as .Class TObject",
    ]


def test_dot_help_lists_the_Class_command() -> None:
    assert any(line.strip().startswith(".Class Name") for line in typed(Interpreter(), ".help"))


def test_an_unknown_command_is_named() -> None:
    assert typed(Interpreter(), ".frobnicate") == [
        "error: .frobnicate is not a command this prompt knows; .help lists the ones it does"
    ]  # fmt: skip


def test_dot_at_with_nothing_to_cancel_does_nothing() -> None:
    assert typed(Interpreter(), ".@") == []


# -- macros and files given on the command line ---------------------------------------------


def test_a_macro_given_is_processed_and_its_status_kept(capsys: pytest.CaptureFixture[str]) -> None:
    write("seven.C", "int seven() { return 7; }")
    prompt = Interpreter()
    assert prompt.given("seven.C") == []
    assert capsys.readouterr().out == "Processing seven.C...\n(int) 7\n"
    assert prompt.status == 7 and not prompt.failed


def test_a_macro_given_that_is_missing_or_fails_is_reported() -> None:
    write("bad.C", "int bad() { return 1 / 0; }")
    write("unnamed.C", "{ }")
    prompt = Interpreter()
    assert [said.text for said in prompt.given("gone.C")] == [
        "Error in <TApplication::ExecuteFile>: macro gone.C not found in path ."
    ]  # fmt: skip
    (failed,) = prompt.given("bad.C")
    assert failed.text.startswith("bad.C:1:1: error: ZeroDivisionError")
    (refused,) = prompt.given("unnamed.C(2)")
    assert refused.text == "error: unnamed.C is an unnamed macro, which takes no arguments"
    assert prompt.status == 1


# -- the terminal ---------------------------------------------------------------------


def test_say_writes_errors_to_standard_error(capsys: pytest.CaptureFixture[str]) -> None:
    from xrdroot.pycint.interactive import Said

    say([Said("out"), Said("err", True)])
    assert capsys.readouterr() == ("out\n", "err\n")


def test_piped_lines_run_without_prompts_until_the_input_ends(
    capsys: pytest.CaptureFixture[str],
) -> None:
    lines = 'TH1F h("h","h",10,0,1); h.Fill(.5); h.GetEntries()\nnope\n'
    assert interact(Interpreter(), piped(lines)) == 0
    assert capsys.readouterr() == (
        "(double) 1.0000000\n",
        "ROOT_prompt_1:1:1: error: use of undeclared identifier 'nope'\n",
    )


def test_piped_lines_stop_at_dot_q() -> None:
    prompt = Interpreter()
    assert interact(prompt, piped(".q\nnever\n")) == 0
    assert prompt.number == 1


def test_at_a_terminal_lines_are_read_with_the_prompt_and_history_is_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history: list[str] = []
    readline = types.SimpleNamespace(
        read_history_file=history.append,
        write_history_file=history.append,
        set_history_length=lambda length: None,
        set_completer=lambda completer: history.append(type(completer).__name__),
        parse_and_bind=lambda text: None,
    )
    monkeypatch.setattr(terminal, "_readline", lambda: readline)
    (tmp_path / "history").write_text("")
    asked: list[str] = []
    answers = iter(["1 + 1", "{", "KeyboardInterrupt", "2 + 2"])

    def answer(prompt: str) -> str:
        asked.append(prompt)
        given = next(answers, None)
        if given is None:
            raise EOFError
        if given == "KeyboardInterrupt":
            raise KeyboardInterrupt
        return given

    monkeypatch.setattr("builtins.input", answer)
    assert interact(Interpreter(), Terminal()) == 0
    assert asked == ["root [0] ", "root [1] ", "root (cont'ed, cancel with .@) [2] ",
                     "root [2] ", "root [3] "]  # fmt: skip
    assert capsys.readouterr().out == "(int) 2\n\n(int) 4\n"
    assert history == [str(tmp_path / "history"), "Completer", str(tmp_path / "history")]


def test_a_terminal_without_readline_reads_lines_plainly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(terminal, "_readline", lambda: None)

    def leave(prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", leave)
    assert interact(Interpreter(), Terminal()) == 0


def test_a_terminal_without_a_history_file_starts_one(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[str] = []
    readline = types.SimpleNamespace(
        read_history_file=lambda path: pytest.fail("there is no history to read"),
        write_history_file=written.append,
        set_history_length=lambda length: None,
        set_completer=lambda completer: None,
        parse_and_bind=lambda text: None,
    )
    monkeypatch.setattr(terminal, "_readline", lambda: readline)
    monkeypatch.setattr("builtins.input", lambda prompt: ".q")
    interact(Interpreter(), Terminal())
    assert len(written) == 1


def test_readline_is_python_s_or_none_where_python_has_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert terminal._readline() is sys.modules.get("readline", terminal._readline())
    monkeypatch.setitem(sys.modules, "readline", None)
    assert terminal._readline() is None


def test_tab_completes_the_prompts_names_then_roots() -> None:
    prompt = Interpreter()
    typed(prompt, "int THx = 1;")
    complete = Completer(prompt)
    found = [complete("TH1", state) for state in range(3)]
    assert found[:2] == ["TH1", "TH1C"]
    assert complete("THx", 0) == "THx"
    assert complete("THx", 1) is None


# -- the command line -------------------------------------------------------------------


def run(*argv: str, stdin: str = "") -> int:
    sys.stdin = piped(stdin)
    try:
        return main(list(argv))
    finally:
        sys.stdin = sys.__stdin__


def test_piped_input_prints_what_cling_would(capsys: pytest.CaptureFixture[str]) -> None:
    script = 'TH1F h("h","h",10,0,1); h.Fill(.5); h.GetEntries()\n'
    assert run("root", "-l", "-b", stdin=script) == 0
    assert capsys.readouterr().out == "(double) 1.0000000\n"


def test_cint_is_the_same_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert run("cint", "-l", stdin="2 * 21\n") == 0
    assert capsys.readouterr().out == "(int) 42\n"


def test_without_l_a_banner_says_this_is_xrdroot(capsys: pytest.CaptureFixture[str]) -> None:
    run("root", "-q")
    out = capsys.readouterr().out
    assert out.startswith("xrdroot ") and "This is not ROOT" in out


def test_the_banner_names_no_release_when_xrdroot_is_not_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from importlib import metadata

    from xrdroot.cli.root import banner

    def missing(name: str) -> str:
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    assert banner().startswith("xrdroot (not installed): ")


def test_q_runs_the_files_and_lines_then_leaves_with_the_last_macros_value(
    capsys: pytest.CaptureFixture[str],
) -> None:
    write("seven.C", "int seven() { return 7; }")
    status = run("root", "-l", "-b", "-q", "-e", "int i = 6", "-e", "i * 7", str(SIMPLE),
                 "seven.C", stdin="never\n")  # fmt: skip
    out = capsys.readouterr().out
    assert status == 7
    assert out.startswith("(int) 6\n(int) 42\nAttaching file ")
    assert out.endswith("\nProcessing seven.C...\n(int) 7\n")


def test_x_leaves_at_the_first_failure_as_it_runs(capsys: pytest.CaptureFixture[str]) -> None:
    """``-x`` is ROOT's exit on an exception: C++ failing as it runs, not code that did not
    compile."""
    assert run("root", "-l", "-x", "-e", "nope", "-e", "throw 3;", "-e", "1 + 1",
               stdin="2 + 2\n") == 1  # fmt: skip
    assert capsys.readouterr().out == "\n"


def test_the_logon_and_logoff_macros_run_around_the_session_unless_n(
    capsys: pytest.CaptureFixture[str],
) -> None:
    write("rootlogon.C", '{ printf("on\\n"); }')
    write("rootlogoff.C", '{ printf("off\\n"); }')
    assert run("root", "-l", stdin="1\n") == 0
    assert capsys.readouterr().out == "on\n(int) 1\noff\n"
    assert run("root", "-l", "-n", stdin="1\n") == 0
    assert capsys.readouterr().out == "(int) 1\n"


def test_exit_in_a_line_given_ends_the_session_before_the_prompt(
    capsys: pytest.CaptureFixture[str],
) -> None:
    write("seven.C", "int seven() { return 7; }")
    assert run("root", "-l", "-e", "exit(4);", "-e", "1", "seven.C", stdin="2\n") == 4
    assert capsys.readouterr().out == "\n"  # as root does before what the command line runs


def test_cint_names_the_root_subcommand_and_a_file_name_still_starts_the_shell() -> None:
    from xrdroot.cli import _as_shell

    assert _as_shell(["cint", "-l"]) == ["root", "-l"]
    assert _as_shell(["f.root"]) == ["shell", "f.root"]


# -- root's command line, as root.exe takes it (each checked against ROOT 6.40.04) ----------


def test_root_takes_its_flags_anywhere_and_its_lines_and_files_in_their_order() -> None:
    from xrdroot.cli.root import options

    given = options(["-l", "a.C", "-e", "x", "-b", "-q", "-x", "-n", "-t", "-a", "-memstat",
                     "-config", "c", "--web=off", "b.root", "-e"])  # fmt: skip
    assert given.items == [("file", "a.C"), ("e", "x"), ("file", "b.root"), ("e", "")]
    assert (given.no_banner, given.batch, given.quit, given.exit_on_error) == (True,) * 4
    assert (given.no_logon, given.threads, given.splash, given.memstat) == (True,) * 4
    assert options(["-?"]).help and options(["--version"]).version


def test_lines_and_macros_run_in_command_line_order_with_the_last_value_the_status(
    capsys: pytest.CaptureFixture[str],
) -> None:
    write("five.C", "int five() { return 5; }")
    write("v.C", 'void v() { printf("in v\\n"); }')
    status = run("root", "-l", "-b", "-q", "five.C()", "-e", 'printf("e1\\n")', "v.C",
                 "-e", 'printf("e2\\n")')  # fmt: skip
    assert status == 3  # printf's value, as root -q exits with it
    assert capsys.readouterr().out == (
        "Processing five.C()...\n(int) 5\ne1\n(int) 3\nProcessing v.C...\nin v\ne2\n(int) 3\n"
    )


@pytest.mark.parametrize(
    ("lines", "status"),
    [(["int x = 4;"], 4), (["3;"], 3), (["double q = 2.5;"], 2), (["int a[2] = {1, 2};"], 0),
     (['printf("ab");'], 2), (["{ int a = 1; }"], 0), (["nonsense_x"], 0),
     (["syntax error here"], 1), ([".ls"], 1), ([".L nothing.C"], 0), ([".q"], 0),
     (["int y = 1;", "[]{}();"], 0), (['TH1F *h = new TH1F("h", "h", 1, 0, 1);'], 255)],
)  # fmt: skip
def test_q_exits_with_the_value_root_s_process_line_gives_the_last_line(
    lines: list[str], status: int
) -> None:
    argv = [word for line in lines for word in ("-e", line)]
    assert run("root", "-l", "-b", "-q", *argv) == status


def test_a_missing_file_ends_root_before_anything_runs(capsys: pytest.CaptureFixture[str]) -> None:
    write("five.C", "int five() { return 5; }")
    assert run("root", "-l", "-b", "-q", "five.C", "gone.C") == 2
    assert capsys.readouterr() == ("", "Error in <TApplication::GetOptions>: macro gone.C not "
                                   "found\n")  # fmt: skip
    assert run("root", "-l", "-b", "-q", "gone.root") == 2
    assert capsys.readouterr().err == (
        "Warning in <TApplication::GetOptions>: file gone.root not found\n"
        "root: unrecognized option 'gone.root'\nTry 'root --help' for more information.\n"
    )


def test_an_option_root_does_not_know_is_named_and_the_help_pointed_at(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """ROOT's own parser names every option it cannot read - a dash word it does not know,
    including ``"-e invalid"`` glued into one - then says where the help is, and runs
    nothing. Nothing of the command line runs, so a macro beside it is not processed."""
    write("five.C", "int five() { return 5; }")
    assert run("root", "-l", "-b", "-q", "-e invalid", "--no_exist") == 2
    said = capsys.readouterr()
    assert said.out == ""
    assert said.err == ("root: unrecognized option '-e invalid'\n"
                        "root: unrecognized option '--no_exist'\n"
                        "Try 'root --help' for more information.\n")  # fmt: skip
    # ``--web=off`` is an option ROOT takes and has nothing to do here, so the macro runs:
    # ``-q`` exits with the value it gave back, as it does for ``root -q five.C``.
    assert run("root", "-l", "-b", "-q", "--web=off", "five.C") == 5
    assert "Processing five.C" in capsys.readouterr().out


def test_a_macro_that_fails_ends_the_command_line_and_a_line_that_fails_does_not(
    capsys: pytest.CaptureFixture[str],
) -> None:
    write("bad.C", "int bad() { return 1 / 0; }")
    write("five.C", "int five() { return 5; }")
    assert run("root", "-l", "-b", "-q", "bad.C", "five.C") == 1
    assert "Processing five.C" not in capsys.readouterr().out
    assert run("root", "-l", "-b", "-q", "-e", "nope", "five.C") == 5
    assert run("root", "-l", "-b", "-q", "-e", ".x gone.C", "five.C") == 1


def test_gapplication_terminate_and_exit_in_a_macro_end_root_with_their_status() -> None:
    write("term.C", "void term() { gApplication->Terminate(7); }")
    write("ex.C", "void ex() { exit(9); }")
    assert run("root", "-l", "-b", "-q", "term.C") == 7
    assert run("root", "-l", "-b", "-q", "ex.C", "term.C") == 9
    assert run("root", "-l", "-b", "-q", "-e", "gApplication->Terminate()") == 0


def test_the_banner_shows_only_without_l_and_with_nothing_to_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run("root", "-b", "-q") == 0
    assert capsys.readouterr().out.startswith("xrdroot ")
    assert run("root", "-b", "-q", "-e", "1") == 1
    assert capsys.readouterr().out == "(int) 1\n"


def test_root_s_help_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert run("root", "-h") == 0
    assert capsys.readouterr().out.startswith("usage: root ")
    assert run("root", "--version") == 0
    assert capsys.readouterr().out.startswith("ROOT Version: 6.40.04")


def test_g_root_is_rint_in_a_root_session_and_py_root_again_after(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import xrdroot.pyroot as ROOT

    write("pw.C", 'void pw() { printf("%s %s %d\\n", gROOT->GetName(), gApplication->GetName(), '
          "gApplication->Argc()); }")  # fmt: skip
    assert run("root", "-l", "-b", "-q", "pw.C", "-e", ".pwd") == 1
    assert capsys.readouterr().out == (
        "Processing pw.C...\nRint TRint 7\nCurrent directory: Rint:/\nCurrent style:     Modern\n"
    )
    assert ROOT.gROOT.GetName() == "PyROOT"


def test_a_macro_compiled_with_aclic_on_the_command_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    write("sq.C", "int sq(int n) { return n * n; }")
    write("bad.C", "int bad() { return ; ; }}")
    assert run("root", "-l", "-b", "-q", "sq.C+(3)") == 9
    out = capsys.readouterr()
    assert out.out == "Processing sq.C+(3)...\n(int) 9\n" and "creating shared library" in out.err
    assert run("root", "-l", "-b", "-q", "-e", ".L sq.C+", "-e", "sq(4)") == 16
    assert run("root", "-l", "-b", "-q", "bad.C+") == 1
    assert capsys.readouterr().err.endswith("Error in <ACLiC>: Compilation failed!\n")


def test_return_on_the_command_line_hands_back_its_value() -> None:
    write("five.C", "int five() { return 5; }")
    assert run("root", "-l", "-b", "-q", "five.C", "-e", "return") == 0
    assert run("root", "-l", "-b", "-q", "-e", "return 3") == 3
    assert run("root", "-l", "-b", "-q", "-e", "int k = 2;", "-e", "return k + 1;") == 3


def test_a_macro_defined_on_the_command_line_is_defined_in_the_macros_run_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pycint import execute

    monkeypatch.setattr(execute, "DEFINES", [])
    write("stage.C", 'int stage() { std::string s = STAGE; return s == "first" ? 7 : 1; }')
    assert run("root", "-l", "-b", "-q", "-e", '#define STAGE "first"', "stage.C") == 7
    execute.process_line("#undef STAGE")
    execute.process_line('#define STAGE "second"')
    assert run("root", "-l", "-b", "-q", "stage.C") == 1
    assert execute.session_dialect() is execute.session_dialect()


def test_dot_typedef_lists_a_macro_s_typedefs_as_cint_prints_them() -> None:
    write("ptrptr.C", "typedef void *** iterator_1;\n"
                      "class wrapper {\npublic:\n"
                      "typedef void ** const * iterator_2;\n};\n")
    prompt = Interpreter()
    typed(prompt, ".L ptrptr.C")
    assert typed(prompt, ".typedef") == [
        "List of typedefs",
        "ptrptr.C          1 typedef void *** iterator_1",
        "ptrptr.C          4 typedef void **const * wrapper::iterator_2",
    ]
    assert typed(prompt, ".typedef iterator_1") == [
        "ptrptr.C          1 typedef void *** iterator_1"
    ]
    assert typed(prompt, ".typedef nope") == ["Type nope is not defined"]


def test_dot_typedef_reads_the_typedefs_typed_at_the_prompt() -> None:
    prompt = Interpreter()
    typed(prompt, "typedef int myint;")
    said = typed(prompt, ".typedef myint")
    assert len(said) == 1
    assert said[0].startswith("ROOT_prompt_") and said[0].endswith("typedef int myint")


def test_the_sources_typedefs_are_read_from_are_macros_with_a_file() -> None:
    prompt = Interpreter()
    before = typed(prompt, ".typedef")
    commands.SOURCES["libThing.so"] = Path("libThing.so")
    commands.SOURCES["gone.C"] = Path("gone.C")
    try:
        assert typed(prompt, ".typedef") == before
    finally:
        del commands.SOURCES["libThing.so"], commands.SOURCES["gone.C"]


def test_dot_u_forgets_the_typedefs_of_the_macro_it_unloads() -> None:
    write("typed.C", "typedef int t14_myint_t;\nint twice(int x) { return 2 * x; }\n")
    prompt = Interpreter()
    assert typed(prompt, ".L typed.C") == []
    assert typed(prompt, ".typedef t14_myint_t") == [
        "typed.C           1 typedef int t14_myint_t"
    ]  # fmt: skip
    assert typed(prompt, ".U typed.C", ".typedef t14_myint_t", "twice(1)") == [
        "Type t14_myint_t is not defined",
        "ROOT_prompt_4:1:1: error: use of undeclared identifier 'twice'",
    ]  # fmt: skip


def test_the_interpreter_s_typedef_walk_lists_the_typedefs_the_session_knows() -> None:
    """``gInterpreter->TypedefInfo_*`` reads this list, so it names the same typedefs."""
    write("walk.C", "typedef void *** walked_1;\n")
    prompt = Interpreter()
    typed(prompt, ".L walk.C")
    assert ("walked_1", "void ***") in commands.session_typedef_infos()


def test_the_typedef_walk_is_empty_while_a_session_declared_no_typedef(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A macro that declared none walks an empty table, as ``assertTypedefIter.ref`` has it."""
    prompt = Interpreter()
    typed(prompt, "int nothing_declared = 0;")  # a unit of its own, with no typedef
    monkeypatch.setattr(commands, "SOURCES", {})
    assert commands.session_typedef_infos() == []


def test_dot_typedef_lists_the_typedefs_of_the_headers_a_macro_includes() -> None:
    write("deep.h", "typedef short deep_t;\n")
    write("mid.h", '#include "deep.h"\ntypedef double mid_t;\n')
    write("macro.C", '#include "mid.h"\n#include "deep.h"\ntypedef int own_t;\n'
                      "int m() { return 6; }\n")
    prompt = Interpreter()
    typed(prompt, ".L macro.C")
    # roottest/cling/typedef and ROOT: a header's typedefs are listed where its #include
    # stands, named by the header, and an unguarded header included twice is listed twice.
    # The registry outlives a session (a test's macros are all in one directory), so the
    # listing is read with only this test's sources in it.
    kept = dict(commands.SOURCES)
    try:
        commands.SOURCES.clear()
        assert typed(prompt, ".typedef") == [
            "List of typedefs",
            "deep.h            1 typedef short deep_t",
            "mid.h             2 typedef double mid_t",
            "deep.h            1 typedef short deep_t",
            "macro.C           3 typedef int own_t",
        ]
    finally:
        commands.SOURCES.clear()
        commands.SOURCES.update(kept)


def test_a_quoted_include_looks_in_a_directory_dot_i_added(tmp_path: Path) -> None:
    (tmp_path / "inc").mkdir()
    (tmp_path / "inc" / "away.h").write_text("typedef long away_t;\n")
    write("macro.C", '#include "away.h"\ntypedef int local_t;\nint m() { return 7; }\n')
    prompt = Interpreter()
    assert typed(prompt, ".I inc", ".L macro.C", ".typedef away_t") == [
        "away.h            1 typedef long away_t"
    ]


def test_a_header_that_includes_itself_is_read_once_round() -> None:
    write("a.h", '#pragma once\n#include "b.h"\ntypedef char a_t;\n')
    write("b.h", '#pragma once\n#include "a.h"\ntypedef float b_t;\n')
    write("macro.C", '#include "a.h"\nint m() { return 8; }\n')
    prompt = Interpreter()
    typed(prompt, ".L macro.C")
    assert typed(prompt, ".typedef a_t", ".typedef b_t") == [
        "a.h               3 typedef char a_t",
        "b.h               3 typedef float b_t",
    ]


def test_a_header_that_is_not_there_declares_no_typedefs() -> None:
    write("macro.C", '#include "nowhere-at-all.h"\ntypedef short hole_t;\nint m() { return 9; }\n')
    prompt = Interpreter()
    assert typed(prompt, ".L macro.C", ".typedef hole_t") == [
        "macro.C           2 typedef short hole_t"
    ]


def test_dot_autodict_keeps_cling_s_switch_and_says_nothing() -> None:
    prompt = Interpreter()
    assert typed(prompt, ".autodict", ".autodict 0", ".autodict 1", ".autodict off") == []
    assert vars(prompt)["autodict"] is False


def test_a_reset_is_refused_in_roots_own_words() -> None:
    """ROOT 6.40 answers ``.reset`` with its own message and names the call that resets."""
    prompt = Interpreter()
    assert typed(prompt, ".reset") == [
        "*** .reset not allowed, please use gROOT->Reset() ***"
    ]
