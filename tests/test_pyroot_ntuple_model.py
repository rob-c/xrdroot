"""RNTuple models by ROOT's names: fields declared by C++ type, and the entries holding values."""

from __future__ import annotations

import numpy
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot import stl
from xrdroot.pyroot.core.objects import typed
from xrdroot.pyroot.ntuple import fields
from xrdroot.pyroot.ntuple.fields import RFieldPtr, _default_object, field_type
from xrdroot.pyroot.ntuple.model import RFieldBase, RResult, RSimpleField
from xrdroot.rntuple.writer import RecordSpec


def _spec_matches(found, wanted: str) -> bool:
    if isinstance(found.spec, fields.CollectionSpec):
        return (found.spec.cxx, found.spec.item) == (wanted, found.dtype)
    return found.spec == wanted


@pytest.mark.parametrize(
    ("cxx", "kept", "spec"),
    [
        ("int", "std::int32_t", "std::int32_t"),
        ("unsigned long", "std::uint64_t", "std::uint64_t"),
        ("std::uint16_t", "std::uint16_t", "std::uint16_t"),
        ("float", "float", "float"),
        ("bool", "bool", "bool"),
        ("std::string", "std::string", str),
        ("std::vector<float>", "std::vector<float>", "std::vector<float>"),
        # ROOT has a field class of its own for an RVec, so the name a file keeps is the
        # RVec's: `ntuple_type_name.PropagateTypeAlias` and `ntuple_show.RVecTypeErased`
        # both hold ROOT to that name, and ROOT 6.40 answers `ROOT::VecOps::RVec<int32_t>`.
        (
            "ROOT::RVec<int>",
            "ROOT::VecOps::RVec<std::int32_t>",
            "ROOT::VecOps::RVec<std::int32_t>",
        ),
    ],
)
def test_a_field_type_is_kept_by_the_name_roots_files_use(cxx, kept, spec) -> None:
    found = field_type(cxx)
    assert found.cxx == kept and _spec_matches(found, spec)


@pytest.mark.parametrize("cxx", ["TVector3*", "auto", "foo<int>", "std::vector<flaot>"])
def test_a_field_of_a_record_or_a_nested_collection_is_refused(cxx) -> None:
    with pytest.raises(UnsupportedFeatureError, match="RNTuple field of type"):
        field_type(cxx)


@pytest.mark.parametrize(
    ("cxx", "kept"),
    [
        ("std::vector<std::string>", "std::vector<std::string>"),
        ("ROOT::RVec<TVector3>", "ROOT::VecOps::RVec<TVector3>"),
        ("std::vector<std::array<float,2>>", "std::vector<std::array<float,2>>"),
        ("ROOT::RVec<std::vector<float>>", "ROOT::VecOps::RVec<std::vector<float>>"),
    ],
)
def test_a_vector_of_a_field_of_its_own_is_a_collection_over_that_field(cxx, kept) -> None:
    """A vector of numbers is a column of the numbers; an item that has a field of its
    own - a string, an array, a record, another vector - is a collection over that
    field, as ROOT writes it, and an ``ROOT::RVec`` is stored alike under the name of the
    field class ROOT keeps for it."""
    found = field_type(cxx)
    assert found.cxx == kept and not found.vector and found.item is not None
    assert found.spec.cxx == kept


def test_a_bitset_is_held_as_its_bits_and_declared_by_how_many_there_are() -> None:
    """``std::bitset<16>`` is one field type of its own, whose entry holds the bits."""
    found = field_type("std::bitset<16>")
    assert (found.cxx, found.bits, found.spec) == ("std::bitset<16>", 16, "std::bitset<16>")
    held = found.holder()
    assert isinstance(held, RFieldPtr) and held.value.to_ulong() == 0
    assert found.zero().to_string() == "0" * 16
    assert field_type("int").bits == 0 and field_type("std::vector<int>").bits == 0
    model = ROOT.RNTupleModel.Create()
    model.AddField(RFieldBase.Create("foo", "std::bitset<16>").Unwrap())
    entry = model.GetDefaultEntry()
    entry["foo"] = 0xFA2
    assert entry["foo"].to_ulong() == 0xFA2
    entry["foo"] = ROOT.std.bitset[16](0x0F)
    assert entry["foo"].to_ulong() == 0x0F


def test_a_record_is_held_as_the_object_its_class_default_constructs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``MakeField<T>(name)`` hands out what a class's default constructor makes, so a fill
    of nothing writes the class's default member initialisers - which is why roottest's
    makeproject reads back ``bar == {1, 2}`` and ``foo == 0xfa2``."""

    class Point:
        def __init__(self) -> None:
            self.fX, self.fY, self.fZ = 1.0, 2.0, 3.0

    class Event:
        def __init__(self) -> None:
            self.fP = Point()
            self.fE = 4.0

    monkeypatch.setattr(fields, "_default_object", lambda cxx: Event())
    held = field_type("TLorentzVector").holder()
    assert isinstance(held, Event) and held.fE == 4.0
    assert (held.fP.fX, held.fP.fZ) == (1.0, 3.0)


def test_a_record_whose_object_lacks_a_member_is_held_as_its_members_holders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An object that does not keep every member the dictionary lists as an attribute of that
    name cannot be what a fill reads, so the holder is a ``dict`` of the members' holders,
    each starting from what the object has of it, or else the member's zero."""

    class Event:
        def __init__(self) -> None:
            self.fE = 4.0

    monkeypatch.setattr(fields, "_default_object", lambda cxx: Event())
    held = field_type("TLorentzVector").holder()
    assert held["fE"].value == 4.0
    assert (held["fP"]["fX"].value, held["fP"]["fZ"].value) == (0.0, 0.0)


def test_a_default_object_is_the_class_a_dictionary_declares_or_there_is_none() -> None:
    """The object a record's holder is filled from exists only where a dictionary here
    declares the class; a name none does has its members' zeros alone."""
    assert isinstance(_default_object("TLorentzVector"), ROOT.TLorentzVector)
    assert _default_object("NoClassIsDeclaredUnderThisName") is None


def test_a_record_no_dictionary_declares_is_read_as_its_members_alone() -> None:
    """A class nobody declared here has no object to make, so a view hands out the
    members the file keeps, as a ``dict``."""
    assert field_type("NoSuchEventClass").value({}) == {}


def test_a_class_with_no_default_constructor_makes_no_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``find_class`` gives a class, and ``cls()`` is what may fail: a class whose only
    constructor takes an argument is one ROOT could not make for a file either."""

    class NoDefault:
        def __init__(self, required: int) -> None:
            self.required = required

    monkeypatch.setattr(stl, "_resolve_root_type", lambda cxx: NoDefault)
    assert _default_object("NoDefault") is None


def test_a_member_of_a_container_kind_is_the_objects_own_container() -> None:
    """A vector, a set or a map member is held as the object holds it, not as a copy, so
    that what a macro puts in the object is what a fill writes."""

    class Event:
        def __init__(self) -> None:
            self.v = ROOT.std.vector["int"]([1, 2])

    made = Event()
    assert fields._member_holder("v", field_type("std::vector<int>"), made) is made.v


def test_a_value_from_a_file_is_held_as_c_holds_the_fields_type() -> None:
    """A view hands out a bitset of its bits, a vector of its items and a set or a map of
    its own, rather than the columns' arrays."""
    bits = numpy.array([bool(0xFA2 >> bit & 1) for bit in range(16)])
    assert field_type("std::bitset<16>").value(bits).to_ulong() == 0xFA2
    vector = field_type("std::vector<int>").value(numpy.array([1, 2], dtype="int32"))
    assert (vector.size(), list(vector)) == (2, [1, 2])
    items = field_type("std::unordered_set<double>").value(numpy.array([3.5, 1.5]))
    assert sorted(items) == [1.5, 3.5]
    kept = field_type("std::unordered_map<int,std::string>").value({2: "two"})
    assert dict(kept.items()) == {2: "two"}
    assert field_type("std::string").value("text") == "text"


def test_a_number_or_string_is_held_by_a_pointer_and_a_vector_is_itself() -> None:
    held = field_type("int").holder()
    assert isinstance(held, RFieldPtr) and held.value == 0 and held[0] == 0
    held[0] = 4
    assert held.value == 4 and "holding 4" in repr(held)
    assert field_type("std::string").holder().value == ""
    vector = field_type("std::vector<double>").holder()
    vector.push_back(1.5)
    assert list(vector) == [1.5]


def test_a_template_method_takes_its_type_in_brackets_or_finds_it_itself() -> None:
    class Thing:
        @typed
        def Make(self, kind, name):
            return kind, name

    assert isinstance(Thing.__dict__["Make"].__get__(None, Thing), typed)
    assert Thing().Make["int"]("n") == ("int", "n")
    assert Thing().Make("n") == (None, "n")


def test_a_model_hands_out_the_holders_its_default_entry_keeps() -> None:
    model = ROOT.RNTupleModel.Create()
    n = model.MakeField["int"]("n")
    pt = model.MakeField["std::vector<float>"]("pt", "momenta")
    assert model.GetDefaultEntry().GetPtr["int"]("n") is n
    assert model.GetFieldNames() == ["n", "pt"] and "n, pt" in repr(model)
    assert model.GetField("pt").GetDescription() == "momenta"
    assert [value.GetField().GetFieldName() for value in model.GetDefaultEntry()] == ["n", "pt"]
    assert next(iter(model.GetDefaultEntry())).GetPtr["int"]() is n
    assert pt is not model.CreateEntry().GetPtr("pt")
    with pytest.raises(KeyError, match="invalid field: x"):
        model.GetField("x")
    with pytest.raises(ValueError, match="already exists"):
        model.MakeField["int"]("n")
    model.Freeze()
    assert model.IsFrozen()
    with pytest.raises(RuntimeError, match="frozen model"):
        model.MakeField["int"]("m")


def test_a_bare_model_has_no_default_entry_but_makes_entries() -> None:
    model = ROOT.RNTupleModel.CreateBare()
    assert model.MakeField["float"]("x") is None and "no fields" not in repr(model)
    with pytest.raises(RuntimeError, match="bare model"):
        model.GetDefaultEntry()
    entry = model.CreateBareEntry()
    assert entry.GetPtr("x").value == 0.0
    copied = model.Clone()
    assert copied.GetFieldNames() == ["x"] and "no fields" in repr(ROOT.RNTupleModel())


def test_an_entry_binds_a_value_and_names_its_fields_when_one_is_missing() -> None:
    entry = ROOT.RNTupleModel.Create().CreateEntry()
    with pytest.raises(KeyError, match="no fields"):
        entry.GetPtr("x")
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("a")
    entry = model.CreateEntry()
    mine = field_type("int").holder()
    entry.BindValue["int"]("a", mine)
    assert entry.GetPtr("a") is mine and entry.values() == {"a": mine}
    with pytest.raises(KeyError, match="has a"):
        entry.BindValue("b", mine)


def test_a_field_made_apart_is_cloned_under_another_name() -> None:
    field = ROOT.RField["float"]("x")
    assert field.GetTypeName() == "float" and "'x' of float" in repr(field)
    assert ROOT.RField("y").GetTypeName() == "double"
    field.SetDescription("an x")
    clone = field.Clone("y")
    assert (clone.GetFieldName(), clone.GetQualifiedFieldName(), clone.GetDescription()) == (
        "y", "y", "an x")  # fmt: skip
    field.SetHalfPrecision()
    assert repr(field.kind().spec) == "<LowPrecisionSpec half keeping a half of a float32>"


def test_a_field_made_from_a_type_name_comes_back_in_a_result() -> None:
    result = RFieldBase.Create("pt", "std::vector<float>", "momenta")
    # ROOT's ``GetError()`` is the null pointer where the result holds a value, and a
    # descriptor builder's is the ``RError`` saying why there is none.
    assert isinstance(result, RResult) and result.IsValid() and result.GetError() is None
    field = result.Unwrap()
    assert result.Inspect() is field and "RResult" in repr(result)
    assert type(field) is ROOT.RField and isinstance(field, RFieldBase)
    assert (field.GetFieldName(), field.GetTypeName(), field.GetDescription()) == (
        "pt", "std::vector<float>", "momenta")  # fmt: skip
    model = ROOT.RNTupleModel.Create()
    model.AddField(RFieldBase.Create("n", "int").Unwrap())
    assert model.GetFieldNames() == ["n"] and model.GetDefaultEntry().GetPtr("n").value == 0


def test_a_set_or_a_map_is_a_collection_field_over_the_item_under_it() -> None:
    """roottest's makeproject header holds a ``std::unordered_set<double>``, a
    ``std::unordered_map<int, std::string>`` and a ``std::unordered_multimap<std::string,
    std::vector<float>>``; ROOT writes each as a collection - a set over its item, a map
    over the record of a key and a value - so each is a field of its item's type."""
    spam = field_type("std::unordered_set<double>")
    assert (spam.cxx, spam.collection, spam.record, spam.item.cxx) == (
        "std::unordered_set<double>", True, False, "double")  # fmt: skip
    assert repr(spam.spec) == "<CollectionSpec std::unordered_set<double>>"
    eggs = field_type("std::unordered_map<int, std::string>")
    assert eggs.cxx == "std::unordered_map<std::int32_t,std::string>"
    assert eggs.item.cxx == "std::pair<std::int32_t,std::string>"
    assert [name for name, _ in eggs.item.members] == ["_0", "_1"]
    assert isinstance(eggs.spec.item, RecordSpec) and eggs.spec.keyed
    strange = field_type("std::unordered_multimap<std::string, std::vector<float>>")
    assert strange.cxx == "std::unordered_multimap<std::string,std::vector<float>>"
    assert [member.cxx for _, member in strange.item.members] == [
        "std::string", "std::vector<float>"]  # fmt: skip
    assert not field_type("std::vector<double>").collection
    with pytest.raises(UnsupportedFeatureError, match="RNTuple field of type"):
        field_type("std::map<int>")


def test_a_set_or_a_map_is_held_in_the_container_of_its_kinds() -> None:
    """An entry holds a set or a map in the C++ container itself, which cppstd has for
    every one of them but the unordered multimap and multiset: those keep their items in
    the ordered container of the same kinds, which iterates them the same way."""
    spam = field_type("std::unordered_set<double>").holder()
    assert type(spam).__name__ == "unordered_set<double>" and list(spam) == []
    eggs = field_type("std::unordered_map<int,std::string>").holder()
    eggs[2] = "two"
    assert eggs.items() == [(2, "two")]
    strange = field_type("std::unordered_multimap<std::string,std::vector<float>>").holder()
    assert type(strange).__name__ == "multimap<string,vector<float>>"
    assert field_type("std::multiset<int>").holder().__cpp_name__ == "multiset<int>"


def test_an_entry_of_a_set_or_a_map_is_filled_with_its_items() -> None:
    """C++ has no assignment of a list to a container either: an entry is filled the way
    a macro fills one, item by item, after clearing what the holder held."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["std::unordered_set<double>"]("spam")
    model.MakeField["std::unordered_map<int,std::string>"]("eggs")
    entry = model.GetDefaultEntry()
    entry["spam"] = [1.0, 3.0]
    entry["eggs"] = {2: "two"}
    assert list(entry["spam"]) == [1.0, 3.0]
    assert entry["eggs"].items() == [(2, "two")]
    entry["spam"] = [5.0]
    assert list(entry["spam"]) == [5.0]
    with pytest.raises(TypeError, match="so it holds the items of a list"):
        entry["spam"] = 1.5
    with pytest.raises(TypeError, match="so it holds the items of a list"):
        entry["eggs"] = "two"


def test_a_field_of_a_class_type_is_a_record_of_the_members_its_dictionary_lists() -> None:
    """ROOT reads the class's dictionary to lay a record out, and writes the field under
    the class's name; ``write.cxx`` of roottest's atlas-datavector asks for exactly this."""
    field = RFieldBase.Create("my_field", "AtlasLikeDataVector<CustomStruct>").Unwrap()
    assert field.GetTypeName() == "AtlasLikeDataVector<CustomStruct>"
    kind = field.kind()
    assert kind.record and kind.holder() == {}
    model = ROOT.RNTupleModel.Create()
    model.AddField(field)
    entry = model.GetDefaultEntry()
    entry["my_field"] = {}  # a record's value is its members', by name
    assert entry["my_field"] == {}
    with pytest.raises(TypeError, match="a dict of its members"):
        entry["my_field"] = 3
    declared = kind.spec
    assert declared.cxx == "AtlasLikeDataVector<CustomStruct>"


def test_a_record_is_declared_to_the_writer_as_the_fields_of_its_members() -> None:
    """ROOT lays a class out as a record of the members its dictionary lists, so the
    writer is told the class's name and each member's own declaration under it."""
    declared = field_type("TLorentzVector").spec
    assert repr(declared) == "<RecordSpec TLorentzVector of fP, fE>"
    assert [name for name, _ in declared.members] == ["fP", "fE"]
    assert repr(declared.members[0][1]) == "<RecordSpec TVector3 of fX, fY, fZ>"
    assert declared.members[1][1] == "double"


def test_a_record_holds_the_members_of_the_classes_inside_it() -> None:
    kind = field_type("TLorentzVector")
    assert kind.record and [name for name, _ in kind.members] == ["fP", "fE"]
    assert [member.cxx for _, member in kind.members] == ["TVector3", "double"]
    assert [name for name, _ in kind.members[0][1].members] == ["fX", "fY", "fZ"]
    assert kind.holder()["fE"].value == 0.0


def test_a_name_that_is_no_class_is_refused_rather_than_taken_for_a_record() -> None:
    """``flaot`` is a misspelt number: ROOT refuses a type no dictionary describes, and
    so does xrdroot here. A capitalised name is a class, and a class is a record - one
    with no members when nothing describes it."""
    with pytest.raises(UnsupportedFeatureError, match="is not supported"):
        field_type("flaot")
    assert field_type("Vector3").members == ()


def test_a_record_whose_dictionary_the_kit_cannot_read_has_no_members(monkeypatch) -> None:
    from xrdroot.pyroot.core.reflection import TClass

    def refuse(name: str) -> None:
        raise RuntimeError("a library the kit cannot translate")

    monkeypatch.setattr(TClass, "GetClass", staticmethod(refuse))
    assert field_type("TLorentzVector").members == ()


def test_a_record_that_holds_itself_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="holds a Node of itself"):
        field_type("Node", frozenset({"Node"}))


def test_a_token_names_a_field_in_its_models_schema_and_its_clones() -> None:
    """``GetToken(name)`` gives the field's place and the model's schema: an entry of the
    model or of a clone - as a writer's copy is - takes it, and one of another model refuses
    it, as ROOT does."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("a")
    pt = model.MakeField["float"]("pt")
    token = model.GetToken("pt")
    assert token == ROOT.RFieldToken(1, token.schema) and token != "pt"
    assert hash(token) == hash(ROOT.RFieldToken(1, token.schema)) and "RFieldToken 1" in repr(token)
    assert model.GetDefaultEntry().GetPtr(token) is pt
    assert model.GetDefaultEntry().GetToken("pt") == token
    clone = model.Clone()
    assert clone.GetToken("pt") == token and clone.GetDefaultEntry().GetToken("pt") == token
    assert clone.CreateEntry().GetPtr(token).value == 0.0
    with pytest.raises(KeyError, match="invalid field name: x"):
        model.GetToken("x")
    other = ROOT.RNTupleModel.Create()
    other.MakeField["float"]("pt")
    with pytest.raises(RuntimeError, match="invalid token for this entry"):
        other.CreateEntry().GetPtr(token)


def test_a_raw_pointer_entry_is_read_through_what_it_is_bound_to() -> None:
    """``BindRawPtr`` keeps the address a framework hands it - a cell, an element or a member
    of an object - and the fill reads what is there then."""
    from xrdroot.cppstd.cells import AttrRef, Cell, ItemRef
    from xrdroot.pyroot.ntuple.writing import _snapshot

    model = ROOT.RNTupleModel.CreateBare()
    for name in ("a", "b", "c"):
        model.MakeField["std::uint32_t"](name)
    entry = model.CreateRawPtrWriteEntry()

    class Holder:
        n = 5

    cell, items = Cell(3), [7, 8]
    entry.BindRawPtr(model.GetToken("a"), cell)
    entry.BindRawPtr("b", ItemRef(items, 1))
    entry.BindRawPtr(model.GetToken("c"), AttrRef(Holder(), "n"))
    cell.value = 4
    kind = field_type("std::uint32_t")
    assert [int(_snapshot(held, kind)) for held in entry.values().values()] == [4, 8, 5]
    with pytest.raises(KeyError, match="invalid field name"):
        entry.BindRawPtr("d", cell)


def test_a_vector_of_values_cppstd_cannot_hold_keeps_its_items_in_a_list() -> None:
    """A ``std::bitset`` is a value of its own, not an element type of a cppstd vector,
    so an entry's holder for a vector of them is a list that still answers what a macro
    asks of a vector: ``push_back``, ``emplace_back``, ``size`` and ``at``."""
    held = field_type("std::vector<std::bitset<3>>").holder()
    held.push_back(ROOT.std.bitset[3](5))
    held.emplace_back(ROOT.std.bitset[3](2))
    assert held.size() == 2
    assert [held.at(index).to_string() for index in range(2)] == ["101", "010"]


@pytest.mark.parametrize(
    ("cxx", "stored"),
    [
        # ROOT's own table, `RField.cxx` in 6.40: a type's default is the first encoding a
        # writer of it may use, so a float starts out split and a half-precision one does
        # not; `char` and `std::int8_t` are one field here, and so the one encoding.
        ("float", [[ROOT.ENTupleColumnType.kSplitReal32]]),
        ("double", [[ROOT.ENTupleColumnType.kSplitReal64]]),
        ("std::int32_t", [[ROOT.ENTupleColumnType.kSplitInt32]]),
        ("std::uint64_t", [[ROOT.ENTupleColumnType.kSplitUInt64]]),
        ("bool", [[ROOT.ENTupleColumnType.kBit]]),
        ("std::byte", [[ROOT.ENTupleColumnType.kByte]]),
        (
            "std::string",
            [[ROOT.ENTupleColumnType.kSplitIndex64, ROOT.ENTupleColumnType.kChar]],
        ),
        ("std::bitset<8>", [[ROOT.ENTupleColumnType.kBit]]),
        ("ROOT::RNTupleCardinality", [[ROOT.ENTupleColumnType.kSplitIndex64]]),
        # A cardinality carries the name of the count it holds, so its encodings are found
        # by the type's prefix and not by the bare name.
        ("ROOT::RNTupleCardinality<std::int32_t>", [[ROOT.ENTupleColumnType.kSplitIndex64]]),
        ("std::optional<float>", [[ROOT.ENTupleColumnType.kSplitIndex64]]),
        # A collection and a record keep no column of their own: ROOT's default of both is
        # the single empty representation a file's schema has under the field, not under it.
        # A collection writes the length of a value in one of the four index encodings: its
        # items are collected a field lower, and only a `std::vector<bool>` reads one more.
        ("std::vector<float>", [[ROOT.ENTupleColumnType.kSplitIndex64]]),
        ("std::vector<bool>", [[ROOT.ENTupleColumnType.kSplitIndex64]]),
        ("std::set<float>", [[ROOT.ENTupleColumnType.kSplitIndex64]]),
        ("std::array<float,3>", [[]]),
        ("CustomStruct", [[]]),
    ],
)
def test_a_field_is_stored_in_the_default_encoding_of_its_type(cxx, stored) -> None:
    """``RField<T>::GetColumnRepresentatives()`` before a program tells the field anything.

    ROOT answers the type's own first encoding rather than an empty list, which is what a
    macro compares a field it never configured against.
    """
    assert ROOT.RField("f", field_type(cxx)).GetColumnRepresentatives() == stored


def test_a_representative_a_field_cannot_be_stored_in_is_refused_in_roots_words() -> None:
    """``SetColumnRepresentatives`` takes only the encodings the field's type has.

    A float field is no bit, and ROOT says so with the one sentence a program catches;
    a representative it can take is kept from the type's own list of encodings.
    """
    real = ROOT.ENTupleColumnType
    field = ROOT.RField("f", field_type("float"))
    with pytest.raises(ROOT.RException, match="invalid column representative"):
        field.SetColumnRepresentatives([[real.kBit]])
    field.SetColumnRepresentatives([[real.kReal32]])
    assert field.GetColumnRepresentatives() == [[real.kReal32]]
    assert ROOT.RField("g", field_type("std::int32_t")).GetColumnRepresentatives() == [
        [real.kSplitInt32]
    ]


def test_a_half_precision_field_is_stored_in_the_half_encoding() -> None:
    """``SetHalfPrecision()`` is ``SetColumnRepresentatives({{kReal16}})`` in ROOT, and a
    program reading the field back sees the half column it asked for."""
    field = ROOT.RField["float"]("f")
    field.SetHalfPrecision()
    assert field.GetColumnRepresentatives() == [[ROOT.ENTupleColumnType.kReal16]]
    assert field.kind().spec is not None and "half" in repr(field.kind().spec)


@pytest.mark.parametrize(
    ("cxx", "traits"),
    [
        # ROOT's own table of traits, `RField.cxx`/`RFieldMeta.cxx`/
        # `RFieldSequenceContainer.cxx` in 6.40: a number is trivially made and freed and
        # mapped; a string is none of those; a collection is none of them however its items
        # are; a pair and a tuple narrow the trivial type by their members'; a variant
        # starts at its own tag, being freed trivially but never made trivially.
        ("float", RFieldBase.kTraitTrivialType | RFieldBase.kTraitMappable),
        ("bool", RFieldBase.kTraitTrivialType | RFieldBase.kTraitMappable),
        ("std::int32_t", RFieldBase.kTraitTrivialType | RFieldBase.kTraitMappable),
        ("std::string", 0),
        ("std::vector<float>", 0),
        ("std::vector<bool>", 0),
        ("ROOT::RVec<float>", 0),
        ("std::set<float>", 0),
        ("std::map<std::int32_t,float>", 0),
        ("std::pair<float,std::string>", 0),
        ("std::pair<float,std::int32_t>", RFieldBase.kTraitTrivialType),
        ("std::tuple<float,std::string>", 0),
        ("std::tuple<float,std::int32_t>", RFieldBase.kTraitTrivialType),
        (
            "std::tuple<float,std::variant<std::int32_t,float>>",
            RFieldBase.kTraitTriviallyDestructible,
        ),
        ("std::variant<float,std::string>", 0),
        ("std::variant<float,std::int32_t>", RFieldBase.kTraitTriviallyDestructible),
        ("std::array<float,3>", RFieldBase.kTraitTrivialType),
        ("std::array<std::string,3>", 0),
        ("std::atomic<std::int32_t>", RFieldBase.kTraitTrivialType),
        ("std::optional<float>", RFieldBase.kTraitTriviallyDestructible),
        ("std::bitset<3>", RFieldBase.kTraitTriviallyDestructible),
        ("std::unique_ptr<std::int32_t>", 0),
    ],
)
def test_a_field_reports_the_traits_roots_field_class_of_its_type_has(cxx, traits) -> None:
    """``GetTraits()``: what a writer may do with a value of the type without looking at it."""
    assert ROOT.RField("f", field_type(cxx)).GetTraits() == traits


def test_a_record_of_an_untyped_model_is_extensible_and_narrows_its_members() -> None:
    """An untyped record is ROOT's ``kRecordField``: trivially made and freed as far as its
    members allow, and extensible - a model updater may add a member to it."""
    items = [ROOT.RField("a", field_type("float")), ROOT.RField("b", field_type("std::string"))]
    record = ROOT.RRecordField("r", items)
    assert record.GetTraits() == RFieldBase.kTraitExtensible
    numbers = ROOT.RRecordField("n", [ROOT.RField("a", field_type("float"))])
    assert numbers.GetTraits() == RFieldBase.kTraitTrivialType | RFieldBase.kTraitExtensible


def test_a_class_field_carries_the_checksum_of_the_layout_its_dictionary_describes() -> None:
    """A class's record is ROOT's ``RClassField``: the file matches a value of it by the
    checksum of the layout the dictionary describes, which is the trait a reader asks for."""
    described = RFieldBase.Create("s", "CustomStruct").Unwrap()
    assert described.GetTraits() == RFieldBase.kTraitTypeChecksum
    assert ROOT.RRecordField("r", [ROOT.RField("a", field_type("float"))]).GetTraits() == (
        RFieldBase.kTraitTrivialType | RFieldBase.kTraitExtensible)  # fmt: skip


def test_a_vector_of_a_record_a_program_made_has_the_type_the_record_gives_it() -> None:
    """``RVectorField::CreateUntyped``: a record of fields alone has no type name, so the
    vector's own name has nothing between its brackets and its type is composed from the
    item field instead of read back from that name."""
    record = ROOT.RRecordField("_0", [ROOT.RField("a", field_type("float"))])
    field = ROOT.RVectorField.CreateUntyped("v", record)
    assert field.GetTypeName() == "std::vector<>"
    kind = field.kind()
    assert kind.cxx == "std::vector<>"
    assert [name for name, _ in kind.item.members] == ["a"]
    # The same field built from a name the item can spell is still read back from the name.
    assert ROOT.RVectorField("w", ROOT.RField("_0", field_type("float"))).kind().cxx == (
        "std::vector<float>")  # fmt: skip


def test_a_member_joins_an_untyped_record_of_a_bare_model_late() -> None:
    """ROOT's ``Internal::AddItemToRecord``: a model updater grows an untyped record by a
    member, which changes the record's C++ layout and so its size."""
    model = ROOT.RNTupleModel.CreateBare()
    record = ROOT.RRecordField("r", [ROOT.RField("pt", field_type("float"))])
    model.AddField(record)
    assert record.GetValueSize() == 4
    model._extend_record("r", ROOT.RField("vec", field_type("std::vector<float>")))
    assert [item.GetFieldName() for item in record.GetSubFields()] == ["pt", "vec"]
    assert record.GetOffsets() == [0, 8]


@pytest.mark.parametrize(
    ("built", "parent", "refusal"),
    [
        (
            "named",
            "r",
            "invalid attempt to late-model-extend an untyped record of a non-bare model",
        ),
        ("bare", "XYZ", "invalid field: XYZ"),
        (
            "bare",
            "pair",
            "invalid attempt to extend a field that is not an untyped record: pair",
        ),
        (
            "bare",
            "v._0",
            "invalid attempt to extend an untyped record that has a non-record parent: v._0",
        ),
    ],
)
def test_a_record_a_late_member_cannot_join_is_refused_in_roots_own_words(
    built: str, parent: str, refusal: str
) -> None:
    """ROOT's ``RNTupleModelChangeset::GetParentRecordField``, refusal for refusal and in
    its own order: the non-bare model first, then the field, then what the field is."""
    model = (
        ROOT.RNTupleModel.Create() if built == "named" else ROOT.RNTupleModel.CreateBare()
    )
    model.AddField(ROOT.RField("pt", field_type("float")))
    model.AddField(ROOT.RRecordField("r", []))
    if built == "bare":
        model.AddField(
            ROOT.RPairField(
                "pair",
                [
                    ROOT.RField("_0", field_type("float")),
                    ROOT.RField("_1", field_type("float")),
                ],
            )
        )
        model.AddField(ROOT.RVectorField.CreateUntyped("v", ROOT.RRecordField("_0", [])))
    with pytest.raises(ROOT.RException, match=refusal):
        model._extend_record(parent, ROOT.RField("E", field_type("float")))


def test_a_member_already_in_a_record_is_refused_by_its_name() -> None:
    """``RRecordField::AddItem``: a record of fields has no class name to tell two members
    of one name apart, so the second is refused rather than shadowing the first."""
    model = ROOT.RNTupleModel.CreateBare()
    model.AddField(ROOT.RRecordField("r", [ROOT.RField("pt", field_type("float"))]))
    with pytest.raises(ROOT.RException, match="duplicate field name: pt"):
        model._extend_record("r", ROOT.RField("pt", field_type("double")))


def test_a_field_of_a_class_answers_the_checksum_its_dictionary_gives_the_class() -> None:
    """``RFieldBase::GetTypeChecksum()``: the checksum a file matches a class's layout by.

    A field of a number or of a container has no class behind it and answers zero; a class
    the dictionary describes - made as a record or kept as a streamer - answers its class's
    checksum, and claims the trait that says so."""

    def checksum(cxx: str) -> int:
        return int(ROOT.TClass.GetClass(cxx).GetCheckSum())

    numbers = RFieldBase.Create("f0", "std::vector<int>").Unwrap()
    assert numbers.GetTraits() & RFieldBase.kTraitTypeChecksum == 0
    assert numbers.GetTypeChecksum() == 0
    described = RFieldBase.Create("f1", "CustomStruct").Unwrap()
    assert described.GetTraits() & RFieldBase.kTraitTypeChecksum
    assert described.GetTypeChecksum() == checksum("CustomStruct")
    streamed = ROOT.RStreamerField("f2", "TRotation")
    assert streamed.GetTraits() & RFieldBase.kTraitTypeChecksum
    assert streamed.GetTypeChecksum() == checksum("TRotation")
    base = RFieldBase.Create("f3", "TObject").Unwrap()
    assert base.GetTraits() & RFieldBase.kTraitTypeChecksum
    assert base.GetTypeChecksum() == checksum("TObject")


def test_a_collection_of_a_record_a_program_made_answers_the_calls_a_vector_takes() -> None:
    """The value an entry holds for a collection whose item field has no type name has to
    answer what a macro asks of ``std::vector<MyStruct>``: ``ntuple_show.Collections``
    pushes two records in that way before it fills."""
    members = [ROOT.RField("myShort", field_type("short")),
               ROOT.RField("myFloat", field_type("float"))]
    record = ROOT.RRecordField("_0", members)
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RVectorField.CreateUntyped("myCollection", record))
    model.Freeze()
    held = model.GetDefaultEntry().GetPtr("myCollection")
    held.emplace_back({"myShort": 1, "myFloat": 10.0})
    held.push_back({"myShort": 2, "myFloat": 20.0})
    assert held.size() == 2 and held.at(0)["myShort"] == 1 and len(held) == 2


def test_a_simple_field_is_one_plain_value_whose_column_its_class_names() -> None:
    """``ROOT::RSimpleField<T>`` is what a program derives its own field from: ``class
    RFieldTestIndexColumn : public RSimpleField<RColumnIndex>`` says how its column is
    stored - ``ntuple_packing``'s index columns are - and the base makes the field of the
    value, its size, its alignment and the trivial type C++ gives it."""
    made = RSimpleField["ROOT::Internal::RColumnIndex"]

    class RFieldTestIndexColumn(made):
        def __init__(self, name):
            made.__init__(self, name, "ROOT::Internal::RColumnIndex")

        def GetColumnRepresentations(self):
            return RFieldBase.RColumnRepresentations(
                [[ROOT.ENTupleColumnType.kSplitIndex64],
                 [ROOT.ENTupleColumnType.kSplitIndex32]],
                [],
            )

    field = RFieldTestIndexColumn("index32")
    assert field.GetFieldName() == "index32"
    assert field.GetTypeName() == "ROOT::Internal::RColumnIndex"
    assert field.GetTraits() == RFieldBase.kTraitTrivialType
    assert field.GetColumnRepresentatives() == [[ROOT.ENTupleColumnType.kSplitIndex64]]
    field.SetColumnRepresentatives([[ROOT.ENTupleColumnType.kSplitIndex32]])
    assert field.GetColumnRepresentatives() == [[ROOT.ENTupleColumnType.kSplitIndex32]]
    cloned = field.Clone("index64")
    assert cloned.GetFieldName() == "index64"
    assert cloned.GetTypeName() == field.GetTypeName()


def test_a_simple_field_made_by_its_class_names_the_type_its_argument_gives() -> None:
    """``RSimpleField['ROOT::Internal::RColumnSwitch'](name)`` is a field of that type, the
    template argument being the spelling the derived class would otherwise pass."""
    field = RSimpleField["ROOT::Internal::RColumnSwitch"]("switch")
    assert field.GetTypeName() == "ROOT::Internal::RColumnSwitch"
    assert field.kind().record


def test_a_field_class_deriving_from_the_base_itself_keeps_the_name_its_class_declared() -> None:
    """``ntuple_evolution_type``'s ``RNewStringField`` derives from ``ROOT::RFieldBase``
    itself, not from ``RField<T>``: it constructs its value and answers its size, and the
    base keeps the name and the type name a file records - the declared spelling, which the
    type's own normalisation is not - and asks the class for the versions."""
    from xrdroot.errors import UnsupportedFeatureError

    class RNewStringField(ROOT.RFieldBase):
        def __init__(self, name):
            ROOT.RFieldBase.__init__(
                self, name, "std::fancy_string", ROOT.ENTupleStructure.kPlain, False
            )

        def CloneImpl(self, new_name):
            return RNewStringField(new_name)

        def GetFieldVersion(self):
            return 137

        def GetTypeVersion(self):
            return 138

    field = RNewStringField("f1")
    assert field.GetFieldName() == "f1"
    assert field.GetQualifiedFieldName() == "f1"
    assert field.GetTypeName() == "std::fancy_string"
    assert field.GetFieldVersion() == 137 and field.GetTypeVersion() == 138
    assert field.Clone("f2").GetTypeName() == "std::fancy_string"
    with pytest.raises(UnsupportedFeatureError, match="makes no copy of itself"):
        RFieldBase("f3", "std::string").Clone("f4")
