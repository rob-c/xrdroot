"""ROOT's ``CheckedHash`` and recursive-removal consistency checks over live classes."""

from __future__ import annotations

from typing import Any

import pytest
from pycxx.runtime.objects import delete

import xrdroot.pyroot as ROOT
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.core import reflection
from xrdroot.pyroot.core.rangecast import TypedElement

HASH_CODE = r"""
#include "TROOT.h"

class FirstOverload : public TObject
{
public:
   virtual ULong_t Hash() const { return 1; }
   ClassDefInline(FirstOverload, 2);
};

class SecondOverload : public FirstOverload
{
public:
   virtual ULong_t Hash() const { return 2; }
   ClassDefInline(SecondOverload, 2);
};

class SecondNoHash : public FirstOverload
{
public:
   ClassDefInline(SecondNoHash, 2);
};

class SecondAbstract : public FirstOverload
{
public:
   virtual int Get() = 0;
   ClassDef(SecondAbstract, 2);
};

class Third : public SecondAbstract
{
public:
   int Get() override { return 0; }
   ClassDefInlineOverride(Third, 2);
};

class FirstOverloadCorrect : public TObject
{
public:
   ~FirstOverloadCorrect() {
      ROOT::CallRecursiveRemoveIfNeeded(*this);
   }
   virtual ULong_t Hash() const { return 3; }
   ClassDefInline(FirstOverloadCorrect, 2);
};

class SecondCorrectAbstract : public FirstOverloadCorrect
{
public:
   virtual int Get() = 0;
   ClassDef(SecondCorrectAbstract, 2);
};

class SecondCorrectAbstractHash : public FirstOverloadCorrect
{
public:
   ~SecondCorrectAbstractHash() {
      ROOT::CallRecursiveRemoveIfNeeded(*this);
   }
   virtual ULong_t Hash() const { return 4; }
   virtual int Get() = 0;
   ClassDef(SecondCorrectAbstractHash, 2);
};

class ThirdCorrect : public SecondCorrectAbstract
{
public:
   int Get() override { return 0; }
   ClassDefInlineOverride(ThirdCorrect, 2);
};

class SecondInCorrectAbstract : public FirstOverloadCorrect
{
public:
   virtual ULong_t Hash() const { return 5; }
   virtual int Get() = 0;
   ClassDef(SecondInCorrectAbstract, 2);
};

class ThirdInCorrect : public SecondInCorrectAbstract
{
public:
   int Get() override { return 0; }
   ClassDefInlineOverride(ThirdInCorrect, 2);
};

class WrongSetup : public TObject
{
public:
   virtual ULong_t Hash() const { return 6; }
   ClassDefInline(WrongSetup, 2);
};

class AbstractHash : public TObject
{
public:
   virtual ULong_t Hash() const { return 7; }
   virtual int Get() = 0;
   ClassDefInline(AbstractHash, 2);
};

class AbstractMiddle : public AbstractHash
{
public:
   ClassDefInline(AbstractMiddle, 2);
};

class ConcreteEnd : public AbstractMiddle
{
public:
   int Get() override { return 0; }
   ClassDefInlineOverride(ConcreteEnd, 2);
};

class NoDefault : public TObject
{
public:
   explicit NoDefault(int x) : fX(x) {}
   virtual ULong_t Hash() const { return 8; }
   int fX;
   ClassDefInline(NoDefault, 1);
};

class DefaultCtor : public TObject
{
public:
   DefaultCtor() {}
   ClassDefInline(DefaultCtor, 1);
};

class NoDictionary : public TObject
{
public:
   virtual ULong_t Hash() const { return 9; }
};

class InlineCompiledOnly : public TObject
{
public:
   virtual ULong_t Hash() const { return 6; }
   ClassDefInline(InlineCompiledOnly, 2);
};
"""


@pytest.fixture(autouse=True)
def _isolated_reflection():
    """Keep the declared classes, loaded TClass objects and cleanup list to this test."""
    loaded = dict(reflection.LOADED_CLASSES)
    generated = set(reflection.GENERATED)
    disagreed = set(reflection.DISAGREED)
    must_clean = ROOT.gROOT.MustClean()
    cleanups = ROOT.gROOT.GetListOfCleanups()
    kept = list(cleanups)
    try:
        yield
    finally:
        ROOT.gROOT.SetMustClean(must_clean)
        for item in list(cleanups):
            if all(item is not old for old in kept):
                cleanups.Remove(item)
        reflection.LOADED_CLASSES.clear()
        reflection.LOADED_CLASSES.update(loaded)
        reflection.GENERATED.clear()
        reflection.GENERATED.update(generated)
        reflection.DISAGREED.clear()
        reflection.DISAGREED.update(disagreed)


def _declare() -> None:
    assert ROOT.gInterpreter.Declare(HASH_CODE) is True


def _class(name: str) -> Any:
    found = reflection.TClass(name)
    assert found._class() is not None
    return found


def test_a_class_def_inline_is_in_the_dictionary_table_but_a_plain_declaration_is_not() -> None:
    _declare()
    assert ROOT.TClassTable.GetDict("InlineCompiledOnly") is not None
    assert ROOT.TClass.GetClass("InlineCompiledOnly") is not None
    assert ROOT.TClassTable.GetDict("NoDictionary") is None
    assert ROOT.TClass.GetClass("NoDictionary") is not None


def test_a_non_class_declaration_does_not_enter_the_dictionary_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _declare()
    monkeypatch.setitem(DECLARED, "_not_a_class", 42)
    assert ROOT.TClassTable.GetDict("InlineCompiledOnly") is not None


def test_the_abstract_bit_and_property_describe_declared_and_unknown_classes() -> None:
    _declare()
    abstract = reflection.TClass.GetClass("SecondAbstract")
    concrete = reflection.TClass.GetClass("Third")
    assert abstract.IsAbstract() is True
    assert concrete.IsAbstract() is False
    assert abstract.Property() & reflection.kIsAbstract
    assert not concrete.Property() & reflection.kIsAbstract
    assert reflection.TClass("int").IsAbstract() is False


def test_an_abstract_declared_class_refuses_construction_and_tclass_has_no_new_object() -> None:
    _declare()
    assert reflection.TClass.GetClass("SecondAbstract").New() is None
    with pytest.raises(TypeError, match="Missing pure virtual overrides for Get"):
        ROOT.SecondAbstract()
    assert isinstance(ROOT.Third(), ROOT.SecondAbstract)


def test_default_constructor_and_local_hash_are_answered_from_the_declared_methods() -> None:
    _declare()
    assert reflection.TClass("int").HasDefaultConstructor() is False
    assert reflection.TClass.GetClass("FirstOverload").HasDefaultConstructor() is True
    assert reflection.TClass.GetClass("DefaultCtor").HasDefaultConstructor() is True
    assert reflection.TClass.GetClass("NoDefault").HasDefaultConstructor() is False
    assert reflection.TClass.GetClass("FirstOverload").HasLocalHashMember() is True
    assert reflection.TClass.GetClass("SecondNoHash").HasLocalHashMember() is False


ROOT_CLASSES = (
    "TObject",
    "TNamed",
    "TH1",
    "TH1F",
    "TEnvRec",
    "TDataType",
    "TObjArray",
    "TList",
    "THashList",
    "TClass",
    "TInterpreter",
    "TMethod",
)

CHECKED_ROOT_CLASSES = tuple(name for name in ROOT_CLASSES if name != "TInterpreter")


def test_roots_own_classes_have_a_consistent_hash_and_recursive_remove() -> None:
    _declare()
    for name in ROOT_CLASSES:
        assert reflection.TClass(name).HasConsistentHashMember() is True, name


def test_roots_own_objects_pass_a_checked_hash() -> None:
    _declare()
    for name in CHECKED_ROOT_CLASSES:
        obj = reflection.TClass.GetClass(name).New()
        assert obj is not None, name
        obj.CheckedHash()
        assert obj.HasInconsistentHash() is False, name
        delete(obj)


def test_a_checked_hash_of_an_unregistered_class_is_consistent() -> None:
    class Unregistered(ROOT.TObject):
        def ClassName(self) -> str:
            return "int"

        def Hash(self) -> int:
            return 7

    obj = Unregistered()
    assert obj.CheckTObjectHashConsistency() is True
    assert obj.CheckedHash() == 7
    assert obj.HasInconsistentHash() is False


def test_checked_hash_marks_failing_classes_and_leaves_correct_ones_alone() -> None:
    _declare()
    failing = (
        "FirstOverload",
        "SecondOverload",
        "SecondNoHash",
        "Third",
        "WrongSetup",
        "ThirdInCorrect",
        "ConcreteEnd",
    )
    correct = ("FirstOverloadCorrect", "ThirdCorrect")
    for name in failing:
        obj = reflection.TClass.GetClass(name).New()
        obj.CheckedHash()
        assert obj.HasInconsistentHash() is True, name
        delete(obj)
    for name in correct:
        obj = reflection.TClass.GetClass(name).New()
        obj.CheckedHash()
        assert obj.HasInconsistentHash() is False, name
        delete(obj)


def test_a_failing_class_names_itself_and_remembers_the_answer(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _declare()
    found = _class("FirstOverload")
    assert found.HasConsistentHashMember() is False
    expected = (
        "Error in <ROOT::Internal::TCheckHashRecursiveRemoveConsistency::CheckRecursiveRemove>: "
        "The class FirstOverload overrides TObject::Hash but does not call TROOT::RecursiveRemove "
        "in its destructor (seen while checking FirstOverload)."
    )
    assert expected in capsys.readouterr().err
    assert found.HasConsistentHashMember() is False
    assert capsys.readouterr().err == ""


def test_failing_classes_are_reported_with_the_base_that_overrides_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _declare()
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(reflection, "message", lambda *args: calls.append(args))
    cases = {
        "SecondOverload": "SecondOverload",
        "SecondNoHash": "FirstOverload",
        "SecondAbstract": "FirstOverload",
        "Third": "FirstOverload",
        "ThirdInCorrect": "SecondInCorrectAbstract",
        "ConcreteEnd": "AbstractHash",
    }
    for name, base in cases.items():
        calls.clear()
        assert _class(name).HasConsistentHashMember() is False, name
        message = calls[-1][2] % calls[-1][3:]
        assert f"The class {base} overrides TObject::Hash" in message, name
        assert f"(seen while checking {name})." in message, name


def test_an_abstract_or_unconstructible_class_is_never_probed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _declare()
    monkeypatch.setattr(reflection, "message", lambda *args: pytest.fail("unexpected diagnostic"))
    for name in ("SecondCorrectAbstractHash", "SecondInCorrectAbstract", "NoDefault"):
        assert _class(name).HasConsistentHashMember() is False, name
    for name in ("FirstOverloadCorrect", "SecondCorrectAbstract", "ThirdCorrect"):
        assert _class(name).HasConsistentHashMember() is True, name


def test_the_generic_error_names_the_class_when_no_base_is_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _declare()
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(reflection, "message", lambda *args: calls.append(args))
    monkeypatch.setattr(reflection.TClass, "_find_missing_hash_remove", lambda self: None)
    assert _class("FirstOverload").HasConsistentHashMember() is False
    assert calls[-1][2] % calls[-1][3:] == (
        "The class FirstOverload or one of its base classes override TObject::Hash but does not "
        "call TROOT::CallRecursiveRemoveIfNeeded in its destructor.\n"
    )


def test_a_new_object_of_a_checked_class_starts_with_the_expected_name() -> None:
    _declare()
    for name in ("TEnvRec", "TClass"):
        obj = reflection.TClass.GetClass(name).New()
        assert obj.GetName() == "", name
        obj.CheckedHash()
        assert obj.HasInconsistentHash() is False, name


def test_a_consistent_hash_probe_ignores_another_object_and_runs_without_a_recorded_hash() -> None:
    target = ROOT.TNamed("probe", "")
    checker = reflection._HashConsistency(target, target.Hash())
    checker.RecursiveRemove(object())
    assert checker.removed is False
    checker.RecursiveRemove(target)
    assert checker.removed is True
    checker.RecursiveRemove(target)
    assert checker.removed is True


def test_a_direct_probe_finds_no_missing_hash_remove_on_a_consistent_class() -> None:
    _declare()
    assert reflection.TClass("int")._hash_state() == reflection._HASH_CONSISTENT
    assert reflection.TClass.GetClass("TInterpreter")._hash_state() == reflection._HASH_CONSISTENT
    assert reflection.TClass.GetClass("TObject")._find_missing_hash_remove() is None
    assert _class("SecondCorrectAbstract")._find_missing_hash_remove() is None


def test_a_collection_index_matches_identity_not_only_a_shared_name() -> None:
    a, b, c = (ROOT.TNamed(name, "") for name in ("a", "b", "c"))
    held = ROOT.TList()
    for item in (b, a, c):
        held.Add(item)
    assert [held.IndexOf(item) for item in (b, a, c)] == [0, 1, 2]
    assert held.IndexOf(ROOT.TNamed("b", "")) == -1
    assert held.IndexOf(ROOT.TNamed("missing", "")) == -1
    assert held.IndexOf(object()) == -1
    assert ROOT.TList().IndexOf(a) == -1


def test_a_typed_range_element_indexes_and_removes_its_object() -> None:
    held_item = ROOT.TNamed("held", "")
    held = ROOT.TList()
    held.Add(held_item)
    typed = TypedElement(held_item, ROOT.TObject)
    assert held.IndexOf(typed) == 0
    assert held.Remove(typed) is held_item
    assert held.Remove(typed) is None


def test_a_collection_recurses_through_holders_and_removes_every_copy() -> None:
    outer = ROOT.TList()
    inner = ROOT.TList()
    plain = ROOT.TObject()
    other = object()
    target = ROOT.TNamed("target", "")
    keep = ROOT.TNamed("keep", "")
    inner.Add(target)
    inner.Add(target)
    inner.Add(keep)
    outer.Add(plain)
    outer.Add(other)
    outer.Add(inner)
    outer.RecursiveRemove(target)
    assert list(inner) == [keep]
    assert list(outer) == [plain, other, inner]
    outer.RecursiveRemove(None)
    assert list(outer) == [plain, other, inner]
    outer.RecursiveRemove(keep)
    assert list(inner) == []


def test_a_collections_nested_count_follows_bulk_changes_and_removals() -> None:
    outer = ROOT.TList()
    inner = ROOT.TList()
    child = ROOT.TNamed("child", "")
    inner.Add(child)
    outer.Add(inner)
    outer.Add(object())
    outer.AddFirst(ROOT.TNamed("first", ""))
    outer.Remove(inner)
    outer.Add(inner)
    outer.RecursiveRemove(child)
    assert list(inner) == []
    outer.Add(inner)
    assert outer._nested_count() == 2
    outer.Remove(inner)
    outer.Remove(inner)
    outer.Remove(object())
    assert outer._nested_count() == 0
    outer.Add(inner)
    outer.Clear()
    outer.Add(inner)
    outer.Delete()
    assert outer.IsEmpty()


def test_cleanup_marked_collections_and_maps_leave_the_cleanup_list_on_deletion() -> None:
    cleanups = ROOT.gROOT.GetListOfCleanups()
    for made in (ROOT.TList(), ROOT.TMap()):
        cleanups.Add(made)
        made.SetBit(ROOT.TObject.kMustCleanup)
        delete(made)
        assert all(item is not made for item in cleanups)


def test_deleting_a_cleanup_marked_named_object_removes_it_from_its_holder() -> None:
    holder = ROOT.TList()
    target = ROOT.TNamed("gone", "")
    holder.Add(target)
    ROOT.gROOT.GetListOfCleanups().Add(holder)
    target.SetBit(ROOT.TObject.kMustCleanup)
    delete(target)
    assert list(holder) == []
    assert target.TestBit(ROOT.TObject.kMustCleanup) is False
    fresh = ROOT.TNamed("plain", "")
    delete(fresh)
    delete(ROOT.TObject())


def test_must_clean_and_the_required_cleanup_mark_decide_whether_a_deletion_reports() -> None:
    holder = ROOT.TList()
    kept = ROOT.TNamed("kept", "")
    required = ROOT.TNamed("required", "")
    holder.Add(kept)
    holder.Add(required)
    ROOT.gROOT.GetListOfCleanups().Add(holder)
    ROOT.gROOT.SetMustClean(False)
    kept.SetBit(ROOT.TObject.kMustCleanup)
    delete(kept)
    assert list(holder) == [kept, required]
    assert kept.TestBit(ROOT.TObject.kMustCleanup) is True
    ROOT.Internal.SetRequireCleanup(required)
    assert ROOT.Internal.RequiresCleanup(required) is True
    required.SetBit(ROOT.TObject.kMustCleanup)
    delete(required)
    assert list(holder) == [kept]
    ROOT.gROOT.SetMustClean(True)


def test_the_cleanup_functions_answer_for_plain_objects_and_the_session_itself() -> None:
    plain = ROOT.TObject()
    assert ROOT.Internal.RequiresCleanup(plain) is False
    ROOT.Internal.SetRequireCleanup(plain)
    assert plain.TestBit(ROOT.TObject.kIsReferenced) is True
    assert plain.GetUniqueID() == 0
    assert ROOT.Internal.RequiresCleanup(plain) is True
    plain.SetUniqueID(5)
    assert ROOT.Internal.RequiresCleanup(plain) is False
    ROOT.Internal.CallRecursiveRemoveIfNeeded(plain)
    assert plain.TestBit(ROOT.TObject.kMustCleanup) is False
    ROOT.gROOT.SetBit(ROOT.TObject.kMustCleanup)
    try:
        ROOT.Internal.CallRecursiveRemoveIfNeeded(ROOT.gROOT)
        assert ROOT.gROOT.TestBit(ROOT.TObject.kMustCleanup) is True
    finally:
        ROOT.gROOT.ResetBit(ROOT.TObject.kMustCleanup)
