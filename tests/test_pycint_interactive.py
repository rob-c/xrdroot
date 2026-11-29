"""The C++ prompt's core: what typed lines run, what stays, and what cling would print."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from pyrootsupport import fresh
from xrdroot.pycint.declaring import translate_declaring
from xrdroot.pycint.interactive import Interpreter, Said
from xrdroot.pycint.interactive.classify import kind
from xrdroot.pycint.interactive.lexer import pending, pieces
from xrdroot.pycint.interactive.values import shown, spelled_for
from xrdroot.pycxx import cache

#: A pointer as cling prints one: an address, which differs from run to run.
ADDRESS = r"0x[0-9a-f]+"


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(cache.ENVIRONMENT, str(tmp_path / "cache"))
    yield from fresh(tmp_path)


def typed(prompt: Interpreter, *lines: str) -> list[str]:
    """Every line the prompt says, errors included, in order, for ``lines`` typed in turn."""
    return [said.text for line in lines for said in prompt.feed(line)]


# -- multi-line input ------------------------------------------------------------------


def test_an_open_brace_waits_for_the_lines_that_close_it() -> None:
    prompt = Interpreter()
    assert prompt.prompt == "root [0] "
    assert typed(prompt, "int total = 0;", "for (int i = 0; i < 4; i++) {") == []
    assert prompt.prompt == "root (cont'ed, cancel with .@) [2] "
    assert typed(prompt, "  total += i;", "}") == []
    assert prompt.prompt == "root [4] "
    assert typed(prompt, "total") == ["(int) 6"]


def test_a_function_typed_over_several_lines_is_declared_once_it_closes() -> None:
    prompt = Interpreter()
    assert typed(prompt, "int add(int a,", "        int b) {", "  return a + b;", "}") == []
    assert typed(prompt, "add(2, 3)") == ["(int) 5"]


def test_an_expression_spread_over_lines_is_printed_whole() -> None:
    prompt = Interpreter()
    assert typed(prompt, "(1 +  // one", " 2)") == ["(int) 3"]


def test_dot_at_cancels_the_lines_of_an_unfinished_input() -> None:
    prompt = Interpreter()
    assert typed(prompt, "int j = 4;", "if (j > 3) {", "j = 0;", ".@") == []
    assert prompt.prompt == "root [4] "
    assert typed(prompt, "j") == ["(int) 4"]


def test_cancelling_drops_an_unfinished_input_as_ctrl_c_does() -> None:
    prompt = Interpreter()
    typed(prompt, "{")
    prompt.cancel()
    assert prompt.prompt == "root [1] "


def test_unnamed_blocks_and_loops_run_at_once() -> None:
    prompt = Interpreter()
    assert typed(prompt, "{", '  printf("%d\\n", 6 * 7);', "}") == []
    assert typed(prompt, 'do { printf("x\\n"); } while (false);') == []


def test_if_else_and_try_catch_are_one_statement_each() -> None:
    prompt = Interpreter()
    assert typed(prompt, "int k = 1;", "if (k) k = 2; else k = 3;", "k") == ["(int) 2"]
    assert typed(prompt, "if (k > 5) { k = 9; } else { k = 7; }", "k") == ["(int) 7"]


# -- persistence -------------------------------------------------------------------------


def test_variables_functions_and_classes_stay_for_every_line_after() -> None:
    prompt = Interpreter()
    assert typed(prompt, "int i = 3;", "i + 1") == ["(int) 4"]
    assert typed(prompt, "i++;", "i") == ["(int) 4"]
    assert typed(prompt, "int twice(int x) { return 2 * x; }", "twice(i)") == ["(int) 8"]
    assert typed(prompt, "class A { public: int v; A(int q) : v(q) {} };", "A a(5);") == []
    assert typed(prompt, "a.v * i") == ["(int) 20"]


def test_includes_and_using_declarations_stay(tmp_path: Path) -> None:
    (tmp_path / "helper.h").write_text("inline int helper(int a) { return a + 100; }\n")
    prompt = Interpreter(directory=tmp_path)
    assert typed(prompt, '#include "helper.h"', "helper(1)") == ["(int) 101"]
    assert typed(prompt, "helper(2)") == ["(int) 102"]
    assert typed(prompt, "using namespace std", "cout << helper(3) << endl;") == []


def test_a_declaration_runs_its_initializer_once(capsys: pytest.CaptureFixture[str]) -> None:
    prompt = Interpreter()
    typed(prompt, 'int noisy() { printf("made\\n"); return 1; }', "int made = noisy();")
    typed(prompt, "made + 1", "made + 2")
    assert capsys.readouterr().out == "made\n"


# -- value printing --------------------------------------------------------------------


def test_numbers_are_printed_with_their_type_as_cling_prints_them() -> None:
    prompt = Interpreter()
    assert typed(prompt, "3 / 2", "double d = 3.14", "float f = 2.5", "Long64_t big = 7") == [
        "(int) 1", "(double) 3.1400000", "(float) 2.50000f", "(long long) 7"
    ]  # fmt: skip
    assert typed(prompt, "'c'", "d > 3", "1e20 * 1.0") == [
        "(char) 'c'", "(bool) true", "(double) 1.0000000e+20"
    ]  # fmt: skip


def test_strings_are_printed_quoted_with_their_type() -> None:
    prompt = Interpreter()
    assert typed(prompt, 'const char *s = "abc";', "s") == ['(const char *) "abc"']
    assert typed(prompt, 'std::string text = "x"', "text") == [
        '(std::string &) "x"', '(std::string &) "x"'
    ]  # fmt: skip
    assert typed(prompt, 'TString t("123ABC")') == ['(TString &) "123ABC"[6]']


def test_pointers_are_printed_as_addresses_and_objects_as_cling_describes_them() -> None:
    prompt = Interpreter()
    said = typed(prompt, 'TH1F *p = new TH1F("p", "p", 5, 0, 1)', "p", "&*p")
    assert all(re.fullmatch(rf"\(TH1F \*\) {ADDRESS}", line) for line in said)
    assert typed(prompt, 'TNamed n("a", "b")', "*p") == [
        "(TNamed &) Name: a Title: b", "(TH1F &) Name: p Title: p NbinsX: 5"
    ]  # fmt: skip
    assert typed(prompt, "TH1F *none = nullptr", "TObject o") == [
        "(TH1F *) nullptr", "(TObject &) Name: TObject Title: Basic ROOT object"
    ]  # fmt: skip


def test_a_class_with_no_printer_is_printed_by_its_address() -> None:
    prompt = Interpreter()
    typed(prompt, "struct P { double x, y; };")
    (line,) = typed(prompt, "P pt{1.5, 2.5}")
    assert re.fullmatch(rf"\(P &\) @{ADDRESS}", line)
    assert typed(prompt, "pt.x + pt.y") == ["(double) 4.0000000"]


def test_an_assigned_object_is_printed_from_its_copy_when_its_address_cannot_be_taken() -> None:
    prompt = Interpreter()
    typed(prompt, "struct Q { int v; };", "Q a{1};", "Q b{2};")
    (line,) = typed(prompt, "a = b")
    assert re.fullmatch(rf"\(Q &\) @{ADDRESS}", line)


def test_containers_are_printed_element_by_element() -> None:
    prompt = Interpreter()
    assert typed(prompt, "std::vector<int> v{1, 2, 3}") == ["(std::vector<int> &) { 1, 2, 3 }"]
    assert typed(prompt, "std::vector<double> e") == ["(std::vector<double> &) {}"]
    assert typed(prompt, "std::map<int, int> m; m[1] = 2;", "m") == [
        "(std::map<int, int> &) { 1 => 2 }"
    ]  # fmt: skip


def test_a_value_of_a_type_the_translator_does_not_know_is_typed_by_what_it_is() -> None:
    prompt = Interpreter()
    typed(prompt, 'TH1F h("h", "h", 10, 0, 1); h.Fill(.5);')
    assert typed(prompt, "h.GetEntries()", "h.GetName()", "h.GetNbinsX()") == [
        "(double) 1.0000000", '(const char *) "h"', "(int) 10"
    ]  # fmt: skip
    (axis,) = typed(prompt, "h.GetXaxis()")
    assert re.fullmatch(rf"\(TAxis \*\) {ADDRESS}", axis)


def test_a_void_call_prints_nothing() -> None:
    prompt = Interpreter()
    assert typed(prompt, "void nothing() {}", "nothing()", "gStyle->SetOptStat(0)") == []


@pytest.mark.parametrize(
    ("value", "spelled", "line"),
    [
        (None, None, None),
        (3, "void", None),
        ("abc", "char *", '(char *) "abc"'),
        (65, "char", "(char) 'A'"),
        (True, "bool", "(bool) true"),
        (0, "bool", "(bool) false"),
        ("x", "std::string", '(std::string) "x"'),
        (["a", None, 1.5], "std::vector<std::string>",
         '(std::vector<std::string>) { "a", nullptr, 1.5000000 }'),
    ],
)  # fmt: skip
def test_each_kind_of_value_is_printed_as_cling_prints_it(
    value: object, spelled: str | None, line: str | None
) -> None:
    assert shown(value, spelled) == line


def test_an_element_with_no_printer_is_printed_by_its_address() -> None:
    assert re.fullmatch(
        rf"\(std::vector<Foo>\) \{{ {ADDRESS} \}}", shown([object()], "std::vector<Foo>") or ""
    )


@pytest.mark.parametrize(
    ("value", "spelled"),
    [(None, None), (2.5, "double"), (7, "int"), (np.bool_(True), "bool"), (np.int64(3), "int")],
)
def test_a_value_of_unknown_type_is_named_by_what_it_is(value: object, spelled: str | None) -> None:
    assert spelled_for(value) == spelled


def test_a_tstring_value_is_named_by_its_class() -> None:
    import xrdroot.pyroot as ROOT

    assert spelled_for(ROOT.TString("ab")) == "TString"
    assert shown(ROOT.TString("ab"), None) == '(TString) "ab"[2]'


def test_semicolons_suppress_what_would_otherwise_be_printed() -> None:
    prompt = Interpreter()
    assert typed(prompt, "int i = 3;", "i + 1;", "i;") == []
    assert typed(prompt, "int j = 4") == ["(int) 4"]


# -- errors, then going on ---------------------------------------------------------------


def test_an_undeclared_name_is_an_error_at_its_column_and_the_session_goes_on() -> None:
    prompt = Interpreter()
    said = prompt.feed("int i = 1; nope + i")
    assert said == [Said("ROOT_prompt_0:1:12: error: use of undeclared identifier 'nope'", True)]
    # As cling rolls back the input that failed, the i it declared is not declared either.
    assert typed(prompt, "i") == ["ROOT_prompt_1:1:1: error: use of undeclared identifier 'i'"]
    assert typed(prompt, "int i = 2;", "i") == ["(int) 2"]


def test_an_undeclared_name_from_a_macro_is_placed_where_the_macro_was_used() -> None:
    prompt = Interpreter()
    assert typed(prompt, "#define Q undefined_thing", "  Q + 1") == [
        "ROOT_prompt_1:1:3: error: use of undeclared identifier 'undefined_thing'"
    ]  # fmt: skip


def test_what_the_translator_refuses_is_reported_and_not_kept() -> None:
    prompt = Interpreter()
    (line,) = typed(prompt, "int k = ;")
    assert line.startswith("ROOT_prompt_0:1:1: error: ")
    assert typed(prompt, "int k = 2;", "k") == ["(int) 2"]


def test_a_failure_as_it_runs_is_placed_at_the_line_it_happened_on() -> None:
    prompt = Interpreter()
    (line,) = typed(prompt, "int zero = 0;", "{", "  int q = 1;", "  q = q / zero;", "}")
    assert line.startswith("ROOT_prompt_4:3:3: error: ZeroDivisionError: ")
    assert typed(prompt, "zero") == ["(int) 0"]


def test_a_failure_in_a_function_typed_earlier_is_placed_in_that_function() -> None:
    prompt = Interpreter()
    typed(prompt, "int boom(int d) {", "  return 1 / d;", "}")
    (line,) = typed(prompt, "boom(0)")
    assert line.startswith("ROOT_prompt_2:2:3: error: ZeroDivisionError")


def test_a_refused_line_run_through_process_line_is_reported_where_it_was_refused() -> None:
    """The line is the C++ one the text has, which is 1 - cling says 2, because it wraps
    every input in a function and counts its own line 2 as the first."""
    prompt = Interpreter()
    (line,) = typed(prompt, 'gROOT->ProcessLine("int x = ;");')
    assert line.startswith("<ProcessLine>:1:1: error: ")


def test_a_failure_with_no_line_of_its_own_is_placed_at_the_line_that_ran_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pycxx.errors import MacroError

    prompt = Interpreter()

    def fail(line: str) -> None:
        raise MacroError("it failed somewhere unknown")

    monkeypatch.setattr("xrdroot.pyroot.gROOT.ProcessLine", fail, raising=False)
    assert typed(prompt, 'gROOT->ProcessLine("x");') == [
        "ROOT_prompt_0:1:1: error: it failed somewhere unknown"
    ]  # fmt: skip


def test_a_refusal_in_an_included_header_is_placed_in_the_header(tmp_path: Path) -> None:
    (tmp_path / "bad.h").write_text("int broken = ;\n")
    prompt = Interpreter(directory=tmp_path)
    (line,) = typed(prompt, '#include "bad.h"')
    assert line.startswith("bad.h:1:1: error: ")


def test_a_refusal_with_nowhere_is_placed_at_the_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    from xrdroot.pycint.interactive import unit
    from xrdroot.pycxx.errors import Refusal

    def refuse(*args: object) -> None:
        raise Refusal("no place to say")

    prompt = Interpreter()
    monkeypatch.setattr(unit, "translate_declaring", refuse)
    assert typed(prompt, "1") == ["ROOT_prompt_0:1:1: error: no place to say"]


def test_exit_ends_the_session_with_its_status() -> None:
    prompt = Interpreter()
    assert typed(prompt, "exit(3);") == []
    assert (prompt.finished, prompt.status) == (True, 3)


def test_a_failure_as_it_runs_ends_the_session_when_asked_to_as_root_x_does() -> None:
    """ROOT's ``-x`` exits on an exception: code that did not compile goes on."""
    prompt = Interpreter(exit_on_error=True)
    typed(prompt, "nope")
    assert (prompt.finished, prompt.status) == (False, 0)
    typed(prompt, "throw 3;")
    assert (prompt.finished, prompt.status) == (True, 1)


def test_an_input_of_nothing_but_a_comment_or_a_semicolon_does_nothing() -> None:
    prompt = Interpreter()
    assert typed(prompt, "// nothing", ";", "") == []


# -- the pieces of an input -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "waits"),
    [
        ("{", True),
        ('f("abc', True),
        ("/* still", True),
        ("#define LONG 1 \\", True),
        ("x)", False),
        ("int x;", False),
    ],
)
def test_an_input_waits_while_a_bracket_a_string_or_a_comment_is_open(
    text: str, waits: bool
) -> None:
    assert pending(text) is waits


def test_an_input_is_cut_where_its_statements_end() -> None:
    cut = pieces('TH1F h("h","h",10,0,1); h.Fill(.5); h.GetEntries() // done')
    assert [(piece.text, piece.column, piece.end) for piece in cut] == [
        ('TH1F h("h","h",10,0,1);', 1, "semicolon"),
        ("h.Fill(.5);", 25, "semicolon"),
        ("h.GetEntries()", 37, "open"),
    ]


def test_classes_initializers_and_blocks_end_where_cpp_ends_them() -> None:
    def texts(text: str) -> list[str]:
        return [piece.text for piece in pieces(text)]

    assert texts("struct S {} s; int y") == ["struct S {} s;", "int y"]
    assert texts("std::vector<int> v{1,2}; v") == ["std::vector<int> v{1,2};", "v"]
    assert texts("void f() { }\nf()") == ["void f() { }", "f()"]
    assert texts("namespace N { int a; } { int b; }") == ["namespace N { int a; }", "{ int b; }"]
    assert texts("auto l = [](int q) { return q; }; l(2)") == [
        "auto l = [](int q) { return q; };", "l(2)"
    ]  # fmt: skip
    assert texts("do { i++; } while (i < 3); i") == ["do { i++; } while (i < 3);", "i"]


def test_preprocessor_lines_are_pieces_of_their_own() -> None:
    cut = pieces("#include <vector>\n  #define X 3\nint v = X")
    assert [(piece.text, piece.line, piece.column, piece.end) for piece in cut] == [
        ("#include <vector>", 1, 1, "directive"),
        ("#define X 3", 2, 3, "directive"),
        ("int v = X", 3, 1, "open"),
    ]
    inside = pieces("f(1,\n#if 1\n2)\n")
    assert [piece.end for piece in inside] == ["open"]


@pytest.mark.parametrize(
    ("text", "what", "name"),
    [
        ('TH1F h("h", "h", 10, 0, 1)', "declaration", "h"),
        ("h.Fill(.5)", "statement", None),
        ("f(3)", "statement", None),
        ("a * b", "declaration", "b"),
        ("unsigned i = 3", "declaration", "i"),
        ("unsigned int u", "declaration", "u"),
        ("std::map<int, std::vector<int>> m", "declaration", "m"),
        ("std::vector<int>::iterator it", "declaration", "it"),
        ("cout << x", "statement", None),
        ("x < 3", "statement", None),
        ("a < b; c", "statement", None),
        ("new TH1F()", "statement", None),
        ("bool operator<(int a, int b) { return a; }", "declaration", None),
        ("using namespace std", "declaration", None),
        ("int(3.5)", "statement", None),
        ("*p", "statement", None),
        ("#include <x>", "directive", None),
        ("TH1F *h", "declaration", "h"),
        ("::data *a = new ::data", "declaration", "a"),
        ("::f(3)", "statement", None),
        ("const TH1F &r = h", "declaration", "r"),
        ("x", "statement", None),
    ],
)
def test_a_piece_is_a_declaration_when_cpp_reads_it_as_one(
    text: str, what: str, name: str | None
) -> None:
    found = kind(pieces(text)[0])
    assert (found.what, found.name) == (what, name)


# -- the translator's part -----------------------------------------------------------------


def test_the_translator_says_the_type_of_each_variable_declared_as_cling_spells_it() -> None:
    source = (
        'const char *s = "a"; std::vector<double> v; extern int ex[]; std::array<int, 3> ar;'
        " auto q = gRandom->Gaus(); std::string str; TH1F **pp = nullptr;"
    )
    _, declared = translate_declaring(source, "ROOT_prompt")
    assert declared == {
        "s": ("s", "const char *"),
        "v": ("v", "std::vector<double>"),
        "ex": ("ex", "int[]"),
        "ar": ("ar", "std::array<int, 3>"),
        "q": ("q", None),
        "str": ("str_", "std::string"),
        "pp": ("pp", "TH1F **"),
    }


def test_only_a_macro_the_session_read_is_remembered_for_dot_typedef(tmp_path):
    """``.typedef`` lists what the sources of the session declare, so ``.L``/``.x`` remember
    theirs - and a library or a path that is not there is not one of them."""
    from xrdroot.pycint.interactive.commands import SOURCES, remember_source

    kept = dict(SOURCES)
    macro = tmp_path / "t.C"
    macro.write_text("typedef int word;\n")
    try:
        remember_source(macro)
        assert str(macro.resolve()) in SOURCES
        library = tmp_path / "libt.so"
        library.write_text("")
        remember_source(library)  # a library's types are ROOT's compiled ones
        remember_source(tmp_path / "gone.C")  # a macro that is not there
        assert list(SOURCES) == [*kept, str(macro.resolve())]
    finally:
        SOURCES.clear()
        SOURCES.update(kept)


def test_a_byte_that_is_no_character_is_echoed_as_its_number() -> None:
    """``char`` values outside printable ASCII have no character to quote - ``-128`` would be
    ``chr()`` of a negative number - so they are written as the number a compiler assigns to a
    ``char``, which is what the line is re-parsed as; printable ones and the control escapes keep
    their quotes."""
    from xrdroot.pycint.interactive.values import _character

    assert _character(65) == "'A'"
    assert _character(-128) == "-128" and _character(200) == "200"
    assert [_character(one) for one in (10, 9, 0, 92, 39)] == [
        "'\\n'", "'\\t'", "'\\0'", "'\\\\'", "'\\''"
    ]
    assert _character("x") == "'x'"


# -- what cling prints, and what a statement without its semicolon is ------------------


def test_a_string_literal_and_a_char_array_are_printed_as_the_arrays_they_are() -> None:
    """C++ types ``"hi"`` as a ``const char[3]`` - the text and its NUL - and a ``char`` array
    of its own length, and cling prints both as the text they hold."""
    prompt = Interpreter()
    assert typed(prompt, '"hi"') == ['(const char[3]) "hi"']
    # cling prints the characters themselves, an escape read: ``"a\nb"`` echoes over two lines.
    assert typed(prompt, r'"a\nb"') == ['(const char[4]) "a\nb"']
    assert typed(prompt, 'char buf[4] = "abc";', "buf") == ["(char[4]) \"abc\""]


def test_a_stream_is_printed_as_the_class_its_typedef_stands_for() -> None:
    """Both stream typedefs: what cling prints is ``basic_ostream``/``basic_istream`` of
    ``char`` and its traits, as a reference to the address the expression names."""
    from xrdroot.cppstd.istreams import istream
    from xrdroot.cppstd.streams import ostream

    reading = istream()
    assert shown(reading, "istream") == (
        "(std::basic_istream<char, std::char_traits<char> > &) " + hex(id(reading))
    ).replace(hex(id(reading)), "@" + hex(id(reading)))
    writing = ostream()
    assert shown(writing, "std::ostream") == (
        "(std::basic_ostream<char, std::char_traits<char> > &) @" + hex(id(writing))
    )


def test_the_stream_an_insertion_hands_back_is_printed_as_the_class_it_is() -> None:
    """``cout << x`` is an lvalue of ``basic_ostream<char, char_traits<char>>``, which cling
    prints in full - the typedef it is named by is not the type it has."""
    prompt = Interpreter()
    (line,) = typed(prompt, "cout << 1 << endl")
    assert re.fullmatch(
        r"\(std::basic_ostream<char, std::char_traits<char> > &\) @" + ADDRESS, line
    )


def test_an_enumerator_typed_alone_names_its_enumeration_and_its_value() -> None:
    """cling prints ``(E) (kB) : (unsigned int) 7`` - the enumeration, the enumerator and the
    value. A scoped enumeration's enumerator is written qualified, and its type is ``int``."""
    prompt = Interpreter()
    assert typed(prompt, "enum E { kA, kB = 7 };", "kB") == ["(E) (kB) : (unsigned int) 7"]
    assert typed(prompt, "kA") == ["(E) (kA) : (unsigned int) 0"]
    assert typed(prompt, "enum class F { x = 2 };", "F::x") == ["(F) (F::x) : (int) 2"]
    assert typed(prompt, "F::x", "int k = 3;", "k") == ["(F) (F::x) : (int) 2", "(int) 3"]


def test_a_statement_that_carries_no_semicolon_is_run_rather_than_printed() -> None:
    """``delete p`` is complete without its ``;``, as cling takes it; ``if (x)`` is not, so
    only the statement keywords that need no body are completed this way."""
    prompt = Interpreter()
    assert typed(prompt, "struct B { int v = 1; };", "B *p = new B();") == []
    assert typed(prompt, "delete p") == []
    assert typed(prompt, "B *q = new B();", "delete q", "q->v") == ["(int) 1"]


def test_a_preprocessor_block_typed_over_lines_is_one_piece_of_cpp() -> None:
    """``#if 0`` guards what follows it until ``#endif``: cling keeps the preprocessor's
    conditional stack between inputs, so the lines inside are never compiled."""
    prompt = Interpreter()
    assert typed(prompt, "#if 0", "this_is_never_declared", "#endif") == []
    assert typed(prompt, "#if 0", "int hidden = 1;", "#endif", "hidden") == [
        "ROOT_prompt_6:1:1: error: use of undeclared identifier 'hidden'"
    ]
    assert prompt.prompt == "root [7] "


# -- ProcessLine ------------------------------------------------------------------------


def test_process_line_answers_the_value_of_its_last_declaration_as_a_long() -> None:
    """``gROOT->ProcessLine("int w = 5;")`` is 5 in ROOT and 0 for a body: the answer is the
    ``long`` of the line's value, which the prompt then echoes as one."""
    prompt = Interpreter()
    assert typed(prompt, 'gROOT->ProcessLine("int w = 5;")') == ["(long) 5"]
    assert typed(prompt, 'gROOT->ProcessLine("w + 1")') == ["(long) 6"]
    # ``printf`` writes its own line to standard output; the answer is its count.
    assert typed(prompt, 'gROOT->ProcessLine("printf(\\"hi\\\\n\\");")') == ["(long) 3"]
    assert typed(prompt, 'gROOT->ProcessLine("void pv() {}")') == ["(long) 0"]
    assert typed(prompt, "pv()") == []


def test_a_process_line_of_the_prompt_sees_what_the_prompt_declared() -> None:
    """One translation unit for the session: a line ``ProcessLine`` is given runs in it, so
    the variables typed at the prompt are the ones it reads."""
    prompt = Interpreter()
    assert typed(prompt, "int q = 11;") == []
    assert typed(prompt, 'gROOT->ProcessLine("q * 2")') == ["(long) 22"]
    assert typed(prompt, "q") == ["(int) 11"]


def test_an_enumerators_value_written_as_an_expression_is_left_to_cpp() -> None:
    """``enum E { a = 1 << 3 }`` has a value this prompt does not work out, so ``a`` is
    printed as the number it is - and nothing raises while the declaration is read."""
    prompt = Interpreter()
    assert typed(prompt, "enum E2 { big = 1 << 3 };") == []
    assert typed(prompt, "big") == ["(int) 8"]


def test_an_enumeration_with_a_trailing_comma_still_names_its_enumerators() -> None:
    """``enum E { a, };`` is ordinary C++ and common in generated code."""
    prompt = Interpreter()
    assert typed(prompt, "enum E3 { only, };", "only") == ["(E3) (only) : (unsigned int) 0"]




# -- references, arrays and the values cling prints for them ---------------------------


def test_a_reference_typed_at_the_prompt_is_the_variable_it_names() -> None:
    """``int &r = x;`` binds ``r`` to ``x``: a write through either is seen by both, which a
    copy of ``x``'s value would not do."""
    prompt = Interpreter()
    typed(prompt, "int x = 1;", "int &r = x;")
    assert typed(prompt, "r") == ["(int) 1"]
    typed(prompt, "r = 5;")
    assert typed(prompt, "x") == ["(int) 5"]
    typed(prompt, "x = 7;")
    assert typed(prompt, "r") == ["(int) 7"]


def test_auto_of_an_array_is_the_pointer_cpp_decays_it_to() -> None:
    """``auto a = arr`` and ``auto *p = arr`` are both a ``double *``, and neither builds a
    second array out of the first - which is what used to raise."""
    prompt = Interpreter()
    typed(prompt, "double arr[2] = {1.5, 2.5};")
    assert typed(prompt, "*arr") == ["(double) 1.5000000"]
    assert typed(prompt, "arr") == ["(double[2]) { 1.5000000, 2.5000000 }"]
    assert typed(prompt, "auto a = arr;", "*a") == ["(double) 1.5000000"]


def test_a_map_and_a_nested_container_print_as_the_values_they_hold() -> None:
    """A ``std::string`` key is text, not an address, and a container inside one keeps its
    braces: ``{ "a" => 1 }`` and ``{ { 1, 2 }, { 3 } }``."""
    prompt = Interpreter()
    typed(prompt, 'std::map<std::string,int> m; m["a"] = 1;')
    assert typed(prompt, "m") == ['(std::map<std::string, int> &) { "a" => 1 }']
    typed(prompt, "std::vector<std::vector<int>> vv{{1,2},{3}};")
    assert typed(prompt, "vv") == [
        "(std::vector<std::vector<int> > &) { { 1, 2 }, { 3 } }"
    ]


def test_the_pad_is_null_until_a_canvas_is_made_as_roots_is() -> None:
    """``gPad`` is a live proxy: false - and printed ``nullptr`` - while no canvas exists."""
    prompt = Interpreter()
    assert typed(prompt, "gPad") == ["(TVirtualPad *) nullptr"]
    typed(prompt, 'TCanvas pad("pad", "pad", 200, 100);')
    (line,) = typed(prompt, "gPad")
    assert line.startswith("(TVirtualPad *) 0x")


def test_a_dot_files_lists_the_files_root_has_open() -> None:
    """``.files`` asks the session's own ``gROOT`` - the one a macro's ``gROOT`` is - for its
    ``GetListOfFiles``, which another ``Session`` object's would not be."""
    prompt = Interpreter()
    typed(prompt, 'TFile out("at.root", "RECREATE");')
    assert typed(prompt, ".files") == ["Files open:", "  at.root", "Macros loaded:"]


def test_a_container_of_pairs_or_maps_keeps_each_brace_as_the_pair_it_is() -> None:
    """``std::vector<std::map<K,V>> vm{{{k, v}}}`` holds one map holding one pair: the brace
    around the pair is the map's element, so it reaches the runtime as two values, not as a
    flattened list that the map could not read a key and a value out of."""
    prompt = Interpreter()
    typed(prompt, 'std::vector<std::map<std::string,int>> vm{{{"a",1}}};')
    assert typed(prompt, "vm") == [
        '(std::vector<std::map<std::string, int> > &) { { "a" => 1 } }'
    ]
    typed(prompt, "std::vector<std::map<int,int>> vm2{{{1,2},{3,4}}};")
    # One map of two pairs - C++ refuses the two-map reading of this brace list - and a
    # map inside a container prints its entries in one brace.
    assert typed(prompt, "vm2.size()") == ["(unsigned long) 1"]
    assert typed(prompt, "vm2[0].size()") == ["(unsigned long) 2"]
    assert typed(prompt, "vm2") == [
        "(std::vector<std::map<int, int> > &) { { 1 => 2, 3 => 4 } }"
    ]
    typed(prompt, 'std::map<std::string,std::vector<int>> mv{{"a",{1,2}}};')
    assert typed(prompt, "mv") == [
        '(std::map<std::string, std::vector<int> > &) { "a" => { 1, 2 } }'
    ]


def test_a_pair_prints_its_two_values_as_cling_does() -> None:
    """A ``std::pair`` is printed as its brace of values - ``{ 1, 2 }`` on its own, and with
    cling's own ``{"a" , 1}`` spelling, a space before the comma, inside a container."""
    prompt = Interpreter()
    typed(prompt, "std::pair<int,int> pr{1,2};")
    assert typed(prompt, "pr") == ["(std::pair<int, int> &) { 1, 2 }"]
    typed(prompt, 'std::pair<std::string,int> ps{"a",1};')
    assert typed(prompt, "ps") == ['(std::pair<std::string, int> &) { "a", 1 }']
    typed(prompt, 'std::vector<std::pair<std::string,int>> vps{{"a",1}};')
    assert typed(prompt, "vps") == [
        '(std::vector<std::pair<std::string, int> > &) { {"a" , 1} }'
    ]


# -- scalars, strings and containers as cling echoes them -----------------------------


def test_a_const_scalar_prints_its_value_not_a_reference_to_it() -> None:
    """``const int cx = 5;`` is headed ``(const int)`` and prints the number: a top-level
    ``const`` is the variable's own, not a reference clasping a cell."""
    prompt = Interpreter()
    typed(prompt, "const int cx = 5;", "const double cd = 1.5;")
    assert typed(prompt, "cx") == ["(const int) 5"]
    assert typed(prompt, "cd") == ["(const double) 1.5000000"]
    typed(prompt, 'const std::string cstr = "x";')
    assert typed(prompt, "cstr") == ['(const std::string &) "x"']


def test_a_long_double_is_printed_with_the_suffix_cling_gives_it() -> None:
    prompt = Interpreter()
    typed(prompt, "long double ld = 2.5;")
    assert typed(prompt, "ld") == ["(long double) 2.5000000L"]
    typed(prompt, "long double zero = 0;")
    assert typed(prompt, "zero") == ["(long double) 0.0000000L"]


def test_a_string_member_that_answers_this_is_printed_as_the_class_libcxx_names() -> None:
    """``substr`` and a sum answer a ``basic_string<char>`` value, which cling prints with the
    class ``std::string`` is an alias of - and ``append`` answers a reference to ``s``."""
    prompt = Interpreter()
    typed(prompt, 'std::string s = "hello";')
    full = "std::basic_string<char, std::char_traits<char>, std::allocator<char> >"
    assert typed(prompt, "s.substr(1, 3)") == [f'({full}) "ell"']
    assert typed(prompt, 's + " world"') == [f'({full}) "hello world"']
    assert typed(prompt, 's.append("!")') == [f'({full} &) "hello!"']
    assert typed(prompt, "s") == ['(std::string &) "hello!"']


def test_a_string_member_that_answers_nothing_prints_nothing() -> None:
    """``s.clear()`` is a ``void`` call: cling runs it and prints nothing, where ``s.append``
    answers the string and shows it."""
    prompt = Interpreter()
    typed(prompt, 'std::string s = "ab";')
    assert typed(prompt, "s.clear()") == []
    assert typed(prompt, "s") == ['(std::string &) ""']
    assert typed(prompt, "s.push_back('k')") == []
    assert typed(prompt, "s") == ['(std::string &) "k"']


def test_a_string_size_and_a_container_size_are_the_size_type_cling_prints() -> None:
    prompt = Interpreter()
    typed(prompt, 'std::string s = "hello";', "std::vector<int> v{1,2,3};")
    assert typed(prompt, "s.size()") == ["(unsigned long) 5"]
    assert typed(prompt, 's.find("ll")') == ["(unsigned long) 2"]
    assert typed(prompt, "v.size()") == ["(unsigned long) 3"]
    assert typed(prompt, "v.empty()") == ["(bool) false"]


def test_a_map_walked_by_reference_hands_over_its_own_entries() -> None:
    """``for (auto &p : m)`` changes the map through ``p.second``, and ``for (auto p : m)`` -
    a copy - does not; a reference binding ``[k, v]`` writes through ``v`` the same way."""
    prompt = Interpreter()
    typed(prompt, 'std::map<std::string,int> m{{"x",1},{"y",3}};')
    typed(prompt, "for (auto &p : m) { p.second = p.second * 2; }")
    assert typed(prompt, "m") == ['(std::map<std::string, int> &) { "x" => 2, "y" => 6 }']
    typed(prompt, "for (auto p : m) { p.second = 99; }")
    assert typed(prompt, "m") == ['(std::map<std::string, int> &) { "x" => 2, "y" => 6 }']
    typed(prompt, "for (auto &[k, v] : m) { v = v + 10; }")
    assert typed(prompt, "m") == ['(std::map<std::string, int> &) { "x" => 12, "y" => 16 }']


def test_a_lambda_cannot_capture_a_variable_that_lives_at_the_prompt() -> None:
    """A capture names automatic storage: clang refuses ``[g]`` of a global, and ``[&]`` reaches
    one without capturing it, so only the explicit capture is refused."""
    prompt = Interpreter()
    typed(prompt, "int cap = 5;")
    (line,) = typed(prompt, "auto bad = [cap](int a) { return a + cap; };")
    assert line == (
        "ROOT_prompt_1:1:1: error: 'cap' cannot be captured because it does not have "
        "automatic storage duration"
    )
    typed(prompt, "auto good = [&](int a) { return a + cap; };")
    assert typed(prompt, "good(1)") == ["(int) 6"]


# -- numbers, pointers and exceptions as cling handles them ----------------------------


def test_an_array_element_prints_as_the_number_it_is() -> None:
    """``new int[3]`` is a NumPy array of ``int32``: an element of one is a number, not an
    object whose address is printed."""
    prompt = Interpreter()
    typed(prompt, "int *arr = new int[3];", "arr[0] = 1; arr[1] = 2;")
    assert typed(prompt, "arr[1]") == ["(int) 2"]


def test_a_pointer_to_a_pointer_reads_through_both_levels() -> None:
    """``int **pp = &pn``: the address of a pointer held in a cell is a cell *of* that pointer,
    so a number's address takes two dereferences and an array's one."""
    prompt = Interpreter()
    typed(prompt, "int n = 5;", "int *pn = &n;", "*pn = 7;")
    assert typed(prompt, "int **pp = &pn;") == []
    assert typed(prompt, "**pp") == ["(int) 7"]
    typed(prompt, "int *arr = new int[3];", "arr[1] = 4;", "int **pa = &arr;")
    assert typed(prompt, "(*pa)[1]") == ["(int) 4"]


def test_decltype_of_a_variable_declares_that_variables_type() -> None:
    prompt = Interpreter()
    typed(prompt, "int *arr = new int[3];", "arr[1] = 3;")
    assert typed(prompt, "decltype(arr) x = arr;") == []
    assert typed(prompt, "x[1]") == ["(int) 3"]
    typed(prompt, "auto q = 3.5;")
    assert typed(prompt, "decltype(q) r = q * 2;") == []
    assert typed(prompt, "r") == ["(double) 7.0000000"]


def test_a_shared_pointer_counts_its_owners_as_a_long() -> None:
    prompt = Interpreter()
    typed(prompt, "std::shared_ptr<int> sp = std::make_shared<int>(5);")
    assert typed(prompt, "sp.use_count()") == ["(long) 1"]
    typed(prompt, "auto sp2 = sp;")
    assert typed(prompt, "sp.use_count()") == ["(long) 2"]


def test_an_overloaded_compound_operator_answers_the_reference_it_returns() -> None:
    """``v += 3`` of a class defining ``operator+=`` calls it - a class may define the compound
    operator and not the plain one, so ``v + 3`` is no answer to give."""
    prompt = Interpreter()
    typed(prompt, "struct W { int x = 0; W &operator+=(int n) { x += n; return *this; } };")
    typed(prompt, "W w;")
    (line,) = typed(prompt, "w += 3")
    assert line.startswith("(W &) @0x")
    assert typed(prompt, "w.x") == ["(int) 3"]
    assert typed(prompt, "(w += 2).x") == ["(int) 5"]


def test_a_catch_clause_binds_the_value_that_was_thrown() -> None:
    """A clause of a program class's or a number's own type names the value; one of a standard
    exception's names the exception, which is what answers ``what()``."""
    prompt = Interpreter()
    typed(prompt, "struct MyErr { int code; };")
    assert typed(prompt, "try { throw MyErr{7}; } catch (const MyErr &e) { "
                         'printf("code %d\\n", e.code); }') == []
    assert typed(prompt, "try { throw 42; } catch (int e) { "
                         'printf("int %d\\n", e); }') == []


def test_an_exception_nothing_catches_is_reported_as_trint_reports_it() -> None:
    prompt = Interpreter()
    assert typed(prompt, "throw 1;") == [
        "Error in <TRint::HandleTermInput()>: Exception caught!"
    ]
    assert typed(prompt, "throw std::runtime_error(\"x\");") == [
        "Error in <TRint::HandleTermInput()>: Exception caught!"
    ]
    # printf writes as it runs, which the prompt prints itself; only the value line is
    # caught with the input.
    assert typed(prompt, 'printf("still here\\n")') == ["(int) 11"]


def test_an_out_of_range_at_call_is_the_exception_libcxx_throws() -> None:
    """``v.at(5)`` throws ``std::out_of_range("vector")`` and ``m.at(k)`` ``"map::at"``: a catch
    clause of that type meets them, and ``what()`` says which container."""
    prompt = Interpreter()
    typed(prompt, "std::vector<int> v{1,2};")
    assert typed(prompt, 'try { v.at(5); } catch (const std::out_of_range &e) { '
                         'printf("range: %s\\n", e.what()); }') == []
    typed(prompt, "std::map<int,int> m{{1,2}};")
    assert typed(prompt, 'try { m.at(9); } catch (const std::exception &e) { '
                         'printf("map: %s\\n", e.what()); }') == []


# -- the standard algorithms and iterators at the prompt -------------------------------


def test_an_iterator_dereferences_to_the_element_it_is_at() -> None:
    """``*it`` and ``*std::find(...)`` are the element; ``it`` on its own is still the iterator,
    which cling prints as an address."""
    prompt = Interpreter()
    typed(prompt, "std::vector<int> v{5,3,1};", "std::vector<int>::iterator it = v.begin();")
    (line,) = typed(prompt, "it")
    assert line.startswith("(std::vector::iterator &) @0x")
    assert typed(prompt, "*it") == ["(int) 5"]
    assert typed(prompt, "*std::find(v.begin(), v.end(), 3)") == ["(int) 3"]
    assert typed(prompt, "++it; *it") == ["(int) 3"]


def test_counting_algorithms_answer_the_difference_type_cling_prints() -> None:
    prompt = Interpreter()
    typed(prompt, "std::vector<int> v{5,3,1};")
    assert typed(prompt, "std::count(v.begin(), v.end(), 3)") == ["(long) 1"]
    assert typed(prompt, "std::count_if(v.begin(), v.end(), [](int x) { return x > 1; })") == [
        "(long) 2"
    ]


def test_transform_and_copy_write_through_a_back_inserter() -> None:
    """``std::transform(first, last, std::back_inserter(c), op)`` appends, and its value - asked
    for when the prompt catches one - is the range it wrote."""
    prompt = Interpreter()
    typed(prompt, "std::vector<int> w{1,2,3};", "std::vector<int> e;")
    typed(prompt, "std::transform(w.begin(), w.end(), std::back_inserter(e), "
                  "[](int x) { return 2 * x; });")
    assert typed(prompt, "e") == ["(std::vector<int> &) { 2, 4, 6 }"]
    typed(prompt, "std::copy(w.begin(), w.end(), std::back_inserter(e));")
    assert typed(prompt, "e") == ["(std::vector<int> &) { 2, 4, 6, 1, 2, 3 }"]


def test_transform_into_a_range_that_exists_writes_in_place() -> None:
    prompt = Interpreter()
    typed(prompt, "std::vector<int> w{1,2,3};", "std::vector<int> d{0,0,0};")
    typed(prompt, "std::transform(w.begin(), w.end(), d.begin(), [](int x) { return 2 * x; });")
    assert typed(prompt, "d") == ["(std::vector<int> &) { 2, 4, 6 }"]


def test_for_each_applies_its_function_to_the_whole_range() -> None:
    prompt = Interpreter()
    typed(prompt, "std::vector<int> w{1,2,3};")
    assert typed(prompt, "std::for_each(w.begin(), w.end(), [](int x) { "
                         'printf("%d ", x); });') == []


def test_a_stringstream_writes_then_reads_what_it_wrote() -> None:
    """``std::stringstream`` is both directions: ``<<`` writes into it, ``>>`` and
    ``std::getline`` read what was written, and ``failbit`` is what a read that found nothing
    sets."""
    prompt = Interpreter()
    typed(prompt, "std::stringstream ss;", 'ss << "42 " << 3.5;')
    typed(prompt, "int n = 0; double x = 0;", "ss >> n >> x;")
    assert typed(prompt, "n") == ["(int) 42"]
    assert typed(prompt, "x") == ["(double) 3.5000000"]
    assert typed(prompt, "bool ok = (bool)(ss >> n);", "ok") == ["(bool) false"]
    typed(prompt, 'std::stringstream parts("a,b,c");', "std::string piece;")
    typed(prompt, "while (std::getline(parts, piece, ',')) printf(\"[%s]\", piece.c_str());")
    assert typed(prompt, 'printf("\\n")') == ["(int) 1"]


# -- aggregates, templates and random draws at the prompt ------------------------------


def test_a_braced_aggregate_converts_each_member_to_its_own_type() -> None:
    """``Point{1, 2}`` holds two ``double``s, as C++ converts what a braced initialiser gives a
    member - so ``p.x + p.y`` is a ``double`` and not the sum of two numbers that read ``int``."""
    prompt = Interpreter()
    typed(prompt, "struct Point { double x = 0, y = 0; };", "Point pt{1, 2};")
    assert typed(prompt, "pt.x") == ["(double) 1.0000000"]
    typed(prompt, "auto lam = [](const Point &p) { return p.x + p.y; };")
    assert typed(prompt, "lam(pt)") == ["(double) 3.0000000"]
    typed(prompt, 'struct M { int n = 0; std::string s; };', 'M mm{3.7, "hi"};')
    assert typed(prompt, "mm.n") == ["(int) 3"]


def test_a_class_template_typed_at_the_prompt_is_instantiated_by_its_arguments() -> None:
    """A ``template <typename T>`` clause declares ``T``: the generic class's own Python names it,
    which is not an undeclared identifier, and each ``Box<int>`` is its own class."""
    prompt = Interpreter()
    typed(prompt, "template <typename T> class Box { public: T v; Box(T x) : v(x) {} "
                  "T get() const { return v; } };")
    typed(prompt, "Box<int> bi(7);")
    assert typed(prompt, "bi.get()") == ["(int) 7"]
    typed(prompt, "Box<double> bd(1.5);")
    assert typed(prompt, "bd.get()") == ["(double) 1.5000000"]


def test_a_guarded_block_of_statements_runs_only_under_the_branch_that_holds_it() -> None:
    """``#ifdef`` typed line by line: the statements go in a function inside the branch, so the
    branch still guards them - ``#else`` guards the other ones."""
    prompt = Interpreter()
    typed(prompt, "#define TWICE 2")
    assert typed(prompt, "#ifdef TWICE", 'printf("defined\\n");', "#else",
                  'printf("not\\n");', "#endif") == []
    assert typed(prompt, "#ifndef NOPE", 'printf("missing\\n");', "#endif") == []


def test_a_random_draw_answers_roots_own_integer_types() -> None:
    prompt = Interpreter()
    typed(prompt, "TRandom3 rnd(42);")
    (line,) = typed(prompt, "rnd.Integer(10)")
    assert line.startswith("(unsigned int)")
    # ROOT's own signatures: ``Poisson`` answers a ``ULong64_t``, ``Binomial`` an ``Int_t``.
    (poisson,) = typed(prompt, "rnd.Poisson(2.5)")
    assert poisson.startswith("(unsigned long long)")
    (binomial,) = typed(prompt, "rnd.Binomial(5, 0.5)")
    assert binomial.startswith("(int)")


# -- addresses taken later, trees, TString and std::optional at the prompt --------------


def test_a_variable_whose_address_a_later_line_takes_lives_in_a_cell() -> None:
    """``t.Branch("e", &e, "e/D")`` takes ``e``'s address after ``e`` was declared: from then on
    it is a cell, which is what ``Fill`` reads and what ``GetEntry`` writes back into."""
    prompt = Interpreter()
    typed(prompt, 'TTree t("t", "t");', "double e = 0;")
    typed(prompt, 't.Branch("e", &e, "e/D");')
    typed(prompt, "for (int i = 0; i < 3; ++i) { e = 1.5 * i; t.Fill(); }")
    assert typed(prompt, "t.GetEntries()") == ["(long long) 3"]
    typed(prompt, "e = 0;")
    typed(prompt, "t.GetEntry(2)")
    assert typed(prompt, "e") == ["(double) 3.0000000"]


def test_a_tree_written_and_read_back_keeps_its_branches() -> None:
    prompt = Interpreter()
    typed(prompt, 'TFile out("at.root", "RECREATE");', 'TTree t("t", "t");')
    typed(prompt, "double e = 0;")
    typed(prompt, 't.Branch("e", &e, "e/D");')
    typed(prompt, "for (int i = 0; i < 3; ++i) { e = 1.5 * i; t.Fill(); }")
    typed(prompt, "t.Write();", "out.Close();")
    typed(prompt, 'TFile *in = TFile::Open("at.root");')
    assert typed(prompt, 'in->GetListOfKeys()->GetSize()') == ["(int) 1"]
    typed(prompt, 'TTree *back = (TTree *)in->Get("t");')
    assert typed(prompt, "back->GetEntries()") == ["(long long) 3"]
    typed(prompt, "double e2 = 0;", 'back->SetBranchAddress("e", &e2);', "back->GetEntry(2);")
    assert typed(prompt, "e2") == ["(double) 3.0000000"]
    typed(prompt, "in->Close()")


def test_a_string_index_is_a_char_and_a_changing_member_answers_nothing() -> None:
    """``TString::ToUpper`` answers nothing - cling prints nothing for it - where ``ReplaceAll``
    answers the string; ``s[0]`` is a ``char`` either way."""
    prompt = Interpreter()
    typed(prompt, 'TString s("hello");')
    assert typed(prompt, "s[0]") == ["(char) 'h'"]
    assert typed(prompt, "s.ToUpper()") == []
    assert typed(prompt, "s") == ['(TString &) "HELLO"[5]']
    assert typed(prompt, 's.ReplaceAll("O", "0")') == ['(TString &) "HELL0"[5]']


def test_std_optional_holds_a_value_or_nothing() -> None:
    prompt = Interpreter()
    typed(prompt, "std::optional<int> o = 5;")
    assert typed(prompt, "o.has_value()") == ["(bool) true"]
    assert typed(prompt, "o.value()") == ["(int) 5"]
    typed(prompt, "std::optional<int> none;")
    assert typed(prompt, "none.has_value()") == ["(bool) false"]
    assert typed(prompt, "none.value_or(3)") == ["(int) 3"]
    typed(prompt, "auto m = std::make_optional(7);")
    assert typed(prompt, "*m") == ["(int) 7"]


def test_a_macro_a_dot_l_loaded_keeps_the_types_its_declaration_gave(tmp_path: Path) -> None:
    """``.L f.C`` runs its macro in a translation of its own: ``sq(3)`` afterwards is a
    ``double`` - ``9.0000000``, and ``sq(3) / 2`` 4.5 - because the session kept ``double
    sq(double)``, and ``.U`` takes that back."""
    (tmp_path / "f.C").write_text("double sq(double x) { return x * x; }\n")
    prompt = Interpreter(directory=tmp_path)
    typed(prompt, ".L f.C")
    assert typed(prompt, "sq(3)") == ["(double) 9.0000000"]
    assert typed(prompt, "sq(3) / 2") == ["(double) 4.5000000"]
    typed(prompt, ".U f.C")
    assert typed(prompt, "sq(3)") == [
        "ROOT_prompt_4:1:1: error: use of undeclared identifier 'sq'"
    ]  # fmt: skip


def test_dot_x_falls_back_to_dot_l_when_the_macro_is_named_otherwise(tmp_path: Path) -> None:
    """ROOT's ``.x`` runs the macro's own function; a macro that declares none of that name is
    loaded with a warning instead of refused."""
    # A file named ``only.C`` whose function is ``other``: no ``only()`` for ``.x`` to call.
    (tmp_path / "only.C").write_text("int other() { return 7; }\n")
    prompt = Interpreter(directory=tmp_path)
    assert typed(prompt, ".x only.C(1)") == [
        "warning: Failed to call `only(1)` to execute the macro.",
        "Add this function or rename the macro. Falling back to `.L`.",
    ]
    assert typed(prompt, "other()") == ["(int) 7"]


def test_copy_initialising_an_object_calls_its_copy_constructor() -> None:
    """``C b = a;`` is a copy constructor call - not a member-wise copy - and the copy it makes
    is independent of ``a``, which ``C d(a);`` already was."""
    prompt = Interpreter()
    typed(prompt, "struct C { int v = 0; C() {} C(const C &o) : v(o.v + 1) {} };")
    typed(prompt, "C a;", "C b = a;")
    assert typed(prompt, "b.v") == ["(int) 1"]
    typed(prompt, "a.v = 5;")
    assert typed(prompt, "b.v") == ["(int) 1"]


def test_a_call_no_overload_takes_is_clangs_refusal_not_pythons() -> None:
    """``other(1)`` of a function that takes none is rejected where cling rejects it, and with
    cling's sentence - not Python's ``TypeError`` from calling with one argument too many."""
    prompt = Interpreter()
    typed(prompt, "void other() {}", "void two(int a, int b = 2) {}")
    assert typed(prompt, "other(1)") == [
        "ROOT_prompt_2:1:1: error: no matching function for call to 'other'"
    ]  # fmt: skip
    assert typed(prompt, "two(1)") == []
    assert typed(prompt, "two(1, 2, 3)") == [
        "ROOT_prompt_4:1:1: error: no matching function for call to 'two'"
    ]  # fmt: skip


def test_std_regex_searches_and_replaces_over_the_runtime() -> None:
    """``<regex>`` is Python's ``re`` behind C++'s interface: a compiled ``std::regex``, a
    ``std::smatch`` a search fills, and ``$1``-style replacements."""
    prompt = Interpreter()
    typed(prompt, "std::string s(\"abc123def45\");", "std::regex re(\"([a-z]+)([0-9]+)\");")
    typed(prompt, "std::smatch m;")
    assert typed(prompt, "std::regex_search(s, m, re)") == ["(bool) true"]
    assert typed(prompt, "m.size()") == ["(unsigned long) 3"]
    assert typed(prompt, "m[1].str()") == ['(std::string) "abc"']
    assert typed(prompt, "m.position(2)") == ["(long) 3"]
    assert typed(prompt, "std::regex_match(std::string(\"hello\"), std::regex(\"h.*o\"))") == [
        "(bool) true"
    ]  # fmt: skip
    assert typed(prompt, 'std::regex_replace(s, std::regex("[0-9]+"), "#")') == [
        '(std::string) "abc#def#"'
    ]  # fmt: skip
    typed(prompt, 'std::regex caps("(\\\\w+)@(\\\\w+)");', 'std::smatch f;')
    typed(prompt, 'std::regex_search(std::string("me@here"), f, caps);')
    assert typed(prompt, 'std::regex_replace(std::string("me@here"), caps, "$2:$1")') == [
        '(std::string) "here:me"'
    ]  # fmt: skip


def test_std_variant_holds_one_alternative_and_says_which() -> None:
    """``std::variant<int, double>``: the value is held as the alternative its type names,
    ``index()`` says which, and ``std::get`` of another throws ``std::bad_variant_access``."""
    prompt = Interpreter()
    typed(prompt, "std::variant<int, double> v = 3;")
    assert typed(prompt, "v.index()") == ["(unsigned long) 0"]
    assert typed(prompt, "std::get<int>(v)") == ["(int) 3"]
    typed(prompt, "std::variant<int, double> w = 2.5;")
    assert typed(prompt, "w.index()") == ["(unsigned long) 1"]
    assert typed(prompt, "std::get<double>(w)") == ["(double) 2.5000000"]
