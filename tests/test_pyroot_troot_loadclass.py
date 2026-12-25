"""What ``gROOT`` and ``gInterpreter`` answer about what a session has: the dictionary
``LoadClass`` reports, the function templates a declaration made at global scope, the object
``ClassInfo_New`` makes of a class, and the typedefs ``TypedefInfo_*`` walks.

Read off the roottest programs that ask. ``treeproblem/writer.C`` loads a class's dictionary
before it makes a ``TClonesArray`` of it; ``meta/method/execTemplate.C`` looks a free template up
through ``gROOT`` and a member one through its class; ``selector/simple/testSel.C`` makes a
selector through ``ClassInfo_New``; and ``cling/typedef/assertTypedefIter.C`` walks the
interpreter's typedefs - printing nothing, because a handle made with no name has not started to
walk, which is why its ``.ref`` is empty.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.core import reflection

#: A free function template, a second one of two parameters, and a class with a member template
#: beside a plain member function - ``execTemplate.C``'s own shape.
TEMPLATES = """
template <typename T>
T globalSet(T value) { return value; }

template <typename T, typename Q>
void setB(T first, Q second) { }

class TemplateHolder {
public:
   template <typename T>
   T getA(T value) { return value; }
   int plain() { return 1; }
};
"""


@pytest.fixture(autouse=True)
def _fresh_classes(tmp_path: Any) -> Iterator[None]:
    """Each test declares its own classes and leaves the session's table as it found it."""
    declared = dict(DECLARED)
    loaded = dict(reflection.LOADED_CLASSES)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared)
    reflection.LOADED_CLASSES.clear()
    reflection.LOADED_CLASSES.update(loaded)


def test_loading_a_class_reports_whether_a_dictionary_describes_it():
    """``TROOT::LoadClass`` loads the library a class's dictionary is in and answers 0 when the
    class is described afterwards, 1 when it is not - which is what a program calling it before
    ``new TClonesArray("Foo")`` is asking, the class having to be known by then."""
    run_source("class LoadedFoo {\npublic:\n   int fValue;\n};\n", "LoadedFoo.C", call=False)
    expect(
        (ROOT.gROOT.LoadClass("LoadedFoo", "LoadedFoo"), 0),
        (ROOT.gROOT.LoadClass("NoSuchClassAtAll", ""), 1),
    )


def test_a_free_function_template_is_found_through_the_session():
    """``gROOT->GetFunctionTemplate`` searches the interpreter's table of a macro's own functions
    before the classes, so a free template is found by the name it was declared with, and the
    instantiation of one - a plain function - is not a template at all."""
    run_source(TEMPLATES, "template.C", call=False)
    found = ROOT.gROOT.GetFunctionTemplate("globalSet")
    expect(
        (found.GetName(), "globalSet"),
        (found.GetClass(), None),  # a function of no class
        (ROOT.gROOT.GetFunctionTemplate("setB").GetName(), "setB"),
        (ROOT.gROOT.GetFunctionTemplate("plain"), None),
        (ROOT.gROOT.GetFunctionTemplate("nowhereAtAll"), None),
    )


def test_a_member_function_template_is_found_through_the_class_it_is_of():
    """The classes ``gROOT`` searches are the ones the session has a ``TClass`` for, which is
    what ``TClass::GetClass`` makes; each answers with its own member templates."""
    run_source(TEMPLATES, "template.C", call=False)
    holder = ROOT.TClass.GetClass("TemplateHolder")
    found = ROOT.gROOT.GetFunctionTemplate("getA")
    expect(
        (found.GetName(), "getA"),
        (found.GetClass() is holder, True),
        (holder.GetFunctionTemplate("getA").GetName(), "getA"),
    )


def test_a_class_handle_makes_an_object_of_the_class_it_describes():
    """``ClassInfo_New`` makes the object through the class's own constructor, and answers
    ``nullptr`` - which is what ``testSel.C`` reads as a failure - for the global scope's
    handle and for a class nothing here describes."""
    run_source("class Newable {\npublic:\n   Newable() : fValue(3) {}\n"
               "   int fValue;\n};\n", "Newable.C", call=False)  # fmt: skip
    interpreter = ROOT.gInterpreter
    made = interpreter.ClassInfo_New(interpreter.ClassInfo_Factory("Newable"))
    expect(
        (made.fValue, 3),
        (interpreter.ClassInfo_New(interpreter.ClassInfo_Factory("")), None),
        (interpreter.ClassInfo_New(interpreter.ClassInfo_Factory("NoSuchClassAtAll")), None),
    )


def test_the_typedefs_a_name_resolves_through_are_walked_one_hand_at_a_time():
    """``assertTypedefIter.C`` makes a handle with no name and prints a name and a true name for
    each step of ``TypedefInfo_Next``; its ``.ref`` is empty because such a handle walks nothing.
    ``TypedefInfo_Init`` starts a walk at a typedef, and the walk ends at the last of them."""
    from xrdroot.pyroot.core.reflection import TYPEDEFS

    interpreter = ROOT.gInterpreter
    empty = interpreter.TypedefInfo_Factory()
    expect(
        (interpreter.TypedefInfo_IsValid(empty), False),
        (interpreter.TypedefInfo_Next(empty), False),
        (interpreter.TypedefInfo_Name(empty), ""),
        (interpreter.TypedefInfo_TrueName(empty), ""),
    )
    info = interpreter.TypedefInfo_Factory("Int_t")
    expect(
        (interpreter.TypedefInfo_IsValid(info), True),
        (interpreter.TypedefInfo_Name(info), "Int_t"),
        (interpreter.TypedefInfo_TrueName(info), "int"),
    )
    walked = []
    while interpreter.TypedefInfo_Next(info):
        name = interpreter.TypedefInfo_Name(info)
        walked.append((name, interpreter.TypedefInfo_TrueName(info)))
    remaining = list(TYPEDEFS)[list(TYPEDEFS).index("Int_t") + 1 :]
    assert walked == [(name, TYPEDEFS[name]) for name in remaining]
    # a name no typedef of the session's covers starts no walk, as ROOT's Init answers 0 for it
    expect(
        (interpreter.TypedefInfo_Init(info, "Long64_t"), True),
        (interpreter.TypedefInfo_TrueName(info), "long long"),
        (interpreter.TypedefInfo_Init(info, "NoSuchTypedefAtAll"), False),
        (interpreter.TypedefInfo_IsValid(info), False),
        (interpreter.TypedefInfo_Next(info), False),
        (interpreter.TypedefInfo_Delete(info), None),
    )
