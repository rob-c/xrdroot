"""Coverage tests for RNTuple model extension and reading edge cases."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from xrdroot.errors import FormatError
from xrdroot.pyroot.ntuple import RNTupleModel, RNTupleReader, RNTupleWriter
from xrdroot.pyroot.ntuple.fields import FieldType, field_type
from xrdroot.pyroot.ntuple.model import (
    ENTupleColumnType,
    RException,
    RField,
    RRecordField,
    RResult,
    RStreamerField,
)
from xrdroot.pyroot.ntuple.modelext import RNTupleModelUpdater
from xrdroot.pyroot.ntuple.reading import (
    GetProjectedFieldsOfModel,
    RActiveEntryToken,
    RClusterPool,
    RColumnDescriptor,
    RColumnRange,
    RFieldDescriptor,
    RNTupleDescriptor,
    ROnDiskPage,
    RPageSourceFile,
    _add_projections,
    _cast,
    _check_family,
    _check_model_castable,
    _described,
    _field_of,
    _file_kind,
    _FileColumn,
    _filled_sealed_page,
    _held_as,
    _held_kind,
    _is_empty,
    _number_of,
    _product_subfields_mismatch,
    _qualified,
    _readable,
    _settled,
    _shape,
    _shape_of,
    _top_field,
    _under,
    _verified_sealed_page,
    kInvalidDescriptorId,
)
from xrdroot.pyroot.ntuple.views import RNTupleLocalIndex

DATA = Path(__file__).parent / "data" / "rntuple"


def _write_basic_ntuple(path: Path) -> None:
    """Write a small two-field RNTuple with two entries to ``path``."""
    model = RNTupleModel.Create()
    b_ptr = model.MakeField["int"]("b")
    a_ptr = model.MakeField["float"]("a")
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        b_ptr.value, a_ptr.value = 1, 1.5
        writer.Fill()
        b_ptr.value, a_ptr.value = 2, 2.5
        writer.Fill()


def _write_vector_ntuple(path: Path, rows: list[list[int]]) -> None:
    """Write an RNTuple holding one ``std::vector<int>`` field ``vec``."""
    model = RNTupleModel.Create()
    vec = model.MakeField["std::vector<int>"]("vec")
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        for row in rows:
            vec.assign(row)
            writer.Fill()


def _write_projected_ntuple(path: Path) -> None:
    """Write an RNTuple with a scalar field, a vector field, and projections onto both."""
    model = RNTupleModel.Create()
    x_ptr = model.MakeField["float"]("x")
    v_ptr = model.MakeField["std::vector<int>"]("v")
    model.AddProjectedField(RField("px", "float"), lambda _n: "x")
    model.AddProjectedField(
        RField("pv", "std::vector<int>"),
        lambda n: "v" if str(n) == "pv" else "v._0",
    )
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        x_ptr.value = 3.25
        v_ptr.assign([10, 20])
        writer.Fill()


# -- modelext.py ---------------------------------------------------------------


def test_model_updater_repr_and_lifecycle_refusals(tmp_path: Path) -> None:
    """An updater reports its RNTuple name and enforces BeginUpdate/CommitUpdate order."""
    path = tmp_path / "ext.root"
    model = RNTupleModel.Create()
    x_ptr = model.MakeField["int"]("x")
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        x_ptr.value = 1
        writer.Fill()
        updater = writer.CreateModelUpdater()
        assert "nt" in repr(updater)
        with pytest.raises(RException, match="no update in progress"):
            updater.CommitUpdate()
        updater.BeginUpdate()
        with pytest.raises(RException, match="already in progress"):
            updater.BeginUpdate()
        with pytest.raises(RException, match="null field"):
            updater.AddField(None)
        late = updater.MakeField["int"]("late")
        updater.CommitUpdate()
        x_ptr.value, late.value = 2, 99
        writer.Fill()


def test_model_updater_extends_an_untyped_record_field(tmp_path: Path) -> None:
    """Passing a parent name to AddField appends a member to an untyped record."""
    path = tmp_path / "rec.root"
    model = RNTupleModel.CreateBare()
    rec = RRecordField("rec", [RField("a", "int")])
    model.AddField(rec)
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        updater = writer.CreateModelUpdater()
        updater.BeginUpdate()
        updater.AddField(RField("b", "float"), "rec")
        updater.CommitUpdate()
        sub_names = [sub.GetFieldName() for sub in writer.GetModel().GetField("rec").GetSubFields()]
        assert "b" in sub_names


def test_model_updater_adds_a_projected_field_and_commits_it(tmp_path: Path) -> None:
    """A projected field added during an update is committed to the RNTuple schema."""
    path = tmp_path / "proj_ext.root"
    model = RNTupleModel.Create()
    x_ptr = model.MakeField["float"]("x")
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        x_ptr.value = 1.0
        writer.Fill()
        updater = writer.CreateModelUpdater()
        updater.BeginUpdate()
        result = updater.AddProjectedField(RField("px", "float"), lambda _n: "x")
        assert bool(result)
        updater.CommitUpdate()
        x_ptr.value = 2.0
        writer.Fill()
    with RNTupleReader.Open("nt", str(path)) as reader:
        desc = reader.GetDescriptor()
        px_id = desc.FindFieldId("px")
        assert desc.GetFieldDescriptor(px_id).IsProjectedField()


def test_model_updater_skips_falsy_projection_result() -> None:
    """AddProjectedField does not record a projection when the model returns a falsy result."""

    class _FakeModel:
        def Unfreeze(self) -> None:
            pass

        def AddProjectedField(self, _field: Any, _mapping: Any) -> RResult:
            return RResult(error="rejected")

    fake_writer = SimpleNamespace(GetModel=lambda: _FakeModel())
    updater = RNTupleModelUpdater(fake_writer)
    updater.BeginUpdate()
    res = updater.AddProjectedField(RField("px", "float"), lambda _n: "x")
    assert not bool(res)
    assert updater._projected == []


def test_model_updater_refuses_to_commit_a_streamer_field(tmp_path: Path) -> None:
    """CommitUpdate refuses any late-added RStreamerField."""
    path = tmp_path / "streamer_ext.root"
    model = RNTupleModel.Create()
    model.MakeField["int"]("x")
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        updater = writer.CreateModelUpdater()
        updater.BeginUpdate()
        updater.AddField(RStreamerField("s", "TNamed"))
        with pytest.raises(RException, match="Streamer"):
            updater.CommitUpdate()


# -- reading.py: _settled, RFieldDescriptor, _FieldZero ------------------------


def test_settled_closes_in_memory_writer_without_checkpoint(tmp_path: Path) -> None:
    """An in-memory file whose writer lacks checkpoint closes it before opening for reading."""
    path = tmp_path / "mem.root"
    _write_basic_ntuple(path)
    closed: list[bool] = []

    class _WriterNoCheckpoint:
        def close(self) -> None:
            closed.append(True)

    place = SimpleNamespace(
        _writing=_WriterNoCheckpoint(),
        _memory=io.BytesIO(path.read_bytes()),
        _reading=None,
        _keys_from=lambda _opened: None,
    )
    opened = _settled(place)
    try:
        assert closed == [True]
        assert place._writing is None
        assert "nt" in opened
    finally:
        opened.close()


def test_field_descriptor_metadata_checksum_repetitions_and_projections(tmp_path: Path) -> None:
    """RFieldDescriptor reports aliases, checksums, repetitions, and projection sources."""
    path = tmp_path / "fdesc.root"
    model = RNTupleModel.Create()
    arr = model.MakeField["std::array<int, 3>"]("arr")
    x_ptr = model.MakeField["float"]("x")
    model.AddProjectedField(RField("px", "float"), lambda _n: "x")
    with RNTupleWriter.Recreate(model, "nt", str(path)) as writer:
        arr[0], arr[1], arr[2] = 1, 2, 3
        x_ptr.value = 4.0
        writer.Fill()
    with RNTupleReader.Open("nt", str(path)) as reader:
        desc = reader.GetDescriptor()
        arr_desc = desc.GetFieldDescriptor("arr")
        assert arr_desc.GetTypeAlias() == ""
        assert arr_desc.GetTypeChecksum() is None
        assert arr_desc.GetNRepetitions() == 3
        px_desc = desc.GetFieldDescriptor("px")
        assert px_desc.GetProjectionSourceId() == desc.FindFieldId("x")
    stub = RFieldDescriptor(SimpleNamespace(flags=0x04, checksum=0xBEEF))
    assert stub.GetTypeChecksum() == 0xBEEF


def test_field_zero_exposes_empty_metadata_and_invalid_id(tmp_path: Path) -> None:
    """The synthetic field zero carries empty strings, zero version, and invalid id."""
    path = tmp_path / "fzero.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        zero = reader.GetDescriptor().GetFieldZero()
        assert zero.GetId() == kInvalidDescriptorId
        assert zero.GetFieldName() == ""
        assert zero.GetTypeName() == ""
        assert zero.GetFieldDescription() == ""
        assert zero.GetFieldVersion() == 0


# -- reading.py: RNTupleDescriptor, RColumnDescriptor, RClusterDescriptor ------


def test_descriptor_counts_and_header_metadata(tmp_path: Path) -> None:
    """RNTupleDescriptor exposes field-zero id, cluster/column counts, and header metadata."""
    path = tmp_path / "desc.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        desc = reader.GetDescriptor()
        assert desc.GetFieldZeroId() == kInvalidDescriptorId
        assert desc.GetNActiveClusters() == desc.GetNClusters()
        assert desc.GetNClusterGroups() >= 1
        assert desc.GetNLogicalColumns() >= desc.GetNPhysicalColumns()
        assert desc.GetHeaderExtension() is None
        assert isinstance(desc.GetOnDiskHeaderXxHash3(), int)
        assert isinstance(desc.GetOnDiskHeaderSize(), int)
        assert isinstance(desc.GetOnDiskFooterSize(), int)
        assert desc.GetVersion() >= 0


def test_descriptor_clone_equality_hash_and_sorted_top_fields(tmp_path: Path) -> None:
    """RNTupleDescriptor supports cloning, equality, hashing, and custom top-field order."""
    path = tmp_path / "desc_eq.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        desc = reader.GetDescriptor()
        cloned = desc.Clone()
        assert desc == cloned
        assert (desc == "other") is False
        assert hash(desc) == hash(cloned)
        ordered = list(desc.GetTopLevelFields(lambda a, b: a > b))
        ids = [f.GetId() for f in ordered]
        assert ids == sorted(ids, reverse=True)


def test_descriptor_header_extension_and_deferred_columns() -> None:
    """Deferred columns populate GetHeaderExtension and column deferred metadata."""
    ext_path = DATA / "test_extension_columns_rntuple_v1-0-0-0.root"
    with RNTupleReader.Open("ntuple", str(ext_path)) as reader:
        desc = reader.GetDescriptor()
        ext = desc.GetHeaderExtension()
        assert ext is not None
        assert len(ext.fields) > 0
        assert len(ext.columns) > 0
        assert desc.GetColumnDescriptor(0).GetFirstElementIndex() == 0
        assert not desc.GetColumnDescriptor(0).IsDeferredColumn()
        ext_col = desc.GetColumnDescriptor(ext.columns[0])
        assert ext_col.GetFirstElementIndex() > 0
        assert ext_col.IsDeferredColumn()


def test_descriptor_element_counts_and_unknown_column_type() -> None:
    """GetNElements counts present columns, skips absent ones, and unknown types map cleanly."""
    ext_path = DATA / "test_extension_columns_rntuple_v1-0-0-0.root"
    with RNTupleReader.Open("ntuple", str(ext_path)) as reader:
        desc = reader.GetDescriptor()
        ext = desc.GetHeaderExtension()
        assert ext is not None
        assert desc.GetNElements(0) == 600
        assert desc.GetNElements(ext.columns[0]) > 0
        assert desc.GetNElements(9999) == 0
    unknown_col = RColumnDescriptor(SimpleNamespace(type=99999))
    assert unknown_col.GetType() == ENTupleColumnType.kUnknown
    assert "5" in repr(_FileColumn(5))


def test_descriptor_get_n_elements_skips_suppressed_column_ranges() -> None:
    """GetNElements ignores a column range that is suppressed even when it holds counts."""
    suppressed_range = SimpleNamespace(IsSuppressed=lambda: True, GetNElements=lambda: 99)
    fake_cluster = SimpleNamespace(
        ContainsColumn=lambda _c: True,
        GetColumnRange=lambda _c: suppressed_range,
    )
    desc = RNTupleDescriptor()
    desc.GetClusterIterable = lambda: [fake_cluster]  # type: ignore[method-assign]
    assert desc.GetNElements(0) == 0


def test_descriptor_field_and_column_lookup_edge_cases(tmp_path: Path) -> None:
    """Lookup helpers handle subfields, missing ids, and non-contiguous column ids."""
    path = tmp_path / "lookup.root"
    _write_vector_ntuple(path, [[1, 2], [3]])
    with RNTupleReader.Open("nt", str(path)) as reader:
        desc = reader.GetDescriptor()
        vec_id = desc.FindFieldId("vec")
        item_id = desc.FindFieldId("_0")
        assert item_id != kInvalidDescriptorId
        assert desc.GetQualifiedFieldName(kInvalidDescriptorId) == ""
        assert desc.GetQualifiedFieldName(item_id) == "vec._0"
        assert desc.GetQualifiedFieldName(999999) == ""
        assert desc.FindFieldId("missing", vec_id) == kInvalidDescriptorId
        assert desc.FindClusterId(999999, 0) == kInvalidDescriptorId
        assert desc.FindLogicalColumnId(999999) == kInvalidDescriptorId
        with pytest.raises(KeyError):
            desc.GetColumnDescriptor(999999)
    sparse_col = SimpleNamespace(id=7, field=0, type=1, bits=32)
    sparse_nt = SimpleNamespace(
        _store=SimpleNamespace(schema=SimpleNamespace(columns=[sparse_col]))
    )
    assert RNTupleDescriptor(sparse_nt).GetColumnDescriptor(7).GetPhysicalId() == 7


def test_cluster_page_range_and_locator_operations() -> None:
    """Cluster descriptors, page ranges, and locators cover multi-page lookup and hashing."""
    path = DATA / "test_int_5e4_rntuple_v1-0-0-0.root"
    with RNTupleReader.Open("ntuple", str(path)) as reader:
        cluster = reader.GetDescriptor().GetClusterDescriptor(0)
        assert cluster.GetNBytesOnStorage() > 0
        cloned = cluster.Clone()
        assert cloned.GetNEntries() == cluster.GetNEntries()
        prange = cluster.GetPageRange(0)
        first_page = prange.Find(0)
        assert first_page.GetElementIndex() == 0
        with pytest.raises(RException, match="no page holding element"):
            prange.Find(10**9)
        loc = first_page.GetLocator()
        assert loc.GetOffset() >= 0
        assert loc == first_page.GetLocator()
        assert (loc == "other") is False
        assert hash(loc) == hash(first_page.GetLocator())
        assert "RPageLocator" in repr(loc)
    two_pages = SimpleNamespace(
        counts=[3, 4], starts=[0, 3], sizes=[12, 16], offsets=[0, 12],
        checked=[False, False], first=0, suppressed=False,
    )
    from xrdroot.pyroot.ntuple.reading import RPageRange

    multi = RPageRange(SimpleNamespace(columns=[two_pages]), 0)
    assert multi.Find(4).GetElementIndex() == 3


def test_column_range_suppressed_representation_fallbacks() -> None:
    """RColumnRange falls back to None when a suppressed column has no live sibling."""
    suppressed = SimpleNamespace(first=0, total=5, compression=0, suppressed=True)
    cluster = SimpleNamespace(columns=[suppressed, suppressed])
    schema = SimpleNamespace(
        columns=[SimpleNamespace(field=0), SimpleNamespace(field=0)],
        fields=[SimpleNamespace(columns=[[99], [100]])],
    )
    missing_group = RColumnRange(0, cluster, schema)
    assert missing_group._live() is None

    schema2 = SimpleNamespace(
        columns=[SimpleNamespace(field=0), SimpleNamespace(field=0)],
        fields=[SimpleNamespace(columns=[[0, 1], [0], [99, 98]])],
    )
    no_live = RColumnRange(1, cluster, schema2)
    assert no_live._live() is None


# -- reading.py: _shape, _product_subfields_mismatch, _readable, projections ---


def test_shape_classification_for_unknown_bitset_variant_and_string() -> None:
    """Shape classification handles unknown names, None, bitsets, variants, and strings."""
    assert _shape_of("int*") == "int*"
    assert _shape(None) == "?"
    assert _shape(field_type("std::bitset<8>")) == "bitset8"
    assert _shape(field_type("std::variant<int, float>")) == "variant(number,number)"
    assert _shape(field_type("std::string")) == "std::string"


def test_product_subfields_mismatch_for_pairs_and_tuples() -> None:
    """Pair and tuple arity mismatch messages check on-disk links against nested type args."""
    two = SimpleNamespace(GetLinkIds=lambda: [1, 2])
    three = SimpleNamespace(GetLinkIds=lambda: [1, 2, 3])
    assert _product_subfields_mismatch("int", "std::pair<int,float>", two) is None
    assert _product_subfields_mismatch("std::pair<int,float>", "std::tuple<int,float>", two) is None
    assert "std::pair 3" in str(
        _product_subfields_mismatch("std::pair<int,float>", "std::tuple<int,float,int>", three)
    )
    nested_tuple = "std::tuple<std::vector<int>,std::pair<int,float>>"
    assert _product_subfields_mismatch(nested_tuple, "std::pair<int,float>", two) is None
    assert "std::tuple 3 vs. 2" in str(
        _product_subfields_mismatch(nested_tuple, "std::tuple<int,int,int>", three)
    )


def test_readable_described_top_field_and_held_kind_edge_cases() -> None:
    """Unsupported nested types are skipped cleanly and missing emulated fields raise."""
    path = DATA / "test_emptystruct_invalidvar_rntuple_v1-0-0-0.root"
    with RNTupleReader.Open("ntuple", str(path)) as reader:
        ntuple = reader._ntuple
        assert _described(ntuple, "empty_struct") is None
        assert _described(ntuple, "variant") is None
        assert _top_field(ntuple, "does_not_exist") is None
        with pytest.raises(RException, match="empty fields is unsupported: empty_struct"):
            reader.GetView("empty_struct").GetFieldRange()
        undeclared = FieldType("NoSuchClass", None, False, members=[])
        with pytest.raises(RException, match="unknown type: NoSuchClass"):
            _held_kind(ntuple, "does_not_exist", undeclared, emulate=True, strict=True)

    unsupported_nt = SimpleNamespace(
        cxx_types=lambda: {"bad": "int*"},
        _store=SimpleNamespace(schema=SimpleNamespace(fields=[], extra_type_info=[])),
    )
    assert _readable(unsupported_nt) == {}


def test_reconstruct_projections_and_field_tree_helpers(tmp_path: Path) -> None:
    """CreateModel with ReconstructProjections rebuilds scalar and vector projections."""
    path = tmp_path / "proj.root"
    _write_projected_ntuple(path)
    opts = RNTupleDescriptor.RCreateModelOptions()
    opts.SetReconstructProjections(True)
    with RNTupleReader.Open("nt", str(path)) as reader:
        rebuilt = reader.GetDescriptor().CreateModel(opts)
        assert "px" in rebuilt.projected()
        assert "pv" in rebuilt.projected()
        schema = reader._ntuple._store.schema
        vec_field = next(f for f in schema.fields if f.name == "v")
        assert len(_under(schema, vec_field)) == 1

    orphan = SimpleNamespace(id=2, name="leaf", top=False, parent=99, children=[77])
    proj_no_src = SimpleNamespace(
        id=3, name="bad", type="int", top=True, flags=0x02, source=88, children=[]
    )
    stub_schema = SimpleNamespace(fields=[orphan, proj_no_src])
    assert _under(stub_schema, orphan) == []
    assert _qualified(stub_schema, orphan) == "leaf"
    stub_nt = SimpleNamespace(_store=SimpleNamespace(schema=stub_schema))
    empty_model = RNTupleModel.Create()
    _add_projections(stub_nt, empty_model)
    assert not empty_model.projected()


# -- reading.py: castability, RProjectedFields, RNTupleReader ------------------


def test_model_castability_checks_and_projected_fields_wrapper(tmp_path: Path) -> None:
    """Model castability checks number families and RProjectedFields queries projections."""
    path = tmp_path / "cast.root"
    _write_basic_ntuple(path)
    assert _file_kind({}, "missing") is None
    assert _number_of(field_type("std::array<int, 2>")) == np.dtype("int32")
    _check_family("x", np.dtype("int32"), np.dtype("uint32"))
    with pytest.raises(RException, match="real number is not read as an integer"):
        _check_family("x", np.dtype("int32"), np.dtype("float32"))

    # _check_model_castable skips a field whose on-disk type cannot be read.
    skip_model = RNTupleModel.Create()
    skip_model.MakeField["int"]("b")

    class _EmptyNT(dict[str, Any]):
        _store: Any

    with RNTupleReader.Open("nt", str(path)) as reader:
        stub_nt = _EmptyNT()
        stub_nt._store = reader._ntuple._store
        _check_model_castable(skip_model, stub_nt)

    model = RNTupleModel.Create()
    model.MakeField["int"]("b")
    model.MakeField["float"]("a")
    proj_view = GetProjectedFieldsOfModel(model)
    assert proj_view.IsEmpty()
    p1 = RField("pb", "int")
    p2 = RField("pa", "float")
    model.AddProjectedField(p1, lambda _n: "b")
    model.AddProjectedField(p2, lambda _n: "a")
    assert not proj_view.IsEmpty()
    assert len(proj_view.GetFieldZero().GetSubFields()) == 2
    assert proj_view.GetSourceField(p2).GetFieldName() == "a"
    with pytest.raises(RException, match="not a projected field"):
        proj_view.GetSourceField(RField("other", "int"))
    with pytest.raises(RException, match="projected fields"):
        RNTupleReader.Open(model, "nt", str(path))


def test_reader_close_corrupt_format_mt_unzip_and_struct_vector_items(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reader handles missing control blocks, FormatError, MT unzipping, and struct vectors."""
    path = tmp_path / "reader_edge.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        monkeypatch.setattr(reader, "_items", lambda _n: (_ for _ in ()).throw(FormatError("bad")))
        with pytest.raises(RException, match="bad"):
            reader._read("b")
        reader._active_entries = None  # type: ignore[assignment]
        reader._close()

    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "xrdroot.rdf.frame", None)
        with RNTupleReader.Open("nt", str(path)) as reader:
            assert len(reader._read("b")) == 2

    import xrdroot.rdf.frame as rdf_frame

    ext_path = DATA / "test_extension_columns_rntuple_v1-0-0-0.root"
    with monkeypatch.context() as mp:
        mp.setattr(rdf_frame, "IsImplicitMTEnabled", lambda: True)
        with RNTupleReader.Open("ntuple", str(ext_path)) as reader:
            assert len(reader._read("intvec_field")) == 600

    tlv_path = DATA / "test_int_vfloat_tlv_vtlv_rntuple_v1-0-0-0.root"
    with RNTupleReader.Open("ntuple", str(tlv_path)) as reader:
        pts = reader._items("four_v_LVs._0.pt")
        assert isinstance(pts, list)


def test_reader_view_type_checks_and_direct_access_view(tmp_path: Path) -> None:
    """Reader checks view types, falls back to model fields, and opens direct access views."""
    path = tmp_path / "view_check.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        assert reader._field_descriptor("no_such") is None
        assert reader._field_type_name("no_such") is None
        reader._check_castable("no_such", "int")
        with pytest.raises(RException, match="incompatible"):
            reader.GetView["std::string"]("b")
        direct = reader.GetDirectAccessView["int"]("b")
        assert direct(0) == 1
        reader._model.Unfreeze()
        reader._model.MakeField["int"]("model_only")
        reader._model.Freeze()
        assert reader._field_type_name("model_only") == "std::int32_t"


# -- reading.py: RPageSourceFile, sealed pages, RClusterPool, tokens -----------


def test_page_source_create_sealed_page_errors_and_cluster_pool(tmp_path: Path) -> None:
    """RPageSourceFile.Create, sealed page verification, and RClusterPool work cleanly."""
    path = tmp_path / "pages.root"
    _write_basic_ntuple(path)
    source = RPageSourceFile.Create("nt", str(path))
    try:
        pool = RClusterPool(source)
        cluster = pool.GetCluster(0)
        page = cluster.GetOnDiskPage(ROnDiskPage.Key(0, 0))
        assert page is not None
        assert page.GetSize() == len(page.GetAddress()) > 0
        assert cluster.GetOnDiskPage(ROnDiskPage.Key(0, 999)) is None
    finally:
        source.Close()

    with pytest.raises(RException, match="checksum"):
        _verified_sealed_page(0, b"0123456789abcdef", True)

    tiny = SimpleNamespace(
        GetBuffer=lambda: np.zeros(2, dtype=np.uint8),
        SetBufferSize=lambda _n: None,
    )
    with pytest.raises(RException, match="holds 2 bytes"):
        _filled_sealed_page(tiny, b"0123456789")


def test_active_entry_token_without_control_and_out_of_range_deactivate(tmp_path: Path) -> None:
    """Standalone tokens and out-of-range deactivations do not fail."""
    token = RActiveEntryToken()
    token.SetEntryNumber(4)
    assert token.GetEntryNumber() == 4
    token.Reset()
    assert token.GetEntryNumber() == 2**64 - 1

    path = tmp_path / "tok.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        reader._active_entries.deactivate(999999)


# -- reading.py: RNTupleView, _is_empty, _is_collection, _named_type, _cast ----


def test_view_helpers_owned_delivery_local_index_and_error_paths(tmp_path: Path) -> None:
    """RNTupleView supports EmplaceNew, local indices, metadata, and error paths."""
    path = tmp_path / "view_ops.root"
    _write_basic_ntuple(path)
    with RNTupleReader.Open("nt", str(path)) as reader:
        assert _field_of(reader._ntuple, "b").cxx_type == "std::int32_t"
        assert _held_as(reader, "b", "int*") is None
        view = reader.GetView["int"]("b")
        assert "'b'" in repr(view)
        vfield = view.GetField()
        assert vfield.GetQualifiedFieldName() == "b"
        assert "RField b" in repr(vfield)
        assert view(RNTupleLocalIndex(0, 1)) == 2

        view.EmplaceNew()
        assert view(0) == 1
        with pytest.raises(RException, match="out of bounds"):
            view(999)

        view.Bind(object())
        with pytest.raises(RException, match="cannot read"):
            view(0)

        with pytest.raises(RException, match="not a field type"):
            reader.GetView("b", None, "int*")
        with pytest.raises(RException, match="no field named"):
            reader.GetView("missing._0")


def test_view_field_range_empty_ntuple_empty_collection_and_empty_struct(tmp_path: Path) -> None:
    """GetFieldRange and _is_empty reject zero-entry, zero-item, and columnless fields."""
    empty_path = tmp_path / "zero_entries.root"
    model = RNTupleModel.Create()
    model.MakeField["int"]("x")
    with RNTupleWriter.Recreate(model, "nt", str(empty_path)):
        pass
    with RNTupleReader.Open("nt", str(empty_path)) as reader:
        with pytest.raises(RException, match="has no entries"):
            reader.GetView["int"]("x").GetFieldRange()

    vec_path = tmp_path / "empty_vec.root"
    _write_vector_ntuple(vec_path, [[]])
    with RNTupleReader.Open("nt", str(vec_path)) as reader:
        with pytest.raises(RException, match="has no element"):
            reader.GetView["int"]("vec._0").GetFieldRange()

    empty_field = SimpleNamespace(columns=[], children=[])
    no_store = {"x": SimpleNamespace(node=SimpleNamespace(field=empty_field))}
    assert _is_empty(no_store, "x")

    class _NestedEmptyNT(dict[str, Any]):
        _store: Any

    parent_f = SimpleNamespace(id=0, columns=[], children=[1])
    child_f = SimpleNamespace(id=1, columns=[], children=[])
    nested_empty = _NestedEmptyNT(e=SimpleNamespace(node=SimpleNamespace(field=parent_f)))
    nested_empty._store = SimpleNamespace(schema=SimpleNamespace(fields=[parent_f, child_f]))
    assert _is_empty(nested_empty, "e")


def test_cast_non_numeric_float_class_mismatch_and_collection_edge_cases() -> None:
    """_cast handles non-numeric values, floating-point classes, and plain-list collections."""
    str_kind = field_type("std::string")
    int_kind = field_type("int")
    flt_kind = field_type("float")
    dbl_kind = field_type("double")

    assert _cast(str_kind, "abc", None) == "abc"
    with pytest.raises(RException, match="unexpected on-disk type"):
        _cast(str_kind, 1, int_kind)

    assert np.isnan(_cast(flt_kind, float("nan"), dbl_kind))
    assert np.isinf(_cast(flt_kind, float("inf"), dbl_kind))
    with pytest.raises(RException, match="floating point class mismatch"):
        _cast(flt_kind, 1e300, dbl_kind)

    with pytest.raises(RException, match="collection and a single value do not cast"):
        _cast(field_type("std::vector<int>"), [1], int_kind)

    class _PlainListField(FieldType):
        def holder(self) -> list[Any]:
            return []

    list_kind = _PlainListField("custom", None, False, item=int_kind)
    assert _cast(list_kind, [1, 2], field_type("std::vector<int>")) == [1, 2]
