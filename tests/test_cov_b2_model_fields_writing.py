"""Coverage tests for RNTuple fields, model and writing edge paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot.cppstd.cells import AttrRef, Cell
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core import reflection
from xrdroot.pyroot.ntuple import fields as nfields
from xrdroot.pyroot.ntuple import model as nmodel
from xrdroot.pyroot.ntuple import writing as nwriting
from xrdroot.pyroot.ntuple.descriptor import ENTupleStructure
from xrdroot.pyroot.ntuple.fields import (
    BadTemplateArgument,
    FieldType,
    field_type,
    needs_meta_name_as_alias,
    normalised_name,
)
from xrdroot.pyroot.ntuple.model import (
    ENTupleColumnType,
    RArrayAsRVecField,
    RArrayField,
    RBulkValues,
    RError,
    RException,
    RField,
    RFieldBase,
    RFieldRepresentationModifier,
    RFieldZero,
    RMapField,
    RNTupleModel,
    RPairField,
    RRecordField,
    RResult,
    RRVecField,
    RSetField,
    RStreamerField,
    RVariantField,
    _atomic_child,
    _bulk_store,
    _BulkState,
    _dictionary_knows,
    _entry_of_element,
    _holder,
    _member_holder,
    _member_kind,
    _member_value,
    _named_member,
    _TypeNames,
    _under_collection,
)
from xrdroot.pyroot.ntuple.reading import RNTupleReader
from xrdroot.pyroot.ntuple.writing import (
    RNTupleParallelWriter,
    RNTupleWriteOptions,
    RNTupleWriter,
    RPagePersistentSink,
    RPageSinkFile,
    _items,
    _selected_value,
)
from xrdroot.pyroot.stl import std, string


class _RecordingVisitor:
    """Minimal field visitor that records whichever Visit*Field method was called."""

    def __init__(self) -> None:
        self.visited: list[str] = []

    def __getattr__(self, name: str) -> Any:
        if name.startswith("Visit"):
            return lambda _field: self.visited.append(name)
        raise AttributeError(name)


class _DummyColumn:
    """Minimal principal column stub reporting a fixed first element index."""

    def __init__(self, first: int) -> None:
        self._first = first

    def GetFirstElementIndex(self) -> int:
        return self._first


class _FakeSealedPage:
    """Minimal sealed page stand-in for exercising page-sink error and write paths."""

    def __init__(self, buf: Any, n_elements: int = 1, has_checksum: bool = False) -> None:
        self._buf = buf
        self._n_elements = n_elements
        self._has_checksum = has_checksum

    def GetBuffer(self) -> Any:
        return self._buf

    def GetBufferSize(self) -> int:
        return 0 if self._buf is None else len(self._buf)

    def GetNElements(self) -> int:
        return self._n_elements

    def GetHasChecksum(self) -> bool:
        return self._has_checksum


class _FakeView:
    """Minimal bulk view backed by a plain Python sequence."""

    def __init__(self, items: list[Any], kind: FieldType | None = None) -> None:
        self._items = items
        self._kind = kind

    def value_at(self, index: int) -> Any:
        return self._items[index]


class _FakeVariant:
    """Minimal variant holder with a configurable alternative index."""

    def __init__(self, idx: int) -> None:
        self._idx = idx
        self.held = 0

    def valueless_by_exception(self) -> bool:
        return False

    def index(self) -> int:
        return self._idx


class _BareBaseField(RFieldBase):
    """Concrete RFieldBase subclass exercising base defaults directly."""

    def __init__(self, name: str = "x", structure: int = 0) -> None:
        self._name = name
        self._type = field_type("int")
        self._description = ""
        self._on_disk = 0
        self._structure = structure
        self._parent_obj: Any = None

    def GetFieldName(self) -> str:
        return self._name

    def GetQualifiedFieldName(self) -> str:
        return self._name

    def GetParent(self) -> Any:
        return self._parent_obj if self._parent_obj is not None else super().GetParent()

    def GetNRepetitions(self) -> int:
        return 2


# ---------------------------------------------------------------------------
# fields.py coverage
# ---------------------------------------------------------------------------


def test_valueless_variant_value_produces_valueless_holder() -> None:
    kind = field_type("std::variant<int,float>")
    held = kind.value(None)
    assert held.valueless_by_exception()


def test_class_object_and_resolved_type_handle_resolver_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pyroot import stl

    def _boom(_name: str) -> Any:
        raise RuntimeError("resolver failed")

    monkeypatch.setattr(stl, "_resolve_root_type", _boom)
    assert nfields._class_object("BrokenClass") is None
    assert nfields._resolved_type("BrokenElem") == "BrokenElem"


def test_field_layouts_cover_variant_optional_bitset_and_string() -> None:
    assert field_type("std::variant<int,double>").value_size >= 12
    assert field_type("std::optional<int>").value_size >= 8
    empty_opt = FieldType("std::optional<void>", None, False)
    assert empty_opt.value_size >= 1
    assert field_type("std::bitset<70>").value_size == 16
    assert field_type("std::string").value_size > 0


def test_atomic_field_spec_falls_back_to_leaf_when_unwrapped() -> None:
    atomic = FieldType("std::atomic<std::int32_t>", np.dtype("int32"), False)
    atomic.leaf = field_type("int")
    assert atomic.spec.cxx == "std::atomic<std::int32_t>"


def test_array_items_holder_validates_length_and_bounds() -> None:
    holder = field_type("std::array<std::string,2>").holder()
    holder.value = ["one", "two"]
    assert holder.at(0) == "one"
    with pytest.raises(ValueError, match="std::array"):
        holder.value = ["only_one"]
    with pytest.raises(IndexError, match="array::at"):
        holder.at(5)


def test_class_members_skips_uninstantiated_template_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _RawTpl:
        _cxx_layout_ = ("RawTpl", [], [("val", "T", "", "")])

    monkeypatch.setattr(nfields, "_class_object", lambda _cxx: _RawTpl)
    monkeypatch.setattr(nfields, "template_defaults", lambda _key: (["T"], [None]))
    assert nfields._class_members("RawTpl<int>") == ([], [])
    assert nfields._parameters("RawTpl<int>") == frozenset({"T"})


def test_rfield_ptr_assigned_stores_and_returns_value() -> None:
    model = RNTupleModel.Create()
    ptr = model.MakeField["int"]("x")
    assert ptr.assigned(77) == 77
    assert ptr.value == 77


def test_needs_meta_name_as_alias_handles_std_and_user_templates() -> None:
    out = Cell("", "std::string")
    assert needs_meta_name_as_alias("::std::map<Long64_t, MyClass<Long64_t>>::Inner", out)
    assert "MyClass<Long64_t>" in out.value
    assert not needs_meta_name_as_alias("std::vector<Long64_t>", out)
    assert out.value == "std::vector<std::int64_t>"
    assert not needs_meta_name_as_alias("Broken<int", None)
    assert nfields._meta_name("Broken<int", True) == "Broken<int"


def test_normalised_name_fills_and_checks_template_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _defaults(key: str) -> tuple[list[str], list[str | None]] | None:
        if key == "DefTpl":
            return (["T", "U"], [None, "double"])
        if key == "ReqTpl":
            return (["T", "U"], [None, None])
        return None

    monkeypatch.setattr(nfields, "template_defaults", _defaults)
    assert normalised_name("DefTpl<int>") == "DefTpl<std::int32_t,double>"
    assert normalised_name("DefTpl<int,float,short>") == "DefTpl<std::int32_t,float,std::int16_t>"
    assert normalised_name("ReqTpl<int>") == "ReqTpl"


def test_normalised_name_strips_keywords_cv_qualifiers_and_integers() -> None:
    assert normalised_name("class int") == "std::int32_t"
    assert normalised_name("struct Foo[bar]") == "Foo[bar]"
    assert normalised_name("MyClass<const volatile int>") == "MyClass<const volatile std::int32_t>"
    assert normalised_name("MyClass<int const>") == "MyClass<const std::int32_t>"
    assert normalised_name("MyClass<18446744073709551615u>") == "MyClass<18446744073709551615u>"
    assert normalised_name("ROOT::RVecU") == "ROOT::VecOps::RVec<std::uint32_t>"
    assert nfields._template("std::vector<int>") == ("std::vector", "int")
    assert nfields._template("plain") == ("plain", None)


def test_integer_template_arguments_reject_malformed_and_negative_unsigned() -> None:
    with pytest.raises(BadTemplateArgument, match="not an integer"):
        normalised_name("IntegerTemplates<0x>")
    with pytest.raises(BadTemplateArgument, match="negative"):
        normalised_name("IntegerTemplates<-1u>")


def test_resolve_stops_after_four_chained_typedefs(monkeypatch: pytest.MonkeyPatch) -> None:
    chain = {"T0": "T1", "T1": "T2", "T2": "T3", "T3": "T4", "T4": "T5"}
    monkeypatch.setattr(reflection, "TYPEDEFS", chain)
    assert nfields._resolve("T0", True) == "T4"


# ---------------------------------------------------------------------------
# model.py coverage
# ---------------------------------------------------------------------------


def test_enum_class_call_and_error_result_formatting() -> None:
    assert ENTupleColumnType() == 0
    assert ENTupleColumnType(3) == 3
    err = RError("something went wrong")
    assert str(err) == "something went wrong"
    assert "something went wrong" in repr(err)
    bad = RResult(error=err)
    with pytest.raises(RException) as raised:
        bad.Inspect()
    assert raised.value.what().startswith("something went wrong")
    assert "RError" in repr(bad)


def test_bulk_values_entry_lookup_mask_reuse_store_and_pointer_comparison() -> None:
    view = _FakeView([10, 20, 30], field_type("int"))
    state = _BulkState(view, all_set=False, first_entries=None)
    bulk = RBulkValues(state)
    ptr = bulk.ReadBulk(0, [True, False], 2)
    assert ptr == 10
    assert ptr != 99
    # Re-read overlapping range so index 0 is already masked as read.
    bulk.ReadBulk(0, [True, True], 2)
    assert state.values[1] == 20
    # Store into a dict buffer that initially raises KeyError.
    sparse: dict[int, Any] = {}
    _bulk_store(sparse, 0, 123)
    assert sparse[0] == 123


def test_bulk_values_handles_none_adopted_buffer_and_empty_reread() -> None:
    view = _FakeView([1, 2], field_type("int"))
    bulk = RBulkValues(_BulkState(view, all_set=False, first_entries=[0]))
    bulk.AdoptBuffer(None, 4)
    bulk.ReadBulk(0, [False, False], 2)
    bulk.ReadBulk(0, [], 0)


def test_column_representation_selection_and_deserialization_types() -> None:
    rep = RFieldBase.ColumnRepresentation_t([ENTupleColumnType.kReal32])
    sel = RFieldBase.RColumnRepresentations.Selection_t(rep)
    assert len(sel) == 1
    reps = RFieldBase.RColumnRepresentations()
    assert len(reps.GetDeserializationTypes()) == 1


def test_rfieldbase_defaults_and_metadata_accessors() -> None:
    base = _BareBaseField("x", structure=ENTupleStructure.kPlain)
    assert base.kind().cxx == "std::int32_t"
    assert base.GetFieldVersion() == 0
    assert base.GetTypeVersion() == 0
    base.SetDescription("desc")
    assert base.GetDescription() == "desc"
    base.SetOnDiskId(9)
    assert base.GetOnDiskId() == 9
    assert base.GetParent() is None
    assert base.GetStructure() == ENTupleStructure.kPlain


def test_rfieldbase_principal_column_and_first_entry() -> None:
    base = _BareBaseField("x", structure=ENTupleStructure.kPlain)
    assert base.fPrincipalColumn is None
    assert base.GetFirstEntry() == 0

    col = _DummyColumn(10)
    base._principals = {"x": col}
    assert base.fPrincipalColumn is col
    assert base.GetFirstEntry() == 5

    base._principal = _DummyColumn(4)
    assert base.GetFirstEntry() == 2

    parent_col = _BareBaseField("coll", structure=ENTupleStructure.kCollection)
    base._parent_obj = parent_col
    assert _entry_of_element(base, 12) == 0


def test_rfieldbase_visitor_schema_iterator_and_create_error() -> None:
    base = _BareBaseField("x")
    visitor = _RecordingVisitor()
    base.AcceptVisitor(visitor)
    assert visitor.visited == ["VisitField"]
    assert list(base.fSubfields) == []
    assert _TypeNames()["int"]() == "std::int32_t"

    pair_field = RField("p", "std::pair<int,float>")
    it = pair_field.cbegin()
    end = pair_field.cend()
    assert it.value.GetFieldName() == "_0"
    assert (it + 2) == end
    assert (it == "not-an-iterator") is False
    assert isinstance(hash(it), int)
    assert "RConstSchemaIterator" in repr(it)

    with pytest.raises(ValueError, match="invalid type name"):
        RFieldBase.Create("bad", "IntegerTemplates<-1u,0u>")


def test_rfield_cardinality_representations_double32_streamer_and_atomic_child() -> None:
    card = RField("n", "std::uint64_t")
    card._cardinality = True
    assert card.GetTypeName() == "ROOT::RNTupleCardinality<std::uint64_t>"

    flt = RField("f", "float")
    with pytest.raises(ValueError, match="no column representatives"):
        flt.SetPrimaryColumnRepresentation(0)
    flt.SetColumnRepresentatives([[ENTupleColumnType.kReal32]])
    assert flt._column_reps == [[ENTupleColumnType.kReal32]]
    assert flt.GetPrimaryColumnRepresentation() == 0
    with pytest.raises(ValueError, match="invalid representation index"):
        flt.SetPrimaryColumnRepresentation(5)

    dbl = RField("d", "double")
    dbl.SetDouble32()
    assert dbl.GetTypeAlias() == "Double32_t"
    with pytest.raises(UnsupportedFeatureError, match="SetDouble32"):
        flt.SetDouble32()

    streamed = RStreamerField("s", "CustomClass")
    assert streamed.GetStructure() == ENTupleStructure.kStreamer

    atomic = FieldType("std::atomic<std::int32_t>", np.dtype("int32"), False)
    atomic.leaf = field_type("int")
    assert _atomic_child(atomic)[0][0] == "_0"


def test_rfield_accept_visitor_dispatches_all_field_kinds() -> None:
    types = [
        "std::variant<int,float>",
        "std::atomic<int>",
        "ROOT::RNTupleCardinality<std::uint64_t>",
        "std::optional<int>",
        "std::bitset<8>",
        "std::string",
        "std::vector<bool>",
        "std::vector<int>",
        "std::pair<int,float>",
        "int",
        "std::set<int>",
    ]
    visitor = _RecordingVisitor()
    for idx, cxx in enumerate(types):
        RField(f"f{idx}", cxx).AcceptVisitor(visitor)
    assert visitor.visited == [
        "VisitVariantField",
        "VisitAtomicField",
        "VisitCardinalityField",
        "VisitNullableField",
        "VisitBitsetField",
        "VisitStringField",
        "VisitVectorBoolField",
        "VisitVectorField",
        "VisitRecordField",
        "VisitInt32Field",
        "VisitField",
    ]


def test_member_helpers_cover_mapping_product_and_missing_member() -> None:
    pair_kind = field_type("std::pair<int,float>")
    assert _member_kind(pair_kind, "_1").cxx == "float"
    with pytest.raises(KeyError, match="no such member"):
        _member_kind(pair_kind, "missing")
    assert _member_value({"_0": 5}, "_0", pair_kind) == 5
    assert _member_value((5, 2.5), "_1", pair_kind) == 2.5
    assert _member_holder({"_0": 5}, "_0", pair_kind) == 5


def test_rentry_begin_and_registered_subfield_binding() -> None:
    empty_entry = RNTupleModel.Create().CreateEntry()
    with pytest.raises(RException, match="no field"):
        empty_entry.begin()

    model = RNTupleModel.Create()
    model.MakeField["std::pair<int,float>"]("p")
    model.RegisterSubfield("p._0")
    assert "p._0" in model.GetRegisteredSubfieldNames()

    entry = model.CreateEntry()
    assert entry.begin().GetField().GetFieldName() == "p"

    class _Holder:
        val = 1

    entry.BindRawPtr("p._0", AttrRef(_Holder(), "val"))
    cell = Cell(42, "int")
    entry.BindRawPtr("p._0", cell)
    assert entry._held("p._0") is cell

    model.Freeze()
    bare = model.CreateBareEntry()
    assert bare._held("p._0") is None


def test_model_projections_warnings_errors_and_dictionary_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = RNTupleModel.Create()
    model.MakeField["double"]("x")
    model.MakeField["std::vector<std::vector<int>>"]("vv")
    model.MakeField["std::array<int,3>"]("arr")

    proj = RField("px", "double")
    proj.SetDouble32()
    model.AddProjectedField(proj, lambda _name: "x")
    assert "px" in repr(model._projected["px"])
    assert model.GetField("px").GetFieldName() == "px"

    with pytest.raises(RException, match="null field"):
        model.AddProjectedField(None, lambda _name: "x")
    with pytest.raises(ValueError, match="already exists"):
        model.AddProjectedField(RField("x", "double"), lambda _name: "x")
    with pytest.raises(RException, match="projection of itself"):
        model.AddProjectedField(RField("selfp", "double"), lambda _name: "selfp")
    with pytest.raises(RException, match="already projected"):
        model.AddProjectedField(RField("p2", "double"), lambda _name: "px")
    with pytest.raises(RException, match="no such field"):
        model.AddProjectedField(RField("p3", "double"), lambda _name: "missing")
    assert _under_collection(model, "missing.leaf") == ""

    from xrdroot.pyroot.core.reflection import TClass

    assert isinstance(_dictionary_knows("int"), bool)

    def _boom(_name: str) -> Any:
        raise RuntimeError("dict boom")

    monkeypatch.setattr(TClass, "GetClass", _boom)
    assert _dictionary_knows("Anything") is False


def test_model_projection_structural_and_kind_refusals() -> None:
    model = RNTupleModel.Create()
    model.MakeField["int"]("i")
    model.MakeField["std::vector<std::vector<int>>"]("vv")
    model.MakeField["std::array<int,3>"]("arr")

    with pytest.raises(RException, match="structural mismatch"):
        model.AddProjectedField(
            RField("v", "std::vector<int>"),
            lambda n: "i" if n == "v" else "i._0",
        )
    with pytest.raises(RException, match="cannot project"):
        model.AddProjectedField(RField("var", "std::variant<int,float>"), lambda _n: "i")
    with pytest.raises(RException, match="collection of collections"):
        model.AddProjectedField(
            RField("pv", "std::vector<int>"),
            lambda n: "vv._0" if n == "pv" else "vv._0._0",
        )
    with pytest.raises(RException, match="fixed-size array"):
        model.AddProjectedField(RField("pa", "int"), lambda _n: "arr._0")


def test_model_nested_records_named_member_holder_and_register_refusals() -> None:
    inner = RRecordField("inner", [RField("leaf", "int")])
    mid = RRecordField("mid", [inner])
    outer = RRecordField("outer", [RField("first", "int"), mid])
    assert _named_member(outer, "mid.inner.leaf").GetFieldName() == "leaf"
    assert _named_member(outer, "mid.missing") is None
    assert _holder([outer], inner) is mid

    bare = RNTupleModel.CreateBare()
    bare.AddField(outer)
    bare._extend_record("outer.mid.inner", RField("extra", "float"))
    assert len(inner.GetMutableSubfields()) == 2
    assert inner.GetAlignment() >= 4

    model = RNTupleModel.Create()
    model.MakeField["std::vector<int>"]("v")
    model.MakeField["std::vector<std::pair<int,float>>"]("vp")
    with pytest.raises(RException, match="no field name"):
        model.RegisterSubfield("")
    with pytest.raises(RException, match="could not find"):
        model.RegisterSubfield("no_such.x")
    with pytest.raises(RException, match="not a record member"):
        model.RegisterSubfield("v._0")
    with pytest.raises(RException, match="not supported"):
        model.RegisterSubfield("vp._0._0")


def test_model_expiration_lifecycle_refuses_mutating_and_entry_operations() -> None:
    model = RNTupleModel.Create()
    model.MakeField["int"]("x")
    with pytest.raises(RException, match="unfrozen"):
        model.Expire()
    model.Freeze()
    model.Expire()
    model.Expire()
    assert model.IsExpired()
    with pytest.raises(RException, match="expired"):
        model.MakeField["int"]("y")
    with pytest.raises(RException, match="expired"):
        model.CreateEntry()
    with pytest.raises(RException, match="expired"):
        model.Unfreeze()
    with pytest.raises(RException, match="expired"):
        model.Freeze()
    with pytest.raises(RException, match="expired"):
        model._handed_over()


def test_model_refuses_create_entry_during_active_update() -> None:
    model = RNTupleModel.Create()
    model.MakeField["int"]("x")
    model._updating = True
    with pytest.raises(RException, match="RNTupleModelUpdater"):
        model.CreateEntry()


def test_field_zero_covers_accessors_iteration_and_visitor() -> None:
    zero = RFieldZero()
    zero.Attach(RField("a", "int"))
    assert len(zero.GetMutableSubfields()) == 1
    assert len(zero.GetConstSubfields()) == 1
    assert zero.GetField("a").GetFieldName() == "a"
    with pytest.raises(KeyError, match="invalid field name"):
        zero.GetField("missing")
    assert [f.GetFieldName() for f in zero] == ["a"]
    visitor = _RecordingVisitor()
    zero.AcceptVisitor(visitor)
    assert visitor.visited == ["VisitFieldZero"]


def test_rvec_and_array_derived_fields_cover_accessors_and_sizes() -> None:
    rvec = RRVecField("rv", RField("_0", "int"))
    assert rvec.kind().cxx == "ROOT::VecOps::RVec<std::int32_t>"
    assert len(rvec.GetSubFields()) == 1
    assert len(rvec.GetConstSubfields()) == 1
    assert len(rvec.GetMutableSubfields()) == 1
    assert rvec.GetValueSize() > 0
    assert rvec.GetAlignment() > 0

    untyped_rvec = RRVecField("urv", RRecordField("_0", [RField("k", "int")]))
    assert untyped_rvec.kind().item is not None

    arr = RArrayField("ar", RField("_0", "int"), 3)
    assert arr.GetTypeName() == "std::array<std::int32_t,3>"
    assert arr.kind().array_size == 3


def test_array_as_rvec_set_map_variant_and_representation_modifier() -> None:
    a2v = RArrayAsRVecField("av", RField("_0", "float"), 4)
    assert (a2v.GetFieldName(), a2v.GetTypeName(), a2v.GetArrayLength()) == (
        "av",
        "ROOT::VecOps::RVec<float>",
        4,
    )
    assert a2v.kind().vector and len(a2v._child_fields()) == 1
    assert a2v._visitor_method() == "VisitArrayAsRVecField"

    sfield = RSetField("s", RSetField.ESetType.kSet, RField("_0", "int"))
    assert sfield.GetTypeName() == "std::set<std::int32_t>"

    pair = RPairField("_0", [RField("_0", "int"), RField("_1", "float")])
    mfield = RMapField("m", RMapField.EMapType.kMap, pair)
    assert mfield.GetTypeName() == "std::map<std::int32_t,float>"

    var = RVariantField("v", [RField("_0", "int"), RField("_1", "float")])
    cloned = var.Clone("v2")
    assert len(var._item_fields()) == 2 and cloned.GetFieldName() == "v2"

    with pytest.raises(ValueError, match="RNTuple"):
        RFieldRepresentationModifier.SetPrimaryColumnRepresentation("not-a-field", 0)


# ---------------------------------------------------------------------------
# writing.py coverage
# ---------------------------------------------------------------------------


def test_write_options_and_snapshot_helpers_cover_variant_map_and_string() -> None:
    opts = RNTupleWriteOptions()
    opts.SetMaxKeySize(4096)
    assert opts.GetMaxKeySize() == 4096
    opts.SetMaxUnzippedClusterSize(20 * opts.GetApproxZippedClusterSize())
    assert opts.GetMaxUnzippedClusterSize() == 20 * opts.GetApproxZippedClusterSize()

    vkind = field_type("std::variant<int,float>")
    with pytest.raises(ValueError, match="Invalid alternative"):
        _selected_value(_FakeVariant(9), vkind)

    vopt_kind = field_type("std::vector<std::optional<int>>")
    assert _items([1, None], vopt_kind) == [1, None]

    mp = std.map["std::string", "int"]()
    mp[string("k")] = 7
    assert _items(mp, None) == [("k", 7)]


def test_writer_refuses_emulated_fields_and_invalid_column_reps(tmp_path: Path) -> None:
    from xrdroot.writer import create

    emulated_model = RNTupleModel.Create()
    emulated_kind = FieldType("EmulatedThing", None, False, emulated=True)
    emulated_model.AddField(RField("e", emulated_kind))
    with create(str(tmp_path / "emul.root")) as out:
        with pytest.raises(RException, match="emulated fields"):
            RNTupleWriter.Append(emulated_model, "nt", out)

    rep_model = RNTupleModel.Create()
    rep_model.MakeField["float"]("f")
    rep_model.GetMutableField("f")._column_reps = [[9999]]
    with create(str(tmp_path / "badrep.root")) as out:
        with pytest.raises(UnsupportedFeatureError, match="column type 9999"):
            RNTupleWriter.Append(rep_model, "nt", out)


def test_writer_updater_projection_attributes_and_post_commit_guards(tmp_path: Path) -> None:
    path = tmp_path / "guards.root"
    model = RNTupleModel.Create()
    x = model.MakeField["int"]("x")
    writer = RNTupleWriter.Recreate(model, "nt", str(path))
    try:
        x.value = 1
        writer.Fill()
        updater = writer.CreateModelUpdater()
        updater.BeginUpdate()
        with pytest.raises(RException, match="being extended"):
            writer.Fill()
        updater.AddProjectedField(RField("px", "int"), lambda _n: "x")
        updater.CommitUpdate()

        attr_m = RNTupleModel.Create()
        attr_m.MakeField["int"]("a")
        with pytest.raises(RException, match="reserved"):
            writer.CreateAttributeSet(attr_m, "__internal")
        with pytest.raises(RException, match="empty name"):
            writer.CreateAttributeSet(attr_m, "")
        set1 = writer.CreateAttributeSet(attr_m, "first")
        set2 = writer.CreateAttributeSet(attr_m, "second")
        writer.CloseAttributeSet(set1)
        writer.CloseAttributeSet(set2)

        writer.CommitDataset()
        writer.CommitDataset()
        writer.FlushCluster()
        assert writer.GetLastCommitted() == 1
        assert writer.GetLastCommittedClusterGroup() >= 1
        with pytest.raises(RException, match="committed"):
            writer.Fill()
        with pytest.raises(RException, match="committed"):
            writer._fill_bulk({"x": [2]}, 1)
    finally:
        writer.reset()


def test_writer_fill_without_entry_on_bare_model_calls_default_entry(tmp_path: Path) -> None:
    model = RNTupleModel.CreateBare()
    model.MakeField["int"]("x")
    writer = RNTupleWriter.Recreate(model, "nt", str(tmp_path / "bare.root"))
    try:
        with pytest.raises(RException):
            writer.Fill()
    finally:
        writer.reset()


def test_page_sinks_and_parallel_writer_destruct(tmp_path: Path) -> None:
    uninit = RPageSinkFile("nt", str(tmp_path / "uninit.root"))
    with pytest.raises(RException, match="Initialise"):
        uninit.CommitCluster(1)

    psink = RPagePersistentSink.Create("nt", str(tmp_path / "psink.root"), RNTupleWriteOptions())
    psink.CommitDataset()
    with pytest.raises(RException, match="Initialise"):
        psink.CommitCluster(1)

    model = RNTupleModel.Create()
    model.MakeField["int"]("x")
    psink.Init(model)
    with pytest.raises(RException, match="already initialised"):
        psink.Init(model)
    with pytest.raises(RException, match="holds no bytes"):
        psink.CommitSealedPage(0, _FakeSealedPage(None))

    psink.CommitSealedPage(0, _FakeSealedPage(np.array([1, 2, 3, 4], dtype=np.int32).tobytes(), 4))
    psink.CommitCluster(4)
    psink.CommitClusterGroup()
    psink.CommitDataset()
    psink.CommitDataset()

    # Verify the written file can be opened and closed cleanly.
    reader = RNTupleReader.Open("nt", str(tmp_path / "psink.root"))
    try:
        assert reader.GetNEntries() == 4
    finally:
        reader.reset()

    pmodel = RNTupleModel.Create()
    pmodel.MakeField["int"]("v")
    pw = RNTupleParallelWriter.Recreate(pmodel, "nt", str(tmp_path / "par.root"))
    ctx = pw.CreateFillContext()
    entry = ctx.CreateEntry()
    entry.GetPtr["int"]("v").value = 5
    ctx.Fill(entry)
    pw._destruct()
    assert nwriting._WRITING is not None
    assert nmodel.RNTupleModel is RNTupleModel
