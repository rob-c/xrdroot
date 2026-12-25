"""ROOT refuses an RNTuple field it could not store, and xrdroot says the same in ROOT's words.

``RFieldMeta.cxx`` asks the class table for the type (``EnsureValidClass``, :59) and then
``EnsureValidUserClass`` (:69) refuses ``TObject`` itself and any class a member-wise write
cannot split. ``tree/ntuple/test/rfield_class.cxx`` is the oracle: its ``MakeField<TDatime>``
must raise ``ROOT::RException`` because a custom streamer hides the class's layout, while the
empty, splittable classes either side of it are stored.

A field the *reader* makes is not asked: the file it reads holds the layout already, so the
gate belongs to the writer's own path and nowhere else.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import RException
from xrdroot.pycint.library import build_dictionary
from xrdroot.pyroot.core.reflection import FILE_INFOS, TClass
from xrdroot.pyroot.ntuple.fields import DICTIONARIED_STATE, refused_class
from xrdroot.pyroot.ntuple.model import RFieldBase


def test_a_class_nothing_in_the_session_describes_is_refused_in_roots_own_words() -> None:
    """``EnsureValidClass`` has no class to lay a record out from, and says so."""
    assert refused_class("NoSuchClassAnywhere") == (
        "RField: no I/O support for type NoSuchClassAnywhere"
    )
    model = ROOT.RNTupleModel.Create()
    with pytest.raises(RException, match="no I/O support for type NoSuchClassAnywhere"):
        model.MakeField["NoSuchClassAnywhere"]("nothing")


def test_tobject_is_refused_because_only_rfield_tobject_can_hold_it() -> None:
    """ROOT refuses ``TObject`` by name: its type name is not a record anyone writes."""
    assert refused_class("TObject") == "TObject is only supported through RField<TObject>"
    with pytest.raises(RException, match="TObject is only supported through RField<TObject>"):
        ROOT.RNTupleModel.Create().MakeField["TObject"]("obj")


def test_a_class_whose_members_a_custom_streamer_hides_cannot_be_stored_natively() -> None:
    """``TString`` cannot be split and holds eight bytes, which is ROOT's second refusal."""
    assert refused_class("TString") == "TString cannot be stored natively in RNTuple"
    with pytest.raises(RException, match="TString cannot be stored natively in RNTuple"):
        ROOT.RNTupleModel.Create().MakeField["TString"]("str")


def test_a_class_the_interpreter_declares_is_a_record_the_session_can_store() -> None:
    """An interpreted class is ``kInterpreted``, which ROOT accepts: only a name nothing
    describes is refused, not a class with no compiled dictionary."""
    ROOT.gInterpreter.Declare("struct GateDeclaredOnly { int value; };")
    assert refused_class("GateDeclaredOnly") == ""
    pointer = ROOT.RNTupleModel.Create().MakeField["GateDeclaredOnly"]("declared")
    assert type(pointer).__name__ == "GateDeclaredOnly"


def test_a_splittable_class_is_stored_whole() -> None:
    """``TLorentzVector`` splits, so neither of ROOT's class gates speaks."""
    assert refused_class("TLorentzVector") == ""


@pytest.mark.parametrize("spelling", ["int", "float", "double", "bool", "std::string"])
def test_a_fundamental_or_standard_type_is_no_class_to_ask_about(spelling: str) -> None:
    """A lowercase name is no class, so ``MakeField<int>`` is asked nothing at all."""
    assert refused_class(spelling) == ""


@pytest.mark.parametrize(
    "spelling", ["ROOT::RVec<int>", "std::vector<float>", "std::pair<int,int>"]
)
def test_a_templated_spelling_is_left_to_the_kits_own_vocabulary(spelling: str) -> None:
    """A template is not a class of ROOT's table: ``ROOT::RVec<int>`` is a field ROOT keeps."""
    assert refused_class(spelling) == ""


@pytest.mark.parametrize("spelling", ["my::Struct", "ROOT::RNoDictionary", "ROOT::Math::SMatrix"])
def test_a_qualified_class_name_is_asked_of_the_table_like_any_other(spelling: str) -> None:
    """A namespace is not a template: ``TClass::GetClass("my::Struct")`` answers nothing for a
    class no dictionary describes, so ROOT refuses the field and names it as it was spelled."""
    assert refused_class(spelling) == f"RField: no I/O support for type {spelling}"


def test_a_reader_still_makes_a_field_of_a_name_no_dictionary_describes() -> None:
    """``RFieldBase::Create`` is the reader's and the assembler's door: the file it is told
    about holds the class's layout, so the class gate must not close it."""
    field = RFieldBase.Create("held", "AtlasLikeDataVector<CustomStruct>").Unwrap()
    assert field.GetTypeName() == "AtlasLikeDataVector<CustomStruct>"


def test_a_class_a_file_described_is_stored_by_that_layout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A class only a file describes is no name the session lacks - ROOT reads it back as an
    emulated class - so nothing refuses it here."""
    monkeypatch.setitem(FILE_INFOS, "GateFileDescribed", [])
    assert refused_class("GateFileDescribed") == ""


def test_a_class_a_library_built_here_describes_is_stored_by_that_dictionary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``xrdroot build dictionary`` writes the ``libNAME.xrdlib`` ROOT's rootcling would, and
    a class it describes is a class the session can lay out - the set ROOT's class table is."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "GateGenerated.h").write_text("struct GateGenerated { float pt; };\n")
    build_dictionary("GateGenerated", [Path("GateGenerated.h")])
    assert refused_class("GateGenerated") == ""
    pointer = ROOT.RNTupleModel.Create().MakeField["GateGenerated"]("generated")
    assert type(pointer).__name__ == "GateGenerated"


class _Unreadable:
    """A class whose dictionary answers how well it is known and breaks on the next question."""

    def GetState(self) -> int:
        return DICTIONARIED_STATE

    def CanSplit(self) -> bool:
        raise AttributeError("a dictionary this kit cannot read")


def test_a_dictionary_xrdroot_cannot_read_says_nothing_about_storing_the_class(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A class the table knows is not refused over a question it cannot answer: no reason was
    established, and ROOT's refusal needs one."""
    monkeypatch.setattr(TClass, "GetClass", classmethod(lambda cls, *args: _Unreadable()))
    assert refused_class("TLorentzVector") == ""


def test_a_class_the_table_cannot_describe_at_all_has_no_io_support(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``EnsureValidClass`` asks the table for the type, so a table that answers nothing about
    the class leaves ROOT nothing to lay a record out from."""

    def broken(cls: Any, *args: Any) -> Any:
        raise AttributeError("a class table this kit cannot read")

    monkeypatch.setattr(TClass, "GetClass", classmethod(broken))
    assert refused_class("TLorentzVector") == "RField: no I/O support for type TLorentzVector"


def test_a_reason_is_asked_of_something_that_spells_no_class_at_all() -> None:
    """A value that is no type name - a number, or a ``MakeField`` given no type at all -
    asks for no class, so nothing is refused and the field is made."""
    assert refused_class(7) == ""
    pointer = ROOT.RNTupleModel.Create().MakeField("untyped")
    assert pointer.value == 0.0
