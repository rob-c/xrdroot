"""Targeted coverage tests for RDF and formula modules (batch D)."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.cppstd.objects import Pair
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.formula import objects as formula_objects
from xrdroot.formula.errors import FormulaError
from xrdroot.formula.names import Names
from xrdroot.formula.nodes import Ref
from xrdroot.formula.parser import parse as parse_formula
from xrdroot.pyroot.ntuple.fields import field_type
from xrdroot.pyroot.rdf import jitted as jitted_mod
from xrdroot.pyroot.rdf import ntuplesource as nt_mod
from xrdroot.pyroot.rdf import readers as readers_mod
from xrdroot.pyroot.rdf.datasources import _declared_as_root_declares, sqlite_source
from xrdroot.pyroot.rdf.entrywise import _aggregating
from xrdroot.pyroot.rdf.experimental import RDatasetSpec, RSample
from xrdroot.pyroot.rdf.frame import (
    RDataFrame,
    _build_inner,
    _default_missing,
    _local_names,
    _missing_entry,
    _no_columns,
    _object_column,
    _read_names,
    _take_nested,
    _type_name,
    _typed_rows,
    _unread,
)
from xrdroot.pyroot.rdf.histmodels import of_braces
from xrdroot.pyroot.rdf.printvalue import _as_string, cling
from xrdroot.pyroot.rdf.programsource import ProgramSource, _column
from xrdroot.pyroot.rdf.readers import RDataSource, RTrivialDS, _ntuple_schema, ntuple_column_type
from xrdroot.pyroot.rdf.snapshot import (
    RSnapshotOptions,
    _record_value,
    ntuple_record_fields,
    warn_format,
)
from xrdroot.pyroot.rdf.treeutils import TypeID2TypeName, TypeName2TypeID
from xrdroot.pyroot.rdf.vary import _answer_of_one_tag, _declared
from xrdroot.pyroot.stl import std
from xrdroot.rdf.sources import Joined
from xrdroot.rdf.tabular import Columns
from xrdroot.rntuple.writer import RecordSpec
from xrdroot.tree import Jagged


def _write_simple_ntuple(path: Path) -> Path:
    """Write a minimal one-entry RNTuple with a scalar and a vector field."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("pt")[0] = 42.0
    jets = model.MakeField["std::vector<float>"]("jets")
    jets.push_back(1.0)
    jets.push_back(2.0)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "nt", str(path))
    writer.Fill()
    writer._destruct()
    return path


def _write_simple_tree(path: Path, tree_name: str, col: str, count: int) -> Path:
    """Write a minimal TTree with ``count`` scalar entries."""
    df = ROOT.RDataFrame(count).Define(col, "static_cast<int>(rdfentry_)")
    df.Snapshot(tree_name, str(path), [col])
    return path


def _as_macro(fn: Any) -> Any:
    """Mark a callable as a translated macro function."""
    fn.__module__ = "__cint__"
    return fn


def test_default_class_methods_registry_returns_an_empty_mapping() -> None:
    assert formula_objects._no_class_methods("TEvent") == {}


def test_formula_parser_expands_plain_alias_prefixes_and_skips_expressions() -> None:
    names = Names(["gen.w", "a", "b"])
    node = parse_formula("t.g.w", names, aliases={"t.g": "gen"})
    assert isinstance(node, Ref) and node.column == "gen.w"
    with pytest.raises(FormulaError):
        parse_formula("expr.w", names, aliases={"expr": "a + b"})


def test_sqlite_declared_types_skip_remote_paths_and_reject_unknown_types(
    tmp_path: Path,
) -> None:
    cols = Columns({"x": np.array([1])}, {"x": "int"}, "RSqliteDS")
    same = _declared_as_root_declares("https://example.invalid/db.sqlite", "SELECT 1", cols)
    assert same is cols
    db_path = tmp_path / "bad.sqlite"
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("CREATE TABLE t (label VARCHAR)")
        db.execute("INSERT INTO t VALUES ('x')")
        db.commit()
    with pytest.raises(ValueError, match="Unexpected column decl type"):
        _declared_as_root_declares(
            str(db_path),
            "SELECT label FROM t",
            Columns({"label": np.array(["x"])}, {"label": "std::string"}, "RSqliteDS"),
        )


def test_sqlite_untyped_columns_infer_root_types_and_null_void_pointers(tmp_path: Path) -> None:
    db_path = tmp_path / "untyped.sqlite"
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("CREATE TABLE t (n, empty_col, k INTEGER)")
        db.execute("INSERT INTO t VALUES (7, NULL, 3)")
        db.commit()
    cols = sqlite_source(str(db_path), "SELECT n, empty_col, k FROM t")
    assert cols.types["n"] == "Long64_t"
    assert cols.types["empty_col"] == "void*"
    assert cols.columns["empty_col"][0] is None


def test_aggregating_macro_folding_and_mutating_handlers() -> None:
    merger = lambda a, b: a + b  # noqa: E731
    fold = _as_macro(lambda acc, x: acc + x)
    given_fold = _aggregating([fold, merger, "x", 0])
    assert given_fold[0](10, np.array([1, 2, 3])) == 16

    def acc_int(total: Any, x: Any) -> None:
        total.value += x

    acc_int.__cpp_parameters__ = (("int", True), ("int", False))  # type: ignore[attr-defined]
    given_mut = _aggregating([_as_macro(acc_int), merger, "x"])
    assert given_mut[3] == 0
    assert given_mut[0](0, np.array([2, 3])) == 5

    def acc_vec(total: Any, values: Any) -> None:
        total.value += len(values)

    acc_vec.__cpp_parameters__ = (  # type: ignore[attr-defined]
        ("int", True),
        ("std::vector<int>", False),
    )
    given_vec = _aggregating([_as_macro(acc_vec), merger, "v", 0])
    assert given_vec[0](0, [[1, 2], [3]]) == 3


def test_dataset_spec_root_description_formats_single_and_multi_file_friends() -> None:
    one = RDatasetSpec().AddSample(RSample("s1", "t", "a.root"))
    assert one.root_description() == "Dataframe from TChain in file a.root"

    two = (
        RDatasetSpec()
        .AddSample(RSample("s1", "t", ["a.root", "b.root"]))
        .WithGlobalFriends("ft", "f1.root")
    )
    text_two = two.root_description()
    assert "in files\n  a.root\n  b.root" in text_two
    assert "with friend\n  ft f1.root" in text_two

    multi = (
        RDatasetSpec()
        .AddSample(RSample("s1", "t", "a.root"))
        .WithGlobalFriends("ft1", "f1.root", "fa1")
        .WithGlobalFriends(["ft2a", "ft2b"], ["f2a.root", "f2b.root"], "fa2")
    )
    text_multi = multi.root_description()
    assert "with friends" in text_multi
    assert "  ft1 (fa1) f1.root" in text_multi
    assert "    ft2a f2a.root" in text_multi


def test_histmodels_of_braces_and_braced_histo2d_booking() -> None:
    assert of_braces("Histo2D") == ("", "", 128, 0.0, 64.0, 128, 0.0, 64.0)
    assert of_braces("Mean") is None
    df = RDataFrame(3).Define("x", "1.0").Define("y", "2.0")
    hist = df.Histo2D({}, "x", "y").GetValue()
    assert hist.GetEntries() == 3.0


def test_jitted_early_falls_back_on_unsupported_and_expanded_skips_missing_node(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    df = RDataFrame(2).Define("x", "1")
    monkeypatch.setattr(jitted_mod, "holds_objects", lambda _f, _t: True)

    def _fail(_f: Any, _t: str) -> Any:
        raise UnsupportedFeatureError("unsupported")

    monkeypatch.setattr(jitted_mod, "jitted", _fail)
    given = ["out", "obj.x"]
    assert jitted_mod.early("Define", df._inner, given) == given

    stub = SimpleNamespace(HasColumn=lambda n: n == "a", _columns={}, _graph=None)
    assert jitted_mod.expanded(stub, "a.b") == ("a.b", {})


def test_cling_printvalue_covers_joined_custom_sources_and_non_frames(tmp_path: Path) -> None:
    obj = object()
    assert cling.printValue(obj) == f"@0x{id(obj):x}"

    nt_path = _write_simple_ntuple(tmp_path / "pv.root")
    joined = Joined("nt", [str(nt_path)])
    try:
        assert _as_string(joined) == "RNTuple data source"
    finally:
        joined.close()

    with_as = SimpleNamespace(source=SimpleNamespace(GetLabel=lambda: "L", AsString=lambda: "S"))
    without_as = SimpleNamespace(source=SimpleNamespace(GetLabel=lambda: "L"))
    assert _as_string(with_as) == "S"
    assert _as_string(without_as) == "L"
    assert _as_string(SimpleNamespace(data_source="mystery")) == "mystery"


class _CursorOnlyDS(RDataSource):
    """Minimal data source using ``GetColumnReadersImpl`` and two ranges."""

    def __init__(self) -> None:
        super().__init__()
        self._given = False
        self._cell = Cell(0)

    def GetLabel(self) -> str:
        return "CursorOnly"

    def GetColumnNames(self) -> Any:
        return ["x"]

    def GetTypeName(self, name: str) -> str:
        return "int"

    def SetNSlots(self, slots: int) -> None:
        self._slots = slots

    def GetEntryRanges(self) -> list[Any]:
        if self._given:
            return []
        self._given = True
        return [Pair(0, 2), Pair(2, 4)]

    def InitSlot(self, slot: int, first: int) -> None:
        pass

    def SetEntry(self, slot: int, entry: int) -> bool:
        self._cell.value = entry * 10
        return True

    def GetColumnReaders(self, slot: Any, name: Any = None, kind: Any = None) -> Any:
        return None

    def GetColumnReadersImpl(self, name: str, kind: str) -> list[Any]:
        return [self._cell]


class _ImplOnlyDS(RDataSource):
    """Data source that relies solely on ``GetColumnReadersImpl``."""

    def __init__(self) -> None:
        super().__init__()
        self._given = False
        self._cell = Cell(5)

    def GetLabel(self) -> str:
        return "ImplOnly"

    def GetColumnNames(self) -> Any:
        return ["x"]

    def GetTypeName(self, name: str) -> str:
        return "int"

    def SetNSlots(self, slots: int) -> None:
        self._slots = slots

    def GetEntryRanges(self) -> list[Any]:
        if self._given:
            return []
        self._given = True
        return [Pair(0, 1)]

    def InitSlot(self, slot: int, first: int) -> None:
        pass

    def SetEntry(self, slot: int, entry: int) -> bool:
        return True

    def GetColumnReadersImpl(self, name: str, kind: str) -> list[Any]:
        return [self._cell]


def test_program_source_covers_empty_object_cursors_and_span_slicing() -> None:
    assert len(_column([], "int")) == 0
    obj_col = _column([object()], "MyStruct")
    assert obj_col.dtype == object

    ps = ProgramSource(_CursorOnlyDS(), slots=1)
    assert ps.readable() == ["x"]
    assert ps.describe() == "Dataframe from datasource CursorOnly"
    assert list(ps.read("x", 0, 2)) == [0, 10]
    assert list(ps.read("x", 2, 4)) == [20, 30]
    assert list(ProgramSource(_ImplOnlyDS(), slots=1).read("x", 0, 1)) == [5]


def test_readers_rntuple_ds_schema_and_slots(tmp_path: Path) -> None:
    assert RTrivialDS(2).fNSlots == 1
    assert ntuple_column_type("ROOT::RNTupleCardinality<std::uint64_t>") == "std::uint64_t"

    tree_path = _write_simple_tree(tmp_path / "tree.root", "t", "x", 2)
    with pytest.raises(RuntimeError, match="is not an RNTuple"):
        readers_mod.RNTupleDS("t", str(tree_path))

    nt_path = _write_simple_ntuple(tmp_path / "nt.root")
    ds_single = readers_mod.RNTupleDS("nt", str(nt_path))
    try:
        ds_single.Initialize()
        assert "pt" in list(ds_single.GetColumnNames())
        assert str(ds_single.GetTypeName("pt")) == "float"
        with pytest.raises(RuntimeError, match="no column with name"):
            ds_single.GetTypeName("missing")
        assert float(ds_single._value("pt", 0)) == 42.0
    finally:
        ds_single.close()

    ds_list = readers_mod.RNTupleDS("nt", [str(nt_path)])
    try:
        assert ds_list.GetNFiles() == 1
    finally:
        ds_list.close()


def test_readers_ntuple_schema_handles_anonymous_collections() -> None:
    node_typed = SimpleNamespace(item=SimpleNamespace(field=SimpleNamespace(type="float")))
    node_anon = SimpleNamespace(item=SimpleNamespace(field=SimpleNamespace(type="")))
    table = {
        "col_typed": SimpleNamespace(node=node_typed),
        "col_anon": SimpleNamespace(node=node_anon),
    }
    types = {
        "x": "int",
        "col_typed": "",
        "col_anon": "",
        "R_rdf_sizeof_col_typed": "std::uint64_t",
        "R_rdf_sizeof_col_anon": "std::uint64_t",
    }
    stub = SimpleNamespace(
        names=lambda: ["x", "col_typed", "col_anon"],
        cxx_type=lambda n: types[n],
        parts=lambda: [SimpleNamespace(table=table)],
        size_columns=lambda: ["R_rdf_sizeof_col_typed", "R_rdf_sizeof_col_anon"],
    )
    schema = _ntuple_schema(stub)
    assert schema["col_typed"] == "ROOT::VecOps::RVec<float>"
    assert "col_anon" not in schema
    assert schema["R_rdf_sizeof_col_typed"] == "std::uint64_t"
    assert "R_rdf_sizeof_col_anon" not in schema


def test_snapshot_warn_format_record_mapping_and_existing_ntuple_fields(tmp_path: Path) -> None:
    opts = RSnapshotOptions()
    opts.fAutoFlush = 10
    warn_format(SimpleNamespace(), opts, {"rntuple": True})
    nt_src = SimpleNamespace(data_source="RNTupleDS")
    tree_src = SimpleNamespace(data_source="TTreeDS")
    nt_frame = SimpleNamespace(_graph=SimpleNamespace(source=nt_src))
    tree_frame = SimpleNamespace(_graph=SimpleNamespace(source=tree_src))
    warn_format(nt_frame, RSnapshotOptions(), {"rntuple": False})
    warn_format(tree_frame, RSnapshotOptions(), {"rntuple": False})

    spec = RecordSpec("S", (("a", "int"),))
    assert _record_value(spec, {"a": 5}) == {"a": 5}

    nt_path = _write_simple_ntuple(tmp_path / "snap_nt.root")
    frame = ROOT.RDF.FromRNTuple("nt", str(nt_path))
    try:
        marker = ("custom", lambda rows: rows)
        options: dict[str, Any] = {"rntuple": True, "ntuple_fields": {"pt": marker}}
        ntuple_record_fields(frame._inner, ["pt"], options)
        assert options["ntuple_fields"]["pt"] is marker
    finally:
        frame.close()


def test_friend_source_bare_name_resolution_and_short_friend_error(tmp_path: Path) -> None:
    main_path = _write_simple_tree(tmp_path / "main.root", "t", "x", 5)
    other_path = _write_simple_tree(tmp_path / "other.root", "fo", "z", 5)
    short_path = _write_simple_tree(tmp_path / "short.root", "fs", "y", 2)
    f_main = ROOT.TFile.Open(str(main_path))
    f_other = ROOT.TFile.Open(str(other_path))
    f_short = ROOT.TFile.Open(str(short_path))
    try:
        main_tree = f_main.Get("t")
        main_tree.AddFriend(f_other.Get("fo"), "fo")
        main_tree.AddFriend(f_short.Get("fs"), "fs")
        df = ROOT.RDataFrame(main_tree)
        with pytest.raises(RuntimeError, match="less entries than the main"):
            df.Sum("y").GetValue()
    finally:
        f_short.Close()
        f_other.Close()
        f_main.Close()


def test_type_id_to_type_name_handles_spelled_and_plain_values() -> None:
    tid = TypeName2TypeID("ROOT::RVec<int>")
    assert "RVec" in TypeID2TypeName(tid)
    assert TypeID2TypeName("double") == "double"


def test_vary_declared_column_type_hook_and_non_vector_container_answers() -> None:
    inner = SimpleNamespace(DeclaredColumnType=lambda n: "float" if n == "x" else "")
    assert _declared(inner, "x") == "float"
    assert _declared(inner, "y") is None

    strings = std.vector["std::string"](["a", "b"])
    arr = _answer_of_one_tag(strings)
    assert isinstance(arr, np.ndarray)
    assert _answer_of_one_tag(42) == 42


def test_ntuplesource_record_and_member_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    assert nt_mod._is_record("std::vector<void>") is False
    assert nt_mod._object("NoSuchClassXYZ", {"a": 1}) is None
    assert nt_mod._values_as("int", [1, 2]) == [1, 2]
    assert nt_mod._record_members("void") is None
    assert nt_mod._member_of({"pt": 5.0}, "pt") == 5.0

    class _WithLayout:
        _cxx_layout_ = ("S", (), (("a", "int"), ("b", "int")))

        def __init__(self) -> None:
            self.a = 0
            self.b = 0

    monkeypatch.setattr(nt_mod, "_record_members", lambda _k: (("a", "int"), ("b", "int")))
    import xrdroot.pyroot.ntuple.fields as fields_mod

    monkeypatch.setattr(fields_mod, "_default_object", lambda _k: _WithLayout())
    made = nt_mod._object("S", {"a": 7})
    assert (made.a, made.b) == (7, 0)


def test_ntuplesource_item_members_and_projection_helpers() -> None:
    class _WithLayout:
        _cxx_layout_ = ("S", (), (("a", "int"), ("b", "int")))

    assert nt_mod._item_members({"a": 1}) == ["a"]
    assert nt_mod._item_members(_WithLayout()) == ["a", "b"]
    assert nt_mod._item_members(SimpleNamespace(b=1, _priv=2, a=3)) == ["a", "b"]
    assert nt_mod._members_of([[], [{"x": 1}]]) == ["x"]
    assert nt_mod._members_of([[]]) == []
    proj = nt_mod._project([[{"pt": 1.0}, {"pt": 2.0}], []], "pt")
    assert list(proj.content) == [1.0, 2.0]


def test_ntuplesource_nested_counts_and_schema_lookup_helpers() -> None:
    assert nt_mod._depth([[[1, 2]]]) == 3
    leaves = nt_mod._leaves([[1, 2], [3]])
    assert (len(leaves), list(leaves[0])) == (2, [1, 2])
    nested_kind = field_type("std::vector<std::vector<std::vector<int>>>")
    nested_counts = nt_mod._counting_column(nested_kind, [[[[1, 2], [3]]]])
    assert len(nested_counts) == 1
    assert nt_mod._as_rvec("float") == "float"
    assert nt_mod._ntuple_table(SimpleNamespace(table="tbl")) == "tbl"
    assert nt_mod._node_of(None, "x") is None


def test_ntuplesource_projection_fallback_metadata_and_ds_methods(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Collection:
        def __init__(self, item: Any) -> None:
            self.item = item

    class _StubSource:
        def __init__(self) -> None:
            self.table = {
                "untyped_plain": SimpleNamespace(node=SimpleNamespace()),
                "untyped_coll": SimpleNamespace(node=Collection(SimpleNamespace(type=""))),
            }
            self._types = {
                "untyped_plain": "",
                "untyped_coll": "",
                "recs": "std::vector<AnonRec>",
                "weird": "void",
            }
            self.missing_file: str | None = None

        def names(self) -> list[str]:
            return list(self._types)

        def cxx_type(self, name: str) -> str:
            return self._types.get(name, "int")

        def read(self, name: str, start: int, stop: int) -> Any:
            return [[{"pt": np.float32(3.5)}]]

        def ntuple_spec(self, name: str) -> Any:
            return None

        def describe(self) -> str:
            return "stub-ntuple"

        def close(self) -> None:
            raise RuntimeError("close error")

    monkeypatch.setattr(nt_mod, "_is_record", lambda k: k == "std::vector<AnonRec>")
    monkeypatch.setattr(nt_mod, "_member_types", lambda _k: {})
    src = nt_mod.RNTupleSource(_StubSource())  # type: ignore[arg-type]
    assert "recs.pt" in src._counted
    assert src._kind("weird") is None
    assert src.ntuple_spec("missing") is None
    src.missing_file = "gone.root"
    assert src.missing_file == "gone.root"
    assert src.cxx_type("other") == "int"
    assert list(src.read("recs.pt", 0, 1).content) == [3.5]
    assert src.describe() == "stub-ntuple"
    src.__del__()
    nt_mod.RNTupleSource.__new__(nt_mod.RNTupleSource).__del__()

    nt_path = _write_simple_ntuple(tmp_path / "ds_meta.root")
    ds = nt_mod.RNTupleDS("nt", str(nt_path))
    try:
        assert sorted(ds.GetTopLevelFieldNames()) == ["jets", "pt"]
        with pytest.raises(RuntimeError, match="a different one has been selected"):
            ds.GetColumnReaders(0, "pt", "double")
    finally:
        ds.close()


def test_frame_book_typed_rows_type_name_and_build_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_columns(object())
    _no_columns(SimpleNamespace(Exec=42))

    vec_list = _typed_rows([[1, 2], [3]], "std::vector<int>")
    assert len(vec_list) == 2
    jagged = Jagged(np.array([1, 2, 3], dtype=np.int32), np.array([0, 2, 3], dtype=np.int64))
    assert len(_typed_rows(jagged, "ROOT::RVec<int>")) == 2
    assert len(_typed_rows(jagged, "std::vector<int>")) == 2

    df = RDataFrame(2).Define("s", '"hi"')
    assert _type_name(df._inner, "s") == "std::string"
    fake_branch = SimpleNamespace(record=SimpleNamespace(classname="MyClass"))
    monkeypatch.setattr("xrdroot.pyroot.rdf.frame._source_branch", lambda _g, _c: fake_branch)
    assert _type_name(df._inner, "s") == "MyClass"

    import xrdroot.rdf as rdf_mod

    def _boom(*_a: Any, **_kw: Any) -> Any:
        raise KeyError("missing")

    monkeypatch.setattr(rdf_mod, "RDataFrame", _boom)
    with pytest.raises(KeyError):
        _build_inner([object()], False, {})


def test_frame_cardinality_top_level_fields_and_nested_object_take() -> None:
    assert RDataFrame["RLoopManager"] is RDataFrame
    cols = Columns(
        {"n": np.array([1, 2], dtype=np.uint64)},
        {"n": "ROOT::RNTupleCardinality<std::uint64_t>"},
        "TestDS",
    )
    df_card = RDataFrame(cols)
    assert df_card.GetColumnType("n") == "std::uint64_t"
    bare = RDataFrame._of(
        SimpleNamespace(_graph=SimpleNamespace(source=SimpleNamespace(names=lambda: ["a", "b.c"])))
    )
    assert list(bare.GetDatasetTopLevelFieldNames()) == ["a"]
    nested_obj = [[object()]]
    assert _take_nested(nested_obj, ("std::vector<std::vector<int>>",), std) is nested_obj


def test_frame_missing_keyword_define_cache_and_object_column_helpers() -> None:
    err = LookupError("unrelated")
    assert _missing_entry(None, err) is err
    df_base = RDataFrame(2).Define("x", "1")
    assert _default_missing(df_base._inner, "absent", False, ("absent",)) is None

    df_kw = df_base.Define("int", "x + 2").Define("float", "42.0")
    res_kw = df_kw.AsNumpy(["int", "float"])
    assert (list(res_kw["int"]), list(res_kw["float"])) == ([3, 3], [42.0, 42.0])

    cached = df_base.Cache(["x"])
    first_read = list(cached._inner._graph.source.read("x", 0, 2))
    second_read = list(cached._inner._graph.source.read("x", 0, 2))
    assert (first_read, second_read) == ([1, 1], [1, 1])

    assert (_object_column([]), _object_column([1, 2])) == ([], [1, 2])
    h = ROOT.TH1F("h_obj_col", "h", 2, 0.0, 1.0)
    arr = _object_column([h])
    assert (arr.dtype, arr[0]) == (object, h)


def test_frame_local_paths_and_unread_errors() -> None:
    named = SimpleNamespace(GetName=lambda: "named.root")
    paths = _local_names([named, Path("plain.root"), "root://host/x.root", ""])
    assert paths == ["named.root", "plain.root"]
    assert _read_names("root://host/x.root") == ["root://host/x.root"]
    assert _read_names(Path("plain.root")) == [Path("plain.root")]

    other = ValueError("other")
    assert _unread(other) is other
    serial_exc = _unread(FileNotFoundError(2, "missing", "absent.root"))
    assert "status code is: 5" in str(serial_exc)
    ROOT.EnableImplicitMT(2)
    try:
        exc = _unread(FileNotFoundError(2, "missing", "absent.root"))
        assert "TTreeProcessorMT::Process" in str(exc)
    finally:
        ROOT.DisableImplicitMT()


def test_frame_run_graphs_empty_pending_and_already_ready_handles() -> None:
    assert ROOT.RDF.RunGraphs([]) == 0
    df = RDataFrame(2)
    cnt = df.Count()
    assert ROOT.RDF.RunGraphs([cnt]) == 1
    assert cnt.GetValue() == 2
    assert ROOT.RDF.RunGraphs([cnt]) == 0
