"""``TDataMember`` and ``TClass`` report the access, kind and bits a C++ declaration wrote.

A member's ``Property()`` is ROOT's bit mask over its access, type, storage and anonymous
layout.  The expected numbers here are ROOT 6.40.04's own, printed for the same declarations.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pycint.interactive import lines
from xrdroot.pycxx.runtime.cells import Cell
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pycxx.variables import SESSION, VARIABLES
from xrdroot.pyroot.core import reflection, troot

CLASSES = r"""
namespace MetaMD {
class Base {
protected:
   int protectedVar;
public:
   float publicVar;
   static double publicStatic;
};
class Derived : public Base {
protected:
   using Base::publicStatic;
public:
   using Base::protectedVar;
   using Base::publicVar;
};
class Rederived : public Derived {
   using Derived::publicStatic;
};
class Outer {
   struct { int InnerPrivate; };
protected:
   struct { TNamed InnerProtected; };
public:
   struct { long InnerPublic; };
};
struct AnonBag {
   union { int a; float b; };
   struct { short var; };
   enum { kEnumConst1 = 12 };
   const int ci = 7;
   static constexpr int sc = 4;
   int *const cp = nullptr;
   const int *pc = nullptr;
   int arr[2];
};
}
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path) -> Iterator[None]:
    declared = dict(DECLARED)
    unit = lines.session_unit()
    types = dict(unit.types)
    namespace = dict(unit.namespace)
    session = dict(SESSION)
    variables = dict(VARIABLES)
    templates = dict(reflection.CLASS_TEMPLATES)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared)
    unit.types.clear()
    unit.types.update(types)
    unit.namespace.clear()
    unit.namespace.update(namespace)
    SESSION.clear()
    SESSION.update(session)
    VARIABLES.clear()
    VARIABLES.update(variables)
    reflection.CLASS_TEMPLATES.clear()
    reflection.CLASS_TEMPLATES.update(templates)


def _declared() -> None:
    assert ROOT.gInterpreter.Declare(CLASSES)


def _members(cls: object, using: bool = False) -> tuple[tuple[str, str, int], ...]:
    found = (
        cls.GetListOfUsingDataMembers() if using else cls.GetListOfDataMembers()  # type: ignore[attr-defined]
    )
    return tuple((m.GetName(), m.GetTrueTypeName(), m.Property()) for m in found)


def test_a_declared_class_reports_its_members_access_and_type_bits() -> None:
    _declared()
    expect(
        (
            _members(ROOT.TClass.GetClass("MetaMD::Base")),
            (
                ("protectedVar", "int", reflection.kIsProtected | reflection.kIsNotReacheable
                 | reflection.kIsFundamental),
                ("publicVar", "float", reflection.kIsPublic | reflection.kIsFundamental),
                ("publicStatic", "double",
                 reflection.kIsPublic | reflection.kIsStatic | reflection.kIsFundamental),
            ),
        ),
        (_members(ROOT.TClass.GetClass("MetaMD::Derived")), ()),
        (
            _members(ROOT.TClass.GetClass("MetaMD::Derived"), using=True),
            (
                ("publicStatic", "double",
                 reflection.kIsUsing | reflection.kIsProtected | reflection.kIsNotReacheable
                 | reflection.kIsStatic | reflection.kIsFundamental),
                ("protectedVar", "int",
                 reflection.kIsUsing | reflection.kIsPublic | reflection.kIsFundamental),
                ("publicVar", "float",
                 reflection.kIsUsing | reflection.kIsPublic | reflection.kIsFundamental),
            ),
        ),
        (
            _members(ROOT.TClass.GetClass("MetaMD::Rederived"), using=True),
            (("publicStatic", "double",
              reflection.kIsUsing | reflection.kIsPrivate | reflection.kIsNotReacheable
              | reflection.kIsStatic | reflection.kIsFundamental),),
        ),
        (
            _members(ROOT.TClass.GetClass("MetaMD::Outer")),
            (
                ("InnerPrivate", "int",
                 reflection.kIsPrivate | reflection.kIsNotReacheable | reflection.kIsFundamental),
                ("InnerProtected", "TNamed",
                 reflection.kIsProtected | reflection.kIsNotReacheable | reflection.kIsClass),
                ("InnerPublic", "long", reflection.kIsPublic | reflection.kIsFundamental),
            ),
        ),
    )


def test_anonymous_union_enum_const_and_pointer_members_report_their_bits() -> None:
    _declared()
    fields = {
        m.GetName(): m
        for m in ROOT.TClass.GetClass("MetaMD::AnonBag").GetListOfDataMembers()
    }
    expect(
        (fields["a"].Property(),
         reflection.kIsPublic | reflection.kIsUnionMember | reflection.kIsFundamental),
        (fields["b"].Property(),
         reflection.kIsPublic | reflection.kIsUnionMember | reflection.kIsFundamental),
        (fields["var"].Property(), reflection.kIsPublic | reflection.kIsFundamental),
        (fields["kEnumConst1"].Property(),
         reflection.kIsPublic | reflection.kIsEnum | reflection.kIsStatic),
        (fields["kEnumConst1"].GetTrueTypeName(), ""),
        (fields["kEnumConst1"].GetFullTypeName(), ""),
        (fields["kEnumConst1"].IsEnum(), True),
        (fields["ci"].Property(),
         reflection.kIsPublic | reflection.kIsConstant | reflection.kIsFundamental),
        (fields["ci"].GetFullTypeName(), "const int"),
        (fields["ci"].GetTrueTypeName(), "const int"),
        (fields["ci"].IsEnum(), False),
        (fields["sc"].Property(),
         reflection.kIsPublic | reflection.kIsStatic | reflection.kIsConstant
         | reflection.kIsConstexpr | reflection.kIsFundamental),
        (fields["cp"].Property(),
         reflection.kIsPublic | reflection.kIsConstPointer | reflection.kIsPointer
         | reflection.kIsConstant | reflection.kIsFundamental),
        (fields["pc"].Property(),
         reflection.kIsPublic | reflection.kIsConstant | reflection.kIsPointer
         | reflection.kIsFundamental),
        (fields["arr"].Property(),
         reflection.kIsPublic | reflection.kIsArray | reflection.kIsFundamental),
    )


def test_a_qualified_class_lookup_reads_the_namespaces_own_class() -> None:
    ROOT.gInterpreter.Declare(
        "namespace MetaMD2 { struct Outer { int one; }; }"
        "namespace MetaMD3 { struct Outer { double two; }; }"
    )
    first = ROOT.TClass.GetClass("MetaMD2::Outer")
    second = ROOT.TClass.GetClass("MetaMD3::Outer")
    expect(
        (first.GetListOfDataMembers().FindObject("one") is not None, True),
        (first.GetListOfDataMembers().FindObject("two"), None),
        (second.GetListOfDataMembers().FindObject("two") is not None, True),
        (reflection._namespace_object("MetaMD2::Missing"), None),
        (reflection._namespace_specs("MetaMD2::Missing"), None),
        (reflection._namespace_object("MissingRootMetaNS"), None),
        (ROOT.TClass.GetClass("MetaMD2::Absent").GetState(), reflection.TClass.kEmulated),
        (ROOT.TClass.GetClass("NoSuchNSMeta::Thing").GetState(), reflection.TClass.kEmulated),
    )


def test_a_declared_namespace_reflects_its_members_and_using_declarations() -> None:
    ROOT.gInterpreter.Declare(
        "namespace MetaReflect { int one; constexpr double k = 2.0; }"
        "namespace MetaReflectUsing { using MetaReflect::one; }"
        "namespace MetaEmpty {}"
    )
    ns = ROOT.TClass.GetClass("MetaReflect")
    members = ns.GetListOfDataMembers()
    one = members.FindObject("one")
    k = members.FindObject("k")
    expect(
        (members.GetSize(), 2),
        (one.GetTrueTypeName(), "int"),
        (one.Property(), reflection.kIsPublic | reflection.kIsStatic | reflection.kIsFundamental),
        (k.GetTrueTypeName(), "const double"),
        (k.Property(),
         reflection.kIsPublic | reflection.kIsStatic | reflection.kIsConstant
         | reflection.kIsConstexpr | reflection.kIsFundamental),
        (ns.GetListOfUsingDataMembers().GetSize(), 0),
    )
    usings = ROOT.TClass.GetClass("MetaReflectUsing").GetListOfUsingDataMembers()
    pulled = usings.FindObject("one")
    expect(
        (usings.GetSize(), 1),
        (pulled.GetName(), "one"),
        (pulled.Property(),
         reflection.kIsUsing | reflection.kIsStatic | reflection.kIsPublic
         | reflection.kIsFundamental),
        (ROOT.TClass.GetClass("MetaReflectUsing").GetListOfDataMembers().GetSize(), 0),
        (ROOT.TClass.GetClass("MetaEmpty").GetListOfUsingDataMembers().GetSize(), 0),
    )
    ROOT.gInterpreter.Declare("namespace MetaReflect { int two; }")
    reopened = ROOT.TClass.GetClass("MetaReflect").GetListOfDataMembers()
    expect(
        (reopened.FindObject("one") is not None, True),
        (reopened.FindObject("two") is not None, True),
    )


def test_an_empty_class_and_a_native_class_use_the_plain_member_fallback() -> None:
    ROOT.gInterpreter.Declare("namespace MetaMD { struct Empty {}; }")
    expect(
        (ROOT.TClass.GetClass("MetaMD::Empty").GetListOfDataMembers().GetSize(), 0),
        (ROOT.TClass.GetClass("MetaMD::Empty").GetListOfUsingDataMembers().GetSize(), 0),
        (ROOT.TClass.GetClass("TNamed").GetListOfUsingDataMembers().GetSize(), 0),
    )


def _forget_global(name: str) -> None:
    listed = ROOT.gROOT.GetListOfGlobals()
    found = listed.FindObject(name)
    if found is not None:
        listed.Remove(found)
    DECLARED.pop(name, None)
    ROOT.__dict__.pop(name, None)
    unit = lines.session_unit()
    unit.types.pop(name, None)
    unit.namespace.pop(name, None)


def test_get_global_answers_a_prompt_variables_type_and_value() -> None:
    name = "meta_prompt_global_77"
    try:
        ROOT.gInterpreter.ProcessLine(f"int {name} = 4; {name}++;")
        found = ROOT.gROOT.GetGlobal(name)
        expect(
            (found.GetName(), name),
            (found.GetTypeName(), "int"),
            (found.GetAddress().value, 5),
            (found.GetAddress().ctype, "int"),
        )
    finally:
        _forget_global(name)


def test_get_global_reads_a_cell_stored_in_declared() -> None:
    name = "meta_cell_global_78"
    try:
        ROOT.__dict__.pop(name, None)
        ROOT.gInterpreter.ProcessLine(f"int {name} = 4; {name}++;")
        DECLARED[name] = Cell(9, "int")
        found = ROOT.gROOT.GetGlobal(name)
        expect((found.GetTypeName(), "int"), (found.GetAddress().value, 9))
    finally:
        _forget_global(name)


def test_global_type_name_falls_back_to_a_session_cell_for_auto() -> None:
    name = "meta_auto_global_79"
    unit = lines.session_unit()
    unit.types[name] = "auto"
    SESSION[name] = Cell(1, "int")
    try:
        assert troot._global_type_name(name, 1) == "int"
    finally:
        unit.types.pop(name, None)
        SESSION.pop(name, None)
    unit.types[name] = "auto"
    VARIABLES[name] = Cell(2.0, "double")
    try:
        assert troot._global_type_name(name, 2.0) == "double"
    finally:
        unit.types.pop(name, None)
        VARIABLES.pop(name, None)


def test_global_type_name_falls_back_to_the_python_type_without_a_translator(monkeypatch) -> None:
    monkeypatch.setattr(troot, "_translator", lambda name: None)
    assert troot._global_type_name("meta_missing_global_80", 2.5) == "float"


def test_get_global_answers_a_name_set_on_the_pyroot_namespace() -> None:
    name = "meta_pyroot_global_81"
    ROOT.__dict__[name] = 6
    try:
        found = ROOT.gROOT.GetGlobal(name)
        expect(
            (found.GetName(), name),
            (found.GetTypeName(), "int"),
            (found.GetAddress().value, 6),
        )
    finally:
        _forget_global(name)


def test_a_template_instance_substitutes_its_member_specs() -> None:
    ROOT.gInterpreter.Declare(
        "namespace MetaMD { template<class T> struct Box { T value; }; }"
    )
    found = ROOT.TClass.GetClass("MetaMD::Box<int>").GetListOfDataMembers()
    member = found.FindObject("value")
    expect(
        (found.GetSize(), 1),
        (member.GetTrueTypeName(), "int"),
        (member.Property(), reflection.kIsPublic | reflection.kIsFundamental),
    )


def test_type_property_helper_reads_const_pointer_reference_and_class_bits() -> None:
    expect(
        (reflection._type_property(""), 0),
        (reflection._type_property("int"), reflection.kIsFundamental),
        (reflection._type_property("const int"),
         reflection.kIsConstant | reflection.kIsFundamental),
        (reflection._type_property("int*"),
         reflection.kIsPointer | reflection.kIsFundamental),
        (reflection._type_property("int*const"),
         reflection.kIsConstPointer | reflection.kIsPointer | reflection.kIsConstant
         | reflection.kIsFundamental),
        (reflection._type_property("int&"),
         reflection.kIsReference | reflection.kIsFundamental),
        (reflection._type_property("TNamed"), reflection.kIsClass),
        (reflection._type_property("vector<int>"), reflection.kIsClass),
    )


def test_a_template_instance_substitutes_its_member_spec_type() -> None:
    spec = ("value", "T", "", (), "field", "public", ())
    assert reflection._substituted_spec(spec, {"T": "int"}) == (
        "value", "int", "", (), "field", "public", (),
    )


def test_a_template_instance_without_member_metadata_falls_back_to_namespace_specs() -> None:
    reflection.CLASS_TEMPLATES["MetaNoMeta::Empty"] = (["T"], [])
    assert reflection.TClass("MetaNoMeta::Empty<int>")._member_specs() is None
