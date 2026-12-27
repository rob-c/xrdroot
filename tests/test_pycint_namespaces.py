"""Namespaces a ``Declare`` or a ``ProcessLine`` declares are objects, as a library's are."""

from __future__ import annotations

import pytest

import xrdroot.pycint as pycint
import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.library import loading, translate
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.core import troot


@pytest.fixture(autouse=True)
def _fresh_line_processor():
    """``ProcessLine`` finds the translator afresh after each test, as it would in a new run."""
    yield
    troot.set_line_processor(None)


def test_a_declared_namespace_holds_its_classes_functions_and_inner_namespaces():
    ROOT.gInterpreter.Declare(
        "namespace DeclNS { struct A { int get() { return 3; } };"
        " namespace In { int g() { return 2; } } }"
    )
    assert ROOT.DeclNS.A().get() == 3 and ROOT.DeclNS.In.g() == 2
    assert repr(ROOT.DeclNS) == "<namespace DeclNS>"


def test_a_line_declaring_a_namespace_adds_to_it_and_later_cpp_finds_it(capsys):
    ROOT.gInterpreter.Declare("namespace LineNS { int one() { return 1; } }")
    ROOT.gInterpreter.ProcessLine("namespace LineNS { class Q {}; }")
    assert ROOT.LineNS.one() == 1 and isinstance(ROOT.LineNS.Q(), ROOT.LineNS.Q)
    ROOT.gInterpreter.ProcessLine('printf("%d\\n", LineNS::one());')
    assert capsys.readouterr().out == "1\n"


def test_a_line_declaring_a_class_declares_it_at_the_top_as_cling_does():
    ROOT.gInterpreter.ProcessLine("class TopLineClass { };")
    assert DECLARED["TopLineClass"].__name__ == "TopLineClass"


def test_a_line_declaring_a_class_then_using_it_runs_as_a_block(capsys):
    ROOT.gInterpreter.ProcessLine(
        'struct BlockLine { int x = 4; }; BlockLine b; b.x = 5; printf("%d\\n", b.x);'
    )
    assert capsys.readouterr().out == "5\n"


def test_std_and_names_already_meaning_something_else_are_not_made_namespaces():
    DECLARED["NotASpace"] = 5
    try:
        assert loading.declare_namespaces("namespace NotASpace { int z; }", {})[0] == {}
        assert loading.declare_namespaces("namespace std { int z; }", {})[0] == {}
        assert loading.declare_namespaces("int nothing;", {}) == ({}, set())
    finally:
        del DECLARED["NotASpace"]


@pytest.mark.parametrize("source", ["namespace Empty {}"])
def test_an_empty_namespace_is_an_empty_object(source):
    made, hidden = loading.declare_namespaces(source, {})
    assert list(made) == ["Empty"] and isinstance(made["Empty"], loading.CxxNamespace)
    assert hidden == set()


def test_a_namespaces_class_named_as_one_at_the_top_leaves_the_top_ones_name_be():
    ROOT.gInterpreter.ProcessLine("class Collides { public: int top() { return 1; } };")
    ROOT.gInterpreter.ProcessLine(
        "namespace Outer { class Collides { public: int in() { return 2; } }; }"
    )
    ROOT.gInterpreter.Declare("namespace Outer { namespace Deep { class Collides {}; } }")
    assert ROOT.Collides().top() == 1 and ROOT.Outer.Collides().in_() == 2
    assert ROOT.Outer.Collides.__cpp_name__ == "Outer::Collides"
    assert ROOT.Outer.Deep.Collides.__cpp_name__ == "Outer::Deep::Collides"


def test_a_macro_run_declares_its_namespaces_too(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "spaced.C").write_text(
        "namespace MacroNS { int seven() { return 7; } }\n"
        'void spaced() { printf("%d\\n", MacroNS::seven()); }\n'
    )
    ROOT.gROOT.ProcessLine(".x spaced.C")
    assert capsys.readouterr().out == "7\n" and ROOT.MacroNS.seven() == 7


def test_a_line_declaring_one_variable_makes_it_a_global_of_the_session(capsys):
    ROOT.gInterpreter.ProcessLine("int session_count = 3;")
    assert ROOT.session_count == 3
    ROOT.gInterpreter.ProcessLine('printf("%d\\n", session_count + 1);')
    assert capsys.readouterr().out == "4\n"


def test_a_variable_declared_into_a_namespace_given_is_set_there():
    from types import SimpleNamespace

    from xrdroot.pycint.execute import process_line

    space = SimpleNamespace()
    process_line("double given_here = 2.5;", root=ROOT)
    process_line("int other_here = 1;", root=space)
    assert ROOT.given_here == 2.5 and space.other_here == 1


def test_a_line_shaped_like_a_declaration_that_is_none_runs_as_a_statement(capsys):
    ROOT.gInterpreter.ProcessLine("int shown_here = 5;")
    ROOT.gInterpreter.ProcessLine("std::cout << shown_here;")
    assert capsys.readouterr().out == "5"


def test_an_included_header_s_namespace_is_an_object_too(tmp_path, monkeypatch):
    """A header is where most namespaces come from: ROOT's own pythonization test puts
    ``namespace Foo { class MyTree : public TTree {...} }`` in ``TreeHelper.h`` and asks for
    ``ROOT.Foo.MyTree`` afterwards, and the *translation of the include* declares it - so the
    word is looked for through ``#include`` as well as in the text itself."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "namespace99.h").write_text(
        "namespace Included99 { struct Inner { int v() { return 4; } }; }\n"
    )
    ROOT.gInterpreter.Declare('#include "namespace99.h"')
    assert ROOT.Included99.Inner().v() == 4
    assert repr(ROOT.Included99) == "<namespace Included99>"


def test_a_global_in_the_hosts_own_namespace_is_that_namespaces_attribute():
    ROOT.gInterpreter.Declare("namespace ROOT::Internal::RDF::Testing { int myInt{42}; }")
    assert ROOT.Internal.RDF.Testing.myInt.value == 42


def test_the_globals_of_a_host_namespace_are_cells_two_defines_can_share():
    """A ``Define`` captures the global by reference, so a write through one is read by the next."""
    ROOT.gInterpreter.Declare("namespace ROOT::Internal::RDF::Testing { int shared{1}; }")
    python = pycint.translate(
        "void f() { auto a = [&i = ROOT::Internal::RDF::Testing::shared]() { i = 2; }; a(); }"
    )
    assert "i=ROOT.Internal.RDF.Testing.shared" in python
    assert "i.value = 2" in python


def test_a_qualified_name_the_namespace_does_not_hold_is_a_missing_name():
    with pytest.raises(AttributeError, match=r"ROOT has Internal\.RDF\.Testing\.absent"):
        ROOT.Internal.RDF.Testing.absent  # noqa: B018 - reading it is the assertion
    with pytest.raises(AttributeError, match=r"ROOT has Internal\.RDF\.Other"):
        ROOT.Internal.RDF.Other  # noqa: B018 - reading it is the assertion


def test_a_namespace_the_host_does_not_own_keeps_its_globals_flat_name():
    """Only the host's own namespaces are objects one reads a name back from by path."""
    python = pycint.translate(
        "namespace mine { int other{7}; }\n"
        "namespace ROOT::Internal::RDF::Testing { int myInt{42}; }\n"
        "int plain = 3;\n"
    )
    assert "other = 7\n" in python
    assert "ROOT.Internal.RDF.Testing.myInt = 42\n" in python
    assert "plain = 3\n" in python


def test_a_macros_own_namespace_inside_root_keeps_its_variables_there(capsys):
    """As ``gl/parallelcoordtrans.C`` opens ``ROOT::GLTutorials`` for its numbers."""
    run_source(
        "namespace ROOT { namespace Opened99 { double a, b; int n; TRandom r;\n"
        "void thrown() { r.Rannor(a, b); n = 3; n++; } } }\n"
        "void opened() { using namespace ROOT::Opened99; thrown();"
        ' printf("%d %g %g\\n", n++, a, b); }',
        "opened.C",
    )
    assert capsys.readouterr().out == "4 0.896647 -1.71282\n"
    assert ROOT.Opened99.n == 5
def test_a_block_that_opens_a_namespace_of_roots_again_adds_to_it() -> None:
    """StandardHypoTestInvDemo.py declares its tool inside ``RooStats`` and goes on to use
    ROOT's own classes of it."""
    inner = "namespace Mine { int f() { return 2; } }"
    tool = "struct MyTool { int n = 4; };"
    assert ROOT.gInterpreter.Declare(f"namespace RooStats {{ {tool} {inner} }}")
    try:
        assert ROOT.RooStats.MyTool().n == 4
        assert ROOT.RooStats.Mine.f() == 2
        assert ROOT.RooStats.HypoTestResult("r").GetName() == "r"
        assert "MyTool" not in vars(ROOT)
    finally:
        del ROOT.RooStats.MyTool, ROOT.RooStats.Mine


TWICE = """
namespace TwiceA { struct S { int get() { return 1; } }; enum E { kOne = 3, kTwo = kOne + 1 };
  int f() { return S().get(); } namespace In { struct S { int get() { return 9; } }; } }
namespace TwiceB { struct S { int x; int get() { return 2; } }; enum E { kOne = 5 };
  int f() { return S().get(); } typedef S T; }
"""


def test_names_two_namespaces_both_declare_are_each_namespaces_own():
    ROOT.gInterpreter.Declare(TWICE)
    assert [space.S().get() for space in (ROOT.TwiceA, ROOT.TwiceB, ROOT.TwiceA.In)] == [1, 2, 9]
    assert (ROOT.TwiceA.f(), ROOT.TwiceB.f()) == (1, 2)


def test_a_library_knows_names_kept_apart_by_the_names_the_program_gave_them():
    found = translate.declared_in(TWICE)
    assert {"TwiceA::S", "TwiceB::S", "TwiceA::In::S"} <= set(found.classes)
    assert found.members["TwiceB::S"] == ["x"]
    notes = {note.qualified: list(note.items) for note in found.enums}
    assert notes["TwiceA::E"] == [("kOne", 3), ("kTwo", 4)]
    assert notes["TwiceB::E"] == [("kOne", 5)]


def test_a_namespaces_members_carry_type_const_flags_references_and_dimensions():
    found = translate.declared_in(
        "namespace MetaN { int x; constexpr double k = 2.5; int *const cp = nullptr;"
        " int arr[2]; int &ref = x; }"
        "int topIgnored; using MetaN::x;"
    )
    assert "" not in found.namespace_members
    assert found.namespace_members["MetaN"] == (
        ("x", "int", "", (), "static", "public", ()),
        ("k", "const double", "", (), "static", "public", ("const", "constexpr")),
        ("cp", "int*const", "", (), "static", "public", ()),
        ("arr", "int", "", (2,), "static", "public", ()),
        ("ref", "int&", "", (), "static", "public", ()),
    )


def test_a_using_declaration_in_a_namespace_is_reflected_as_a_using_member():
    found = translate.declared_in(
        "namespace MetaA { int one; }"
        "namespace MetaB { using MetaA::one; using one; using MetaA::absent; }"
        "namespace MetaC { using MetaB::one; }"
    )
    assert found.namespace_members["MetaB"] == (
        ("one", "int", "", (), "using", "public", ("static",)),
    )
    assert found.namespace_members["MetaC"] == (
        ("one", "int", "", (), "using", "public", ("static",)),
    )


def test_inline_and_unnamed_namespaces_hoist_members_into_their_parent():
    found = translate.declared_in(
        "namespace WithInline {"
        " inline namespace I { float inside; inline namespace J { double deep; } }"
        " namespace { int anon; } namespace Named { short ignored; }"
        "}"
    )
    assert [m[0] for m in found.namespace_members["WithInline"]] == ["anon", "inside", "deep"]
    assert found.namespace_members["WithInline::Named"] == (
        ("ignored", "short", "", (), "static", "public", ()),
    )


def test_a_namespace_member_of_a_template_type_spells_its_arguments():
    found = translate.declared_in(
        "namespace MetaArg {"
        " template<class T> struct Box {};"
        " Box<int> box; Box<3> num; enum { K = 3 }; int sized[K];"
        "}"
    )
    assert found.namespace_members["MetaArg"] == (
        ("box", "Box<int>", "", (), "static", "public", ()),
        ("num", "Box<3>", "", (), "static", "public", ()),
        ("sized", "int", "", (None,), "static", "public", ()),
    )
