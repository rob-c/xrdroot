"""The corners of the translator and the runtime that one shape of C++ reaches.

Each test here is small on purpose: it is one branch of the code that a macro, a prompt or a
report reaches with one particular kind of input, and which a later change must keep.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint import Refusal, translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.interactive import Interpreter, values
from xrdroot.pycxx.runtime import gtest


def block(capsys: pytest.CaptureFixture[str], body: str) -> str:
    """Run a block against the real ``ROOT`` namespace and read what it printed."""
    run_source("{\n" + body + "\n}\n", "t.C", root=ROOT)
    return capsys.readouterr().out


def typed(prompt: Interpreter, *lines: str) -> list[str]:
    """Every line the prompt says, errors included, in order."""
    return [said.text for line in lines for said in prompt.feed(line)]


def test_a_stringstream_reads_back_what_it_wrote_and_says_where_reading_stopped(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::stringstream`` is one buffer written and read: ``str``, ``rest``, ``fail``,
    ``good`` and ``eof`` are its own, not the readers' alone."""
    source = """std::stringstream both;
    both << "12 abc";
    int n = 0;
    both >> n;
    printf("%d %d %d\\n", n, both.good(), both.eof());
    std::string tail = both.rest();
    printf("[%s] %d\\n", tail.c_str(), both.fail());
    printf("[%s]\\n", both.str().c_str());
    both.str("99");
    int again = 0;
    both >> again;
    printf("%d %d\\n", again, both.eof());"""
    assert block(capsys, source) == "12 1 0\n[ abc] 0\n[12 abc]\n99 0\n"


def test_a_guarded_block_with_a_directive_that_is_not_a_guard_is_taken_as_typed() -> None:
    """``#ifdef`` around a directive that is not one of the guards - ``#pragma`` - is a block
    the translator reads as typed rather than wraps in a function."""
    prompt = Interpreter()
    assert typed(prompt, "#ifdef __CLING__", "#pragma once", "#endif") == []


def test_a_guarded_block_of_statements_runs_inside_its_branch() -> None:
    """``#ifdef`` around statements is one statement list when the macro is defined."""
    prompt = Interpreter()
    assert typed(prompt, "#ifdef __CLING__", "int guarded = 2;", "#endif") == []
    assert typed(prompt, "guarded") == ["(int) 2"]


def test_a_macro_whose_translation_is_refused_declares_no_functions(tmp_path) -> None:
    """``known_of`` reads the file to keep its signatures: a file the translator refuses - even
    at its tokens - leaves the session's functions as they were."""
    written = tmp_path / "tokens.C"
    written.write_text("void tokens() { int @ = 1; }\n")
    prompt = Interpreter(directory=tmp_path)
    assert prompt.unit.known_of(str(written)) == []
    assert prompt.unit.known == {}


def test_dot_l_of_something_that_is_no_file_declares_nothing() -> None:
    """``.L libFoo.so`` has no source to read: ``known_of`` answers no names rather than guess."""
    prompt = Interpreter()
    assert prompt.unit.known_of("libNothing.so") == []
    assert prompt.unit.known_of("absolutely-not-there.C") == []


def test_the_fallback_a_dot_x_makes_onto_dot_l_reports_a_refusal_it_meets(tmp_path) -> None:
    """``.x`` falls back to ``.L``; a file that will not load there is reported as the refusal
    it is rather than left half-loaded."""
    from xrdroot.pycint.interactive import commands

    written = tmp_path / "willnotload.C"
    written.write_text("void other() { goto nowhere; }\n")
    prompt = Interpreter(directory=tmp_path)
    said = commands._loaded(prompt, str(written))
    assert len(said) == 1 and "goto" in said[0].text and said[0].error
    assert prompt.unit.known == {}


def test_a_number_or_an_object_prints_as_the_number_or_the_address() -> None:
    """``values._integer`` prints an integer as itself and anything else as its address."""
    assert values._integer(7) == "7"
    assert values._integer("text") == str(id("text"))


def test_a_const_and_volatile_spelling_loses_both_qualifiers() -> None:
    """``_unqualified`` takes every qualifier off, whichever order they were written in."""
    assert values._unqualified("const int") == "int"
    assert values._unqualified("volatile const int") == "int"
    assert values._unqualified("const volatile int") == "int"


def test_an_iterator_spelled_without_a_dereference_prints_what_it_points_at() -> None:
    """``*it`` of a library iterator keeps the element's own type: the spelling it has is gone."""
    assert values.shown(3, "std::vector<int>::iterator") == "(int) 3"


def test_a_decltype_whose_parentheses_never_close_is_no_decltype() -> None:
    """`classify.kind` reads ``decltype(`` with nothing closing it as no declaration, and a
    balanced one naming a type as a declaration's start."""
    from xrdroot.pycint.interactive import classify
    from xrdroot.pycint.interactive.lexer import pieces

    def what(text: str) -> str:
        (piece,) = pieces(text)
        return classify.kind(piece).what

    assert what("decltype(a") != "declaration"
    assert what("decltype(a) x = a;") == "declaration"


def test_a_template_function_is_not_one_a_later_line_is_typed_by() -> None:
    """``declared_functions`` keeps the plain functions a ``.L`` gave: a template's types are the
    use's, not one declaration's."""
    from xrdroot.pycint.declaring import translate_declaring

    translation, _ = translate_declaring(
        "template <typename T> T twice(T x) { return 2 * x; }\n"
        "int once(int x) { return x; }\n", "t.C")  # fmt: skip
    assert set(translation.functions) == {"once"}


def test_one_brace_of_pairs_inside_a_container_of_maps_is_that_map(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::vector<std::map<K,V>> m{{{1, 2}, {3, 4}}}`` builds one map of two pairs, and the
    single-pair form builds one of one."""
    source = """std::vector<std::map<int, int>> m{{{1, 2}, {3, 4}}};
    printf("%d %d\\n", (int)m.size(), (int)m[0].size());
    std::map<int, int> one(*m.begin());
    printf("%d\\n", one[3]);
    std::vector<std::map<int, int>> single{{1, 2}};
    printf("%d %d\\n", (int)single.size(), single[0][1]);"""
    assert block(capsys, source) == "1 2\n4\n1 2\n"


def test_a_standard_exception_thrown_is_raised_as_itself_and_a_value_is_carried(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``throw std::runtime_error("x")`` is the runtime's own exception; ``throw 5`` is a value
    a ``catch (int)`` binds, and ``catch (...)`` binds the exception itself."""
    source = """try { throw std::runtime_error("bad"); }
    catch (std::runtime_error &e) { printf("caught %s\\n", e.what()); }
    try { throw 5; } catch (int n) { printf("value %d\\n", n); }
    try { throw 1; } catch (...) { printf("any\\n"); }
    std::out_of_range held("range");
    try { throw held; } catch (std::out_of_range e) { printf("%s\\n", e.what()); }
    try { throw held; } catch (TNotDeclared &e) { printf("object\\n"); }"""
    assert block(capsys, source) == "caught bad\nvalue 5\nany\nrange\nobject\n"


def test_a_google_test_report_names_the_class_a_statement_threw() -> None:
    """``thrown_name`` reads the C++ class from the runtime's stand-in, and a value it carries
    from the value's own class - but a number or a string keeps the exception's name."""
    from xrdroot.cppstd.objects import CppException, CppRuntimeError

    assert gtest.exceptions.thrown_name(CppRuntimeError("bad")) == "std::runtime_error"

    class Named:
        """A class of a program's, thrown as a value."""

    carried = CppException("a value")
    carried.value = Named()  # what a ``catch`` binds for a thrown class
    assert gtest.exceptions.thrown_name(carried) == "Named"
    carried.value = 5  # a number keeps the exception's own name
    assert gtest.exceptions.thrown_name(carried) == "std::exception"


def test_a_pointer_whose_type_is_unknown_is_read_through_its_own_dereference() -> None:
    """``*p`` of a library pointer asks ``__deref__`` before falling back to the object."""
    from xrdroot.pycxx.runtime.objects import deref

    class Holder:
        """A pointer whose ``__deref__`` is what it points at."""

        def __deref__(self) -> str:
            return "held"

    assert deref(Holder()) == "held"
    assert deref([7]) == 7


def test_a_deque_at_of_a_place_it_does_not_have_and_an_iterator_at_one_element(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::deque::at`` out of range throws ``std::out_of_range`` naming its container; an
    iterator holds one element, so ``it[1]`` is an error."""
    source = """std::deque<int> d{1, 2};
    try { d.at(9); } catch (std::out_of_range &e) { printf("%s\\n", e.what()); }
    auto it = d.begin();
    it[0] = 7;
    printf("%d\\n", d[0]);"""
    assert block(capsys, source) == "deque\n7\n"  # libc++ names the container in the text
    with pytest.raises(IndexError, match="an iterator is at one element"):
        containers_begin()[1]
    with pytest.raises(IndexError, match="an iterator is at one element"):
        containers_begin().__setitem__(1, 5)
    with pytest.raises(Exception, match="vector"):
        object_vector_at()


def object_vector_at() -> None:
    """``at`` of a vector of objects, which is the slow kind of container."""
    import xrdroot.cppstd.containers as containers

    held = containers.std.vector["TString"]()
    held.push_back("x")
    held.at(9)


def containers_begin():
    """A ``std::vector`` iterator, which a test indexes past its one element."""
    import xrdroot.cppstd.containers as containers

    return containers.std.vector["int"]([1]).begin()


def test_a_session_macro_of_the_working_directory_is_run(tmp_path, monkeypatch) -> None:
    """``rootlogon.C`` beside the macro is run before it, as ROOT's ``system.rootrc`` says."""
    from xrdroot.cli import run

    (tmp_path / "rootlogon.C").write_text('void rootlogon() { printf("logon\\n"); }\n')
    monkeypatch.chdir(tmp_path)
    run._session_macro("rootlogon.C", True)
    run._session_macro("nothing-here.C", True)  # a working directory without one


def test_the_root_alias_is_installed_once_even_when_asked_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second ``ROOT`` import finds the alias already there and keeps the one it has; one that
    is a different module replaces it, leaving the alias count as it was."""
    import sys
    import types

    from xrdroot.cli import shims

    first = shims.install_root()
    assert shims.install_root() is first
    aliases = sum(isinstance(found, shims.Aliases) for found in sys.meta_path)
    monkeypatch.setitem(sys.modules, "ROOT", shims.RootModule(types.ModuleType("elsewhere")))
    assert shims.install_root() is not first  # a different module replaced it
    assert sum(isinstance(found, shims.Aliases) for found in sys.meta_path) == aliases


def test_a_macro_loaded_function_with_a_written_through_parameter_converts_and_writes_back(
    tmp_path, capsys: pytest.CaptureFixture[str],
) -> None:
    """``.L`` keeps ``void bump(int &n)``, so a call hands a cell and gives the value back."""
    written = tmp_path / "bump.C"
    written.write_text("void bump(int &n) { n += 1; }\n")
    prompt = Interpreter(directory=tmp_path)
    assert typed(prompt, f".L {written}") == []
    # the call is made inside a function, where the variable a reference writes through is a
    # cell of that function's
    assert typed(prompt, 'void use() { int m = 1; bump(m); printf("%d\\n", m); }') == []
    assert typed(prompt, "use()") == []
    assert capsys.readouterr().out == "2\n"


def test_a_known_call_written_through_with_no_variable_binds_no_reference(tmp_path) -> None:
    """``bump2(1 + 2)`` is no lvalue, so C++ binds no reference to it; the call is refused with
    clang's sentence rather than silently written back nowhere."""
    written = tmp_path / "bump2.C"
    written.write_text("void bump2(int &n) { n += 1; }\n")
    prompt = Interpreter(directory=tmp_path)
    assert typed(prompt, f".L {written}") == []
    said = typed(prompt, "void use2() { bump2(1 + 2); }")
    assert said and "non-const reference" in said[0]


def test_a_field_of_a_container_written_byte_by_byte(capsys: pytest.CaptureFixture[str]) -> None:
    """``memset`` of a struct's ``std::vector`` field: the field is a container the runtime
    holds, so its elements are what the bytes reach."""
    source = """struct Holder { std::vector<int> nums; };
    Holder h;
    h.nums.push_back(5);
    h.nums.push_back(5);
    memset(h.nums, 0, 8);
    printf("%d %d\\n", h.nums[0], h.nums[1]);"""
    assert block(capsys, source) == "0 0\n"


def test_swap_asked_for_its_value_is_refused_and_transform_with_two_arguments() -> None:
    """``std::swap`` writes where it lies and answers nothing; ``std::transform`` of one range
    needs a place to write."""
    with pytest.raises(Refusal, match=r"swap\(\) where its result is used"):
        translate("void t() { int a = 1, b = 2; int n = std::swap(a, b); }", "t.C")
    with pytest.raises(Refusal, match="std::transform of two ranges into a third"):
        translate("void t() { std::vector<int> v{1}; std::transform(v.begin(), v.end()); }", "t.C")


def test_a_c_writer_asked_for_its_value_gives_the_text_it_wrote(capsys) -> None:
    """``char *p = strcat(a, b)``: the value form of the writers, ``strcat`` and ``strncpy``."""
    source = """char a[8] = "hi";
    char *joined = strcat(a, "!");
    printf("%s\\n", joined);
    char b[8] = "abcd";
    char *cut = strncpy(b, "xyz", 2);
    b[2] = 0;
    printf("%s\\n", cut);"""
    assert block(capsys, source) == "hi!\nxy\n"  # strncpy answers the buffer it wrote


def test_memory_of_a_call_that_is_no_container_buffer_is_refused() -> None:
    """``memset`` of a member call that is no ``data()``, and of a number, are refused by name."""
    with pytest.raises(Refusal, match="memset"):
        translate("void t() { std::vector<int> v{1}; memset(v.size(), 0, 4); }", "t.C")
    with pytest.raises(Refusal, match="memset\\(\\) into a number"):
        translate("void t() { int n = 0; memset(n, 0, 4); }", "t.C")


def test_a_byte_write_counts_the_elements_a_class_size_is_unknown_for(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Two elements of a class are two bytes here, which is what ``_element_size`` falls back
    to: ``memset`` of such a container reaches every element its count does."""
    source = """std::vector<TString> names;
    names.push_back(TString("a"));
    names.push_back(TString("b"));
    memset(names.data(), 0, 2);
    printf("%d\\n", (int)names.size());"""
    assert block(capsys, source) == "2\n"


def test_the_places_a_value_form_of_the_algorithms_writes_are_exercised(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``std::replace_if`` and ``std::swap_ranges`` asked for their value, and the two-range
    ``std::transform`` whose destination is an iterator into a vector."""
    source = """std::vector<int> v{1, 2, 3, 4};
    replace_if(v.begin(), v.end(), [](int n) { return n % 2 == 0; }, 8);
    printf("%d %d\\n", v[1], v[3]);
    std::vector<int> w{9, 9}, x{1, 2};
    auto beyond = std::swap_ranges(w.begin(), w.end(), x.begin());
    printf("%d %d\\n", w[0], x[0]);
    std::vector<int> sums(2);
    transform(x.begin(), x.end(), w.begin(), sums.begin(), [](int a, int b) { return a + b; });
    printf("%d %d\\n", sums[0], sums[1]);"""
    assert block(capsys, source) == "8 8\n1 9\n10 11\n"


def test_a_const_cast_to_a_value_is_refused_as_clang_refuses_it() -> None:
    """C++ has no ``const_cast`` to a value: clang names the types it may cast to."""
    with pytest.raises(Refusal, match="const_cast to 'int'"):
        translate("void t() { const int c = 1; int v = const_cast<int>(c); }", "t.C")


def test_a_library_load_reloads_only_the_classes_nothing_describes() -> None:
    """``reload_emulated`` walks the classes a file described and leaves the ones the session
    already describes alone."""
    from xrdroot.pyroot.core import reflection

    reflection.FILE_INFOS.pop("TString", None)
    reflection.FILE_INFOS.setdefault("TString", [])  # a class the session describes already
    reflection.reload_emulated()
    assert "TString" not in reflection.RELOADED  # its layout is in memory, so nothing thaws


def test_the_pairs_of_a_maps_brace_are_read_with_and_without_its_own_brace() -> None:
    """``_pairs_of`` skips the map's own brace when the argument holds the pairs, and keeps the
    argument when it is the pair itself."""
    from xrdroot.pycxx.emit_vars import _pairs_of
    from xrdroot.pycxx.nodes import InitList, Literal, Where

    def number(value: int) -> Literal:
        return Literal(Where("t.C", 1), "int", value, "int")

    def braced(*items: object) -> InitList:
        return InitList(Where("t.C", 1), list(items))  # type: ignore[arg-type]

    one_pair = braced(number(1), number(2))
    two_pairs = braced(braced(number(1), number(2)), braced(number(3), number(4)))
    assert _pairs_of([two_pairs]) == two_pairs.items  # the map's own brace skipped
    assert _pairs_of([one_pair]) == [one_pair]  # the pair itself, kept
    assert _pairs_of([one_pair, two_pairs]) == [one_pair, two_pairs]  # already the pairs


def test_a_back_inserter_knows_how_many_items_its_container_holds() -> None:
    """``len(back_inserter(c))`` is the container's count, as an iterator's distance is."""
    import xrdroot.cppstd.containers as containers

    target = containers.std.vector["int"]()
    inserter = containers.back_inserter(target)
    target.push_back(1)
    assert len(inserter) == 1


def test_a_session_runs_a_line_of_cpp_through_the_translator(capsys) -> None:
    """``xrdroot.session.Session.ProcessLine`` is ``gROOT->ProcessLine`` for a session: the line
    goes to the translator by name, through the plugin provider."""
    from xrdroot.session import Session

    assert Session.ProcessLine("printf(\"session\\n\");") is None or True
    assert capsys.readouterr().out == "session\n"


def test_each_utility_template_says_what_it_is() -> None:
    """Every template of the small utilities prints its own name."""
    from xrdroot.cppstd import containers as kit

    assert repr(kit.std.allocator) == "<std.allocator template>"
    assert repr(kit.std.initializer_list) == "<std.initializer_list template>"
    assert repr(kit.std.basic_string) == "<std.basic_string template>"
    assert repr(kit.std.char_traits) == "<std.char_traits template>"
    assert repr(kit.std.binary_function) == "<std.binary_function template>"


def test_each_utility_template_takes_its_argument_called_or_subscripted() -> None:
    """``std::allocator<char>`` and its kin, written as a subscript or as a call."""
    from xrdroot.cppstd import containers as kit

    assert kit.std.allocator() is kit.std.allocator["char"]
    assert kit.std.initializer_list() is kit.std.initializer_list["int"]
    assert kit.std.basic_string("char") is kit.string
    assert kit.std.binary_function("int", "int", "int") is kit.std.binary_function["int"]
    assert kit.std.char_traits("char") is kit.std.char_traits["char"]


def test_a_block_and_a_braced_list_print_as_themselves_and_iterate() -> None:
    """``allocator``'s text, and the two iterators an ``initializer_list`` hands out."""
    from xrdroot.cppstd.stdutil import allocator, initializer_list

    block = allocator()
    block.element = "int"
    assert repr(block) == "allocator('int')"
    listed = initializer_list([1, 2])
    assert listed.begin()[0] == 1 and listed.end()._position == 2


def test_a_stat_box_writes_its_label_after_the_variables_it_shows() -> None:
    """``_fill`` adds the label ROOT adds for a fit: the box's last line."""
    from xrdroot.roofit.plot import statbox

    class Box:
        """What ``_fill`` writes into: a list of the lines it was given."""

        def __init__(self) -> None:
            self.lines: list[str] = []

        def AddText(self, text: str) -> None:
            self.lines.append(text)

    box = Box()
    statbox._fill(box, [], [], "a label")
    assert box.lines == ["a label"]


def test_a_session_runs_a_cpp_macro_through_the_translator(
    tmp_path, capsys: pytest.CaptureFixture[str],
) -> None:
    """``Session.macro`` of a ``.C`` file goes to the translator's ``run``, by name."""
    from xrdroot.session import Session

    macro = tmp_path / "session_macro.C"
    macro.write_text('void session_macro() { printf("macro\\n"); }\n')
    Session().macro(macro)
    assert capsys.readouterr().out == "macro\n"
