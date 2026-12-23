"""Coverage tests for pycint, pyroot core, and pyroot graphics modules (batch E1)."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pycxx.nodes import Literal, Name, Where

from xrdroot import pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint import translate
from xrdroot.pycint.dialect import _library_constant
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.library import loading
from xrdroot.pycint.library.translate import _default_text
from xrdroot.pycint.runtime import Cell
from xrdroot.pycint.runtime.arrayfill import fill_reader_array_histograms
from xrdroot.pycint.runtime.diags import FileRaii, _test_support_type
from xrdroot.pycint.runtime.ntuplefill import fill_reader_histogram
from xrdroot.pycint.runtime.printing import print_value
from xrdroot.pycint.runtime.treefill import (
    TreeWritePlan,
    fill_tree_counted,
    masked_and,
    masked_not,
    masked_or,
)
from xrdroot.pyroot.core import declared, files, records, reflection
from xrdroot.pyroot.core.system import _Internal
from xrdroot.rntuple.checksum import xxh3_64

#: Minimal C++ tree-fill setup used to test counted fill loop recognition and emission.
TREE_PRELUDE = """TFile f("%s", "RECREATE");
TTree t("t", "t");
int i = 1; short s = 2; int arr[2] = {0, 0}; int* ptr = &i;
t.Branch("i", &i, 32000, 1);
t.Branch("s", &s, 32000, 1);
"""


def _counted_program(body: str, filename: str = "cov.root", turns: int = 8) -> str:
    """Build a small C++ macro with a counted loop writing a tree."""
    return (
        f"int t() {{\n{TREE_PRELUDE % filename}"
        f"for (int ev = 0; ev < {turns}; ev++) {{ {body} }}\n"
        "return i; }\n"
    )


def _pack_tkey(
    classname: str, name: str, title: str, *, wide: bool = False, seek_pdir: int = 100
) -> bytes:
    """Pack a raw ROOT TKey header in either 32-bit or 64-bit wide layout."""
    version = 1004 if wide else 4
    names = b"".join(bytes([len(part)]) + part.encode("utf-8") for part in (classname, name, title))
    fixed = 34 if wide else 26
    keylen = fixed + len(names)
    head = struct.pack(">ihiIhh", keylen + 16, version, 16, 0, keylen, 2)
    seeks = struct.pack(">qq" if wide else ">ii", 256, seek_pdir)
    return head + seeks + names


# -- pycint/dialect.py & pycint/emit.py ------------------------------------------------


def test_unknown_library_constants_answer_none() -> None:
    assert _library_constant("ROOT::NoSuchOwnerE1::kMissing") is None
    assert _library_constant("ROOT::TFile::kNoSuchConstantE1") is None


def test_to_string_on_another_object_is_not_rewritten_as_value_printer() -> None:
    source = (
        "struct Printer { const char* ToString(const char* t, void* p) { return t; } };\n"
        'int t() { Printer p; int x = 1; p.ToString("int", &x); '
        'gInterpreter->ToString("int", &x); return 0; }\n'
    )
    emitted = translate(source, "to_string.C")
    assert "p.ToString(" in emitted
    assert "print_value(" in emitted


def test_unary_conditions_in_counted_tree_fill_masks_emit_elementwise_ops() -> None:
    negated = translate(_counted_program("t.Fill(); if (!(ev % 2)) { i = 0; } i += 2;"), "u1.C")
    signed = translate(_counted_program("t.Fill(); if (-ev == 0) { i = 0; } i -= 1;"), "u2.C")
    assert "masked_not(" in negated
    assert "(-ev)" in signed


# -- pycint/fill_loops.py --------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "t.Fill(); if (gRandom->Rndm()) { i = 0; } i++;",
        "t.Fill(); if (int z = ev) { i = 0; } i++;",
        "t.Fill(); ptr++;",
        "t.Fill(); if (ev == 0) { i++; } i++;",
        "t.Fill(); if (ev == 0) { i += 1; } i++;",
        "t.Fill(); arr[0] = 1;",
        "t.Fill(); i = i + ev;",
        "t.Fill(); i = -1;",
    ],
)
def test_counted_tree_fill_rejects_unsuitable_reset_and_step_forms(body: str) -> None:
    assert "fill_tree_counted" not in translate(_counted_program(body), "reject.C")


def test_counted_tree_fill_accepts_compound_add_subtract_and_negative_literal() -> None:
    emitted = translate(_counted_program("t.Fill(); i += 2; s -= -3;"), "compound.C")
    assert "fill_tree_counted(" in emitted


# -- pycint/library/loading.py & pycint/library/translate.py ---------------------------


def test_candidates_and_searched_skip_dangling_symlinks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dangling = tmp_path / f"broken{loading.SUFFIX}"
    dangling.symlink_to(tmp_path / "does_not_exist")
    rootmap = tmp_path / f"valid{loading.ROOTMAP_SUFFIX}"
    rootmap.write_text("[ libvalid ]\n", encoding="utf-8")
    monkeypatch.setattr(loading, "search_directories", lambda: [tmp_path])
    assert loading._candidates() == [dangling]
    found = loading._searched()
    assert len(found) == 1
    assert found[0][0] == str(rootmap.resolve())


def test_template_default_text_handles_literals_and_unsupported_expressions() -> None:
    here = Where("t.h", 1)
    assert _default_text(Literal(here, "int", 3, "int")) == "3"
    assert _default_text(Name(here, ["N"])) is None
    assert _default_text(None) is None


# -- pycint/runtime/{arrayfill,diags,ntuplefill,printing,treefill}.py ------------------


def test_exhausted_reader_array_fill_skips_loop_and_keeps_position(tmp_path: Path) -> None:
    path = str(tmp_path / "arr_empty.root")
    tracks = ROOT.std.vector["ROOT::Math::XYZTVector"]()
    with ROOT.TFile(path, "RECREATE"):
        made = ROOT.TTree("events", "")
        made.Branch("tracks", "std::vector<ROOT::Math::XYZTVector>", Cell(tracks))
        tracks.push_back(ROOT.Math.XYZTVector(1.0, 2.0, 3.0, 5.0))
        made.Fill()
        made.Write()
    with ROOT.TFile.Open(path) as handle:
        reader = ROOT.TTreeReader(handle.Get("events"))
        arr = ROOT.TTreeReaderArray["ROOT::Math::PxPyPzEVector"](reader, "tracks")
        h = ROOT.TH1F("h_arr_e1", "", 4, 0.0, 5.0)
        assert fill_reader_array_histograms(reader, arr, (h,), lambda v: ((v.Px(),),))
        assert fill_reader_array_histograms(reader, arr, (h,), lambda v: ((v.Px(),),))
        assert h.GetEntries() == 1


def test_test_support_type_resolves_classes_and_rejects_missing_names() -> None:
    assert _test_support_type("ROOT::TestSupport::FileRaii") is FileRaii
    assert _test_support_type("ROOT::TestSupport::_name") is None
    assert _test_support_type("Other::Name") is None


def test_exhausted_reader_histogram_fill_skips_read_and_keeps_position(tmp_path: Path) -> None:
    path = str(tmp_path / "scalar_empty.root")
    with ROOT.TFile(path, "RECREATE"):
        made = ROOT.TTree("events", "")
        val = np.zeros(1, dtype="f")
        made.Branch("x", val, "x/F")
        val[0] = 1.5
        made.Fill()
        made.Write()
    with ROOT.TFile.Open(path) as handle:
        reader = ROOT.TTreeReader(handle.Get("events"))
        rv = ROOT.TTreeReaderValue["float"](reader, "x")
        h = ROOT.TH1F("h_val_e1", "", 4, 0.0, 4.0)
        assert fill_reader_histogram(reader, h, rv)
        assert fill_reader_histogram(reader, h, rv)
        assert h.GetEntries() == 1


def test_value_printer_formats_strings_bytes_and_non_iterables() -> None:
    assert print_value("const char*", "hello").endswith("= hello")
    assert print_value("const char*", b"hi").endswith("= b'hi'")
    assert print_value("double", 3.5).endswith("= 3.5")


def test_treefill_masks_combine_boolean_arrays() -> None:
    left = np.array([True, False, True])
    right = np.array([True, True, False])
    assert masked_and(left, right).tolist() == [True, False, False]
    assert masked_or(left, right).tolist() == [True, True, True]
    assert masked_not(left).tolist() == [False, True, False]


def test_treefill_rejects_invalid_trees_and_branches(tmp_path: Path) -> None:
    cell = Cell(1)
    plan = ((cell, None, None, "add", 1),)
    assert fill_tree_counted(object(), 2, range(2), plan) is None
    path = str(tmp_path / "nonplain.root")
    with ROOT.TFile(path, "RECREATE"):
        nonplain = ROOT.TTree("np", "")
        buf = np.zeros(1, dtype="i")
        nonplain.Branch("x", buf, "x/I")
        assert fill_tree_counted(nonplain, 2, range(2), plan) is None
        nonplain.Fill()
        nonplain.Write()
    with ROOT.TFile.Open(path) as handle:
        assert fill_tree_counted(handle.Get("np"), 2, range(2), plan) is None


def test_treefill_rejects_unknown_duplicate_range_and_ref_branch(tmp_path: Path) -> None:
    with ROOT.TFile(str(tmp_path / "guards.root"), "RECREATE"):
        tree = ROOT.TTree("t", "")
        cell = Cell(1)
        tree.Branch("x", cell, "x/I")
        one = (cell, None, None, "add", 1)
        assert fill_tree_counted(tree, 2, range(2), ((Cell(0), None, None, "add", 1),)) is None
        assert fill_tree_counted(tree, 2, range(2), (one, one)) is None
        assert fill_tree_counted(tree, 2, [0, 1], (one,)) is None
        assert fill_tree_counted(tree, 2, range(3), (one,)) is None
        tree._ref_branch = object()
        assert fill_tree_counted(tree, 2, range(2), (one,)) is None


def test_treefill_handles_reset_only_step_and_zero_length_runs(tmp_path: Path) -> None:
    path = str(tmp_path / "reset_only.root")
    with ROOT.TFile(path, "RECREATE"):
        tree = ROOT.TTree("t", "")
        cell = Cell(1)
        tree.Branch("x", cell, "x/I")
        rule = TreeWritePlan(cell, reset=lambda ev: ev == 0, reset_to=5, step=None, step_by=None)
        plan = ((rule.cell, rule.reset, rule.reset_to, rule.step, rule.step_by),)
        result = fill_tree_counted(tree, 3, range(3), plan)
        assert result == (5,)
        tree.Write()


# -- pyroot/__init__.py & pyroot/core/buffers.py ---------------------------------------


def test_xxh3_64bits_hashes_strings_arrays_cells_and_refuses_unknown_memory() -> None:
    assert ROOT.XXH3_64bits("hello", 5) == int(xxh3_64(b"hello"))
    raw = np.array([1, 2, 3, 4], dtype=np.uint8)
    assert ROOT.XXH3_64bits(raw, 4) == int(xxh3_64(raw.tobytes()))
    held = Cell(np.array([1, 2, 3, 4], dtype=np.uint8))
    assert ROOT.XXH3_64bits(held, 4) == int(xxh3_64(raw.tobytes()))
    with pytest.raises(UnsupportedFeatureError):
        ROOT.XXH3_64bits(object(), 4)


def test_buffer_get_current_returns_memoryview_without_element_dtype() -> None:
    buf = ROOT.TBufferFile(ROOT.TBuffer.kWrite)
    buf.WriteInt(42)
    buf.SetBufferOffset(0)
    view = buf.GetCurrent()
    assert isinstance(view, memoryview)
    assert len(view) >= 4


# -- pyroot/core/declared.py -----------------------------------------------------------


def test_declared_methods_and_base_mapping_handle_overrides_and_missing_classes() -> None:
    source = (
        "struct CovBaseE1 { int x = 1; int f() { return x; } };\n"
        "struct CovDerivedE1 : CovBaseE1 { int f() { return x + 1; } };\n"
        "int main_e1() { CovDerivedE1 d; return d.f(); }\n"
    )
    run_source(source, "declared_e1.C")
    methods = declared.object_methods("CovDerivedE1")
    assert "f" in methods
    assert declared._by_declared_base("NoSuchCovClassE1", {"a": 1}) == {"a": 1}
    assert declared._by_declared_base("CovDerivedE1", {"CovBaseE1": {"x": 2}}) == {
        "CovBaseE1": {"x": 2}
    }


# -- pyroot/core/files.py --------------------------------------------------------------


def test_tkey_reads_small_and_wide_key_buffers_and_rejects_short_buffers() -> None:
    key = ROOT.TKey(128, 64, None)
    with pytest.raises(ValueError, match="26 bytes"):
        key.ReadKeyBuffer(b"short")
    small = _pack_tkey("TNamed", "obj", "title", wide=False, seek_pdir=100)
    for carrier in (small, np.frombuffer(small, dtype=np.uint8), list(small)):
        key.ReadKeyBuffer(carrier)
        assert (key.GetClassName(), key.GetName(), key.GetTitle()) == ("TNamed", "obj", "title")
        assert key.GetSeekPdir() == 100
    wide = _pack_tkey("TH1F", "wide_obj", "wide_title", wide=True, seek_pdir=500)
    key.ReadKeyBuffer(wide)
    assert key.GetClassName() == "TH1F"
    assert key.GetSeekPdir() == 500


def test_declared_object_can_be_read_back_while_file_is_still_open(tmp_path: Path) -> None:
    run_source("struct CovOpenReadE1 { int val = 7; };\n", "open_read_e1.C")
    cls = declared.find_class("CovOpenReadE1")
    assert cls is not None
    item = cls()
    with ROOT.TFile(str(tmp_path / "open_decl.root"), "RECREATE") as handle:
        handle.WriteObject(item, "stored")
        got = handle.Get("stored")
        assert got is not None
        assert got.val == 7


def test_implemented_detects_known_and_unknown_class_names() -> None:
    assert files._implemented("TFile") is True
    assert files._implemented("NoSuchImplementedClassE1") is False


# -- pyroot/core/graphs.py & pyroot/core/records.py ------------------------------------


def test_tgraph_merge_appends_points_from_other_graphs() -> None:
    merged = ROOT.TGraph()
    assert merged.Merge(None) == 0
    assert merged.Merge([]) == 0
    g1, g2 = ROOT.TGraph(), ROOT.TGraph()
    g1.SetPoint(0, 1.0, 2.0)
    g1.SetPoint(1, 3.0, 4.0)
    g2.SetPoint(0, 5.0, 6.0)
    assert merged.Merge([g1, g2]) == 3
    assert (merged.GetPointX(2), merged.GetPointY(2)) == (5.0, 6.0)


def test_records_serialise_tobjarray_with_vacant_slot_and_teventlist() -> None:
    arr = ROOT.TObjArray()
    arr.AddAt(ROOT.TObjString("second"), 1)
    ev = ROOT.TEventList("ev", "events")
    ev.Enter(3)
    ev.Enter(7)
    arr_rec = records.recorded(arr)
    ev_rec = records.recorded(ev)
    assert arr_rec.members[0] is None
    assert arr_rec.members[1] is not None
    assert ev_rec.classname == "TEventList"


# -- pyroot/core/reflection.py ---------------------------------------------------------


def test_template_instantiation_substitutes_parameters_and_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Generic:
        _cxx_layout_ = ("CovTplE1", ("Base<T>",), (("val", "U", "", ()),))

    class _Inner:
        _cxx_layout_ = ("CovTplE1::Inner", (), (("elem", "T", "", ()),))

    class _NoLayout:
        pass

    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovTplE1", (["T", "U"], [None, "double"]))
    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovReqE1", (["T", "U"], [None, None]))
    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovMissE1", (["T"], [None]))
    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovNoLayoutE1", (["T"], [None]))
    monkeypatch.setitem(declared.DECLARED, "CovTplE1", _Generic)
    monkeypatch.setitem(declared.DECLARED, "CovTplE1::Inner", _Inner)
    monkeypatch.setitem(declared.DECLARED, "CovNoLayoutE1", _NoLayout)
    for key in ("CovTplE1<int>", "CovTplE1<int>::Inner", "CovNoLayoutE1<int>"):
        reflection._INSTANCES.pop(key, None)

    assert reflection.instantiated_class("PlainName") is None
    made = reflection.instantiated_class("CovTplE1<int>")
    assert made is not None
    assert reflection.instantiated_class("CovTplE1<int>") is made
    assert made._cxx_layout_ == (
        "CovTplE1<int,double>",
        ("Base<int>",),
        (("val", "double", "", ()),),
    )
    nested = reflection.instantiated_class("CovTplE1<int>::Inner")
    assert nested is not None
    assert nested._cxx_layout_[2][0][1] == "int"
    assert reflection._substituted_class(_NoLayout, "CovNoLayoutE1<int>", {"T": "int"}) is _NoLayout
    for key in ("CovTplE1<int>", "CovTplE1<int>::Inner", "CovNoLayoutE1<int>"):
        reflection._INSTANCES.pop(key, None)


def test_template_instantiation_rejects_invalid_arities_and_missing_generics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovTplE1", (["T", "U"], [None, "double"]))
    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovReqE1", (["T", "U"], [None, None]))
    monkeypatch.setitem(reflection.TEMPLATE_PARAMETERS, "CovMissE1", (["T"], [None]))
    assert reflection.instantiated_class("CovTplE1<int,float,long>") is None
    assert reflection.instantiated_class("CovReqE1<int>") is None
    assert reflection.instantiated_class("CovMissE1<int>") is None
    assert reflection._written(123, {"T": "int"}) == 123
    assert reflection._written("T", {}) == "T"
    assert reflection._bindings([("CovTplE1", ["int", "float", "long"])]) == {}


def test_tclass_get_data_member_offset_uses_declared_and_class_offsets() -> None:
    run_source("struct CovOffsetE1 { int a; double b; };\n", "offset_e1.C")
    assert ROOT.TClass.GetClass("CovOffsetE1").GetDataMemberOffset("a") == 0
    assert ROOT.TClass.GetClass("TBasket").GetDataMemberOffset("fIOBits") >= 0
    assert ROOT.TClass("NoSuchOffsetClassE1").GetDataMemberOffset("x") == 0


# -- pyroot/core/system.py -------------------------------------------------------------


def test_internal_namespace_helpers_and_lazy_attribute_resolution(tmp_path: Path) -> None:
    tpath = str(tmp_path / "sys_tree.root")
    with ROOT.TFile(tpath, "RECREATE"):
        tree = ROOT.TTree("t", "")
        val = np.zeros(1, dtype="i")
        tree.Branch("x", val, "x/I")
        tree.Fill()
        tree.Write()
    with ROOT.TFile.Open(tpath) as handle:
        assert ROOT.Internal.TreeUtils.GetFileNamesFromTree(handle.Get("t")) == [tpath]
    assert _Internal.GetRenormalizedTypeName("int") == "std::int32_t"

    npath = str(tmp_path / "sys_ntuple.root")
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("n")
    with ROOT.RNTupleWriter.Recreate(model, "nt", npath) as writer:
        writer.Fill()
    with ROOT.TFile.Open(npath) as handle:
        ROOT.Internal.BrowseRNTuple(handle.Get("nt"), ROOT.TBrowser())

    fresh = _Internal()
    assert fresh.RPageSource is not None
    assert fresh.TTreeReaderValueBase is not None
    assert fresh.RSlotStack is not None
    with pytest.raises(AttributeError):
        _ = fresh.NoSuchInternalAttrE1


# -- pyroot/core/tiofeatures.py & pyroot/core/uuids.py ---------------------------------


def test_tiofeatures_sets_clears_and_prints_supported_bits(
    capsys: pytest.CaptureFixture[str],
) -> None:
    feat = ROOT.TIOFeatures()
    assert feat.GetFeatures() == 0
    assert repr(feat) == "<TIOFeatures 0x00>"
    feat.Print()
    assert capsys.readouterr().out == "TIOFeatures{}\n"
    assert feat.Set("kGenerateOffsetMap") is True
    assert feat.Test(1) is True
    assert feat.Test("kGenerateOffsetMap") is True
    feat.Print()
    assert capsys.readouterr().out == "TIOFeatures{kGenerateOffsetMap}\n"
    feat.Clear(1)
    assert feat.GetFeatures() == 0
    assert feat.Test(1) is False


def test_tiofeatures_reports_unknown_bits_and_names() -> None:
    feat = ROOT.TIOFeatures()
    assert feat.Set(2) is False
    assert feat.Set("kNoSuchFeature") is True
    assert feat.Test(2) is False
    feat.Clear(2)
    assert feat.GetFeatures() == 0


def test_tuuid_set_uuid_replaces_value() -> None:
    uid = ROOT.TUUID()
    uid.SetUUID("12345678-1234-4321-8765-123456789abc")
    assert uid.AsString() == "12345678-1234-4321-8765-123456789abc"


# -- pyroot/graphics/browser.py & pyroot/graphics/padread.py ---------------------------


def test_tbrowser_imp_methods_and_custom_implementation_callbacks() -> None:
    base = ROOT.TBrowserImp()
    assert base.Add(None, "x", 0) is None
    base.SetStatusText("ready", 1)
    assert base.GetStatusText() == "ready"
    assert base.GetName() == "TBrowserImp"
    assert base.InheritsFrom("TBrowserImp")
    assert base.InheritsFrom(ROOT.TNamed("TBrowserImp", ""))
    assert not base.InheritsFrom("TObject")

    seen: list[tuple[Any, str, int]] = []

    class _CustomImp(ROOT.TBrowserImp):
        def Add(self, obj: Any = None, name: Any = "", check: int = 0) -> None:
            seen.append((obj, str(name), int(check)))

    browser = ROOT.TBrowser("b_e1", "title", _CustomImp())
    item = ROOT.TNamed("entry", "desc")
    browser.Add(item, "shown", 1)
    assert (item, "shown", 1) in seen


def test_canvas_read_back_from_open_writable_file(tmp_path: Path) -> None:
    with ROOT.TFile(str(tmp_path / "open_canvas.root"), "RECREATE") as handle:
        canvas = ROOT.TCanvas("c_e1", "c_e1", 200, 150)
        canvas.Write("c_e1")
        got = handle.Get("c_e1")
        assert isinstance(got, ROOT.TCanvas)
