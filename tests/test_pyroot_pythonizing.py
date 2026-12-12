"""``@ROOT.pythonization``: Python run on a C++ class the first time a script looks it up."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot import pythonizing
from xrdroot.pyroot.core import troot


@pytest.fixture(autouse=True)
def _fresh():
    """Each test's pythonizors and lookups are its own; ``ProcessLine`` is found afresh."""
    pythonizors, seen = list(pythonizing.PYTHONIZORS), dict(pythonizing.SEEN)
    yield
    pythonizing.PYTHONIZORS[:] = pythonizors
    pythonizing.SEEN.clear()
    pythonizing.SEEN.update(seen)
    troot.set_line_processor(None)


def test_a_class_looked_up_after_its_pythonizor_is_registered_is_pythonized_once():
    ROOT.gInterpreter.ProcessLine("class PyzLater { };")
    seen = []
    ROOT.pythonization("PyzLater", ns="Elsewhere")(lambda klass: seen.append("elsewhere"))

    @ROOT.pythonization("PyzLater")
    def pythonize(klass, name):
        seen.append((klass.__cpp_name__, name))

    assert ROOT.PyzLater is ROOT.PyzLater
    assert seen == [("PyzLater", "PyzLater")]


def test_a_class_looked_up_before_is_pythonized_as_its_pythonizor_is_registered():
    ROOT.gInterpreter.ProcessLine("namespace PyzNS { class PyzEarly { }; class Other { }; }")
    early = ROOT.PyzNS.PyzEarly
    ROOT.gInterpreter.ProcessLine("class PyzEarly { };")
    ROOT.PyzEarly  # noqa: B018 - the same name at the top, which is another class
    ROOT.PyzNS.Other  # noqa: B018
    seen = []

    @ROOT.pythonization(["PyzEarly", "PyzEarly"], ns="PyzNS::")
    def pythonize(klass):
        seen.append(klass)

    assert seen == [early] and early.__cpp_name__ == "PyzNS::PyzEarly"


def test_a_prefix_matches_every_class_starting_with_it():
    ROOT.gInterpreter.ProcessLine("class PyzPrefixA { }; ")
    ROOT.gInterpreter.ProcessLine("class PyzPrefixB { }; ")
    seen = []
    ROOT.pythonization(("PyzPrefix",), is_prefix=True)(lambda klass, name: seen.append(name))
    ROOT.PyzPrefixA, ROOT.PyzPrefixB  # noqa: B018
    assert seen == ["PyzPrefixA", "PyzPrefixB"]


def test_a_template_is_pythonized_as_its_instances_not_itself():
    ROOT.gInterpreter.ProcessLine("template <class T> class PyzTemplate { };")
    ROOT.gInterpreter.ProcessLine("struct PyzArg { };")
    template = ROOT.PyzTemplate
    instance = template["int"]
    assert instance is template["int"] and issubclass(instance, template)
    assert template[ROOT.PyzArg, float].__cpp_name__ == "PyzTemplate<PyzArg,double>"
    assert template[ROOT.TH1F].__cpp_name__ == "PyzTemplate<TH1F>"
    seen = []
    ROOT.pythonization("PyzTemplate", is_prefix=True)(lambda klass, name: seen.append(name))
    assert seen == ["PyzTemplate<int>", "PyzTemplate<PyzArg,double>", "PyzTemplate<TH1F>"]


def test_a_template_in_a_namespace_keeps_its_namespace():
    ROOT.gInterpreter.ProcessLine("namespace PyzTNS { template <class T> class Box { }; }")
    assert ROOT.PyzTNS.Box[3].__cpp_name__ == "PyzTNS::Box<3>"


def test_names_are_refused_with_a_namespace_or_of_the_wrong_type():
    with pytest.raises(ValueError, match="namespace definition found"):
        ROOT.pythonization("NS::A")
    with pytest.raises(TypeError, match="must be string or iterable of strings"):
        ROOT.pythonization([1])


def test_a_pythonizor_takes_the_class_and_perhaps_its_name_and_nothing_else():
    with pytest.raises(TypeError, match="wrong number of parameters"):
        ROOT.pythonization("A")(lambda klass, name, other: None)


def test_what_is_no_class_and_private_names_are_handed_back_as_they_are():
    assert pythonizing.looked_up(5, "five") == 5
    assert pythonizing.looked_up(ROOT.TH1F, "_hidden") is ROOT.TH1F
    assert "__cpp_name__" not in vars(pythonizing.looked_up(ROOT.TH1F, "TH1F"))


def test_a_string_assigned_to_a_char_array_overwrites_its_bytes_and_leaves_the_rest():
    ROOT.gInterpreter.ProcessLine("struct PyzStaff { Int_t a; Char_t D[4]; Char_t N[3]; };")
    staff = ROOT.PyzStaff()
    staff.D = "SPS"
    staff.D = "PS"  # cppyy copies two bytes and no terminator, as ROOT's staff.py writes PSS
    assert staff.D == "PSS"
    staff.N = "DE"
    assert (staff.D, staff.N) == ("PSS", "DE")
    with pytest.raises(ValueError, match="buffer too large"):
        staff.D = "ABCDE"
    with pytest.raises(RuntimeError, match="assignment not allowed"):
        staff.D = ""
    staff.D = None  # what is not a string is held as it is
    assert staff.D is None


def test_a_translations_own_writes_to_a_char_array_store_the_string_whole():
    ROOT.gInterpreter.ProcessLine("struct PyzCopied { Char_t D[4]; };")
    ROOT.gInterpreter.ProcessLine('void PyzCopy(PyzCopied& c) { strcpy(c.D, "PS"); }')
    copied = ROOT.PyzCopied()
    copied.D = "SPS"
    ROOT.PyzCopy(copied)
    assert copied.D == "PS" and ROOT.PyzCopied is ROOT.PyzCopied


def test_only_a_sized_char_array_of_a_class_with_a_dictionary_of_members_is_converted():
    ROOT.gInterpreter.ProcessLine("struct PyzPlain { Char_t D[4]; };")
    member = ROOT.PyzPlain.D
    assert isinstance(member, pythonizing.CharArray) and member.size == 4
    with pytest.raises(AttributeError, match="D"):
        object.__new__(ROOT.PyzPlain).D  # noqa: B018 - never constructed, never set
    layout = ("Pyz", (), (("D", "char", "", ("N",)), ("E", "int", "", (2,))))
    translated = {"__module__": "__cint__"}
    slotted = type("Slotted", (), {**translated, "__slots__": ("D",), "_cxx_layout_": layout})
    unsized = type("Unsized", (), {**translated, "_cxx_layout_": layout})
    bare = type("Bare", (), translated)
    for klass in (slotted, unsized, bare):
        pythonizing.char_arrays(klass)
    assert not isinstance(vars(slotted)["D"], pythonizing.CharArray)
    assert "D" not in vars(unsized) and "E" not in vars(unsized)


def test_a_class_the_interpreter_is_given_is_bound_as_it_is_declared():
    @ROOT.pythonization("PyzDeclared")
    def pythonize(klass):
        klass.hello = lambda self: "hi"

    ROOT.gInterpreter.Declare("struct PyzDeclared { int x = 3; }; struct PyzOwn { int y; };")
    assert ROOT.PyzDeclared().hello() == "hi"
    assert ROOT.PyzDeclared.__cpp_name__ == "PyzDeclared"
    made = ROOT.PyzOwn()
    assert repr(made) == f"<cppyy.gbl.PyzOwn object at 0x{id(made):x}>"


def test_a_class_with_a_repr_of_its_own_keeps_it():
    class Shown:
        __module__ = pythonizing.TRANSLATED

        def __repr__(self):
            return "shown"

    assert repr(pythonizing.looked_up(Shown, "Shown")()) == "shown"
