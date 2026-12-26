"""Tests for Meta descriptors, dictionary/rootmap generation, and PyROOT/cppyy bindings."""

from __future__ import annotations

import types
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cli import main as cli_main
from xrdroot.pycint.library import build_dictionary, load
from xrdroot.pycint.library.build import _aclic_selected, build_aclic
from xrdroot.pycint.library.loading import load_library, parse_rootmap, unload
from xrdroot.pycint.library.manifest import generate_rootmap, read, write_rootmap
from xrdroot.pycint.library.selection import selection_metadata
from xrdroot.pyroot.core.objects import SetOwnership, get_ownership
from xrdroot.pyroot.core.rangecast import _bit_index, _class_status_bits, _hierarchy_names
from xrdroot.pyroot.core.reflection import (
    LOADED_CLASSES,
    TClass,
    TClassTable,
    TListOfFunctions,
)
from xrdroot.pyroot.core.troot import _ENUMS, TEnum


def test_python_ownership_tracks_weakref_and_non_weakref_objects() -> None:
    obj = ROOT.TObject()
    assert obj.__python_owns__ is True
    obj.__python_owns__ = False
    assert obj.__python_owns__ is False
    SetOwnership(obj, True)
    assert get_ownership(obj) is True

    plain = object()
    assert get_ownership(plain) is True
    SetOwnership(plain, False)
    assert get_ownership(plain) is False

    canvas = ROOT.TCanvas("c_own_test", "title", 200, 150)
    assert canvas.__python_owns__ is False
    canvas.__python_owns__ = True
    assert canvas.__python_owns__ is True
    canvas.Close()


def test_root_namespace_exposes_get_root() -> None:
    assert ROOT.ROOT.GetROOT() is ROOT.gROOT


def test_histogram_and_graph2d_directory_attachment_updates_ownership() -> None:
    d1 = ROOT.TMemFile("mem_dir_1.root", "RECREATE")
    d2 = ROOT.TMemFile("mem_dir_2.root", "RECREATE")
    bare = object()

    class _Proxy:
        def __real__(self) -> Any:
            return d2

    h1 = ROOT.TH1D("h_own_test", "h", 4, 0.0, 4.0)
    h1.SetDirectory(d1)
    assert h1.GetDirectory() is d1 and h1.__python_owns__ is False
    h1.SetDirectory(ROOT.nullptr)
    assert h1.GetDirectory() is None and h1.__python_owns__ is True

    g2 = ROOT.TGraph2D(4)
    g2.SetDirectory(d1)
    assert g2.GetDirectory() is d1 and g2.__python_owns__ is False
    g2.SetDirectory(_Proxy())
    assert g2.GetDirectory() is d2
    g2.SetDirectory(bare)
    g2.SetDirectory(None)
    assert g2.GetDirectory() is None and g2.__python_owns__ is True
    d1.Close()
    d2.Close()


def test_efficiency_and_entrylist_directory_attachment_updates_ownership() -> None:
    d1 = ROOT.TMemFile("mem_dir_3.root", "RECREATE")
    bare = object()

    eff = ROOT.TEfficiency(ROOT.TH1D("hp_e", "", 4, 0, 4), ROOT.TH1D("ht_e", "", 4, 0, 4))
    assert eff.GetDirectory() is None
    eff.SetDirectory(d1)
    assert eff.GetDirectory() is d1 and eff.__python_owns__ is False
    eff.SetDirectory(bare)
    eff.SetDirectory(ROOT.nullptr)
    assert eff.GetDirectory() is None and eff.__python_owns__ is True

    elist = ROOT.TEntryList("el_own", "el")
    assert elist.GetDirectory() is None
    elist.SetDirectory(d1)
    assert elist.GetDirectory() is d1 and get_ownership(elist) is False
    elist.SetDirectory(bare)
    elist.SetDirectory(None)
    assert elist.GetDirectory() is None and get_ownership(elist) is True
    d1.Close()


def test_rdf_script_callable_signature_validation_checks_non_fundamental_columns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("xrdroot.pyroot.core.messages.PYROOT_SCRIPT", True)
    df = ROOT.RDataFrame(2).Define("v", "ROOT::Math::PtEtaPhiMVector(1, 2, 3, 4)")
    with pytest.raises(TypeError, match="Cannot infer Numba signature"):
        df.Define("m", lambda x: x.M(), ["v"])

    df_ok = ROOT.RDataFrame(2).Define("r", "ROOT::VecOps::RVec<int>({1, 2})")
    out = df_ok.Define("r2", lambda v: v * v, ["r"]).Take["RVec<int>"]("r2").GetValue()[0]
    assert list(out) == [1, 4]

    def tagged(x: Any) -> Any:
        return x

    tagged.numba_func = object()  # type: ignore[attr-defined]
    assert df.Define("kept", tagged, ["v"]) is not None

    df_plain = ROOT.RDataFrame(2).Define("n", "2")
    assert df_plain.Define("n2", lambda x: x + 1, ["n"]).Max("n2").GetValue() == 3
    assert df_plain.Define("c0", lambda: 7, []).Max("c0").GetValue() == 7


def test_underlying_type_trait_and_signed_enum_underlying_codes() -> None:
    ROOT.gInterpreter.Declare(
        "enum E_SC : signed char { kSC };\n"
        "enum class E_L64 : Long64_t { kL64 };\n"
        "enum class E_I16 : int16_t { kI16 };\n"
    )
    assert ROOT.TEnum.GetEnum("E_SC").GetUnderlyingType() == ROOT.kChar_t
    assert ROOT.TEnum.GetEnum("E_L64").GetUnderlyingType() == ROOT.kLong64_t
    assert ROOT.TEnum.GetEnum("E_I16").GetUnderlyingType() == ROOT.kShort_t
    assert ROOT.std.underlying_type.type["int"].ClassName() == "unsigned int"
    assert ROOT.std.underlying_type.type["short"].ClassName() == "short"
    assert ROOT.std.underlying_type["E_I16"].type.ClassName() == "short"

    _ENUMS["E_BadZero"] = TEnum("E_BadZero", (), "", 0, False, "")
    try:
        assert ROOT.std.underlying_type["E_BadZero"].type.ClassName() == "E_BadZero"
    finally:
        _ENUMS.pop("E_BadZero", None)


def test_status_bits_checker_helpers_handle_masks_and_diamond_bases() -> None:
    assert _bit_index(0) is None
    assert _bit_index(3) is None
    assert _bit_index(1 << 24) is None
    assert _bit_index(1 << 13) == 13

    _ENUMS["MaskHolder::EStatusBits"] = TEnum(
        "EStatusBits", [("kMask", 0x3), ("kBit15", 1 << 15)], "", 3, False, "MaskHolder"
    )
    try:
        assert _class_status_bits("MaskHolder") == {15: "kBit15"}
    finally:
        _ENUMS.pop("MaskHolder::EStatusBits", None)

    class _FakeBase:
        def __init__(self, target: Any) -> None:
            self._target = target

        def GetClassPointer(self) -> Any:
            return self._target

    class _FakeClass:
        def __init__(self, name: str, bases: list[Any]) -> None:
            self._name = name
            self._bases = bases

        def GetName(self) -> str:
            return self._name

        def GetListOfBases(self) -> list[Any]:
            return self._bases

    root_cls = _FakeClass("Base", [])
    dup = _FakeClass("Derived", [_FakeBase(None), _FakeBase(root_cls), _FakeBase(root_cls)])
    assert _hierarchy_names(dup) == ["Base", "Derived"]


def test_status_bits_checker_detects_clean_and_overlapping_classes() -> None:
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("TObject") is True
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("TNamed") is True
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("int") is True
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check(TClass.GetClass("TObject")) is True

    # A bit a class repeats on purpose is not a report: TStreamerElement's kHasRange and
    # kDoNotDelete both repeat a TObject bit, and ROOT names them in EStatusBitsDupExceptions.
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("TStreamerElement") is True

    ROOT.gInterpreter.Declare(
        "struct StatusOverlapDemo : public TObject {\n"
        "  enum EStatusBits { kOverlap13 = BIT(13) };\n"
        "};\n"
    )
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("StatusOverlapDemo") is False


def test_the_status_bits_checker_words_a_duplicate_the_way_root_does(capsys) -> None:
    ROOT.gInterpreter.Declare(
        "struct StatusOverlapWorded : public TObject {\n"
        "  enum EStatusBits { kOverlap13 = BIT(13) };\n"
        "};\n"
    )

    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("StatusOverlapWorded") is False
    printed = capsys.readouterr().err
    assert (
        "Error in <TStatusBitsChecker>: In StatusOverlapWorded class hierarchy, "
        "there are duplicates bits:" in printed
    )
    assert "   Bit  13 used in StatusOverlapWorded as kOverlap13" in printed
    assert "   Bit  13 used in TObject as kInvalidObject" in printed


def test_a_class_that_names_its_repeat_bit_in_the_exceptions_enum_is_not_reported(capsys) -> None:
    """``EStatusBitsDupExceptions`` is honoured constant by constant, and is found in the same
    table ``EStatusBits`` comes from: ROOT's own ``TStreamerElement`` declares its two
    deliberate repeats that way, and a class that does the same is checked clean while its
    bit is still registered against it."""
    ROOT.gInterpreter.Declare(
        "struct StatusDupNamed : public TObject {\n"
        "  enum EStatusBits { kRepeat13 = BIT(13) };\n"
        "  enum EStatusBitsDupExceptions { kRepeat13 = BIT(13) };\n"
        "};\n"
    )

    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("StatusDupNamed", True) is True
    printed = capsys.readouterr().out
    assert "Bit  13 declared in StatusDupNamed as kRepeat13" in printed
    assert "Bit  13 declared in TObject as kInvalidObject" in printed


def test_a_verbose_status_bits_check_prints_every_bit_of_the_hierarchy(capsys) -> None:
    assert ROOT.ROOT.Detail.TStatusBitsChecker.Check("TStreamerElement", True) is True
    assert capsys.readouterr().out == (
        "Bit   0 declared in TObject as kCanDelete\n"
        "Bit   3 declared in TObject as kMustCleanup\n"
        "Bit   4 declared in TObject as kIsReferenced\n"
        "Bit   5 declared in TObject as kHasUUID\n"
        "Bit   6 declared in TStreamerElement as kHasRange\n"
        "Bit   6 declared in TObject as kCannotPick\n"
        "Bit   8 declared in TObject as kNoContextMenu\n"
        "Bit   9 declared in TStreamerElement as kCache\n"
        "Bit  10 declared in TStreamerElement as kRepeat\n"
        "Bit  11 declared in TStreamerElement as kRead\n"
        "Bit  12 declared in TStreamerElement as kWrite\n"
        "Bit  13 declared in TStreamerElement as kDoNotDelete\n"
        "Bit  13 declared in TObject as kInvalidObject\n"
        "Bit  14 declared in TStreamerElement as kWholeObject\n"
        "Bit  21 declared in TStreamerElement as kWarned\n"
    )


def test_checking_all_classes_gives_each_hierarchy_a_register_of_its_own(
    monkeypatch, capsys
) -> None:
    # The dictionary table is walked by name and every class it answers is checked; two
    # unrelated classes may claim one bit, so a fresh Registry per class is what makes ROOT's
    # whole-table check come back clean.
    asked: list[str] = []
    real = TClass.GetClass

    def noted(name: Any, load: bool = True, silent: bool = False) -> Any:
        asked.append(str(name))
        return None if str(name) == "NoSuchClassInAnyTable" else real(name, load, silent)

    monkeypatch.setattr(TClass, "GetClass", staticmethod(noted))
    monkeypatch.setattr(
        TClassTable,
        "GetTable",
        staticmethod(lambda: ["TObject", "NoSuchClassInAnyTable", "TStreamerElement"]),
    )
    assert ROOT.ROOT.Detail.TStatusBitsChecker.CheckAllClasses() is True
    assert asked == ["TObject", "NoSuchClassInAnyTable", "TStreamerElement"]
    assert capsys.readouterr().out == ""


def test_checking_all_classes_reports_the_one_hierarchy_that_duplicates_a_bit(
    monkeypatch,
) -> None:
    ROOT.gInterpreter.Declare(
        "struct StatusOverlapEverywhere : public TObject {\n"
        "  enum EStatusBits { kOverlap4 = BIT(4) };\n"
        "};\n"
    )

    monkeypatch.setattr(
        TClassTable,
        "GetTable",
        staticmethod(lambda: ["TObject", "StatusOverlapEverywhere"]),
    )
    assert ROOT.ROOT.Detail.TStatusBitsChecker.CheckAllClasses() is False


def test_tclass_cansplit_stl_size_and_list_of_functions() -> None:
    assert TClass.GetClass("std::deque<int>").GetClassSize() == 48
    assert TClass.GetClass("std::vector<double>").GetClassSize() == 24
    assert TClass.GetClass("TH1D").CanSplit() is False

    ROOT.gInterpreter.Declare("class DerivedFromHist : public TH1D { int x = 0; };")
    assert TClass.GetClass("DerivedFromHist").CanSplit() is False
    assert TClass.GetClass("TObject").CanSplit() is True

    ROOT.gInterpreter.Declare("struct FuncListBox { int ping() { return 1; } };")
    methods = TClass.GetClass("FuncListBox").GetListOfMethods()
    assert isinstance(methods, TListOfFunctions)
    pings = methods.GetListForObject("ping")
    assert pings is not None and pings.GetSize() >= 1
    assert methods.GetListForObject("no_such_method") is None


def test_the_interpreters_error_code_is_a_class_of_its_own_as_in_pyroot() -> None:
    assert ROOT.TInterpreter.EErrorCode is not int
    assert issubclass(ROOT.TInterpreter.EErrorCode, int)
    assert ROOT.TInterpreter.EErrorCode.kProcessing == ROOT.TInterpreter.kProcessing == 99
    assert ROOT.TInterpreter.EErrorCode.kNoError == 0


def test_tclass_typeid_double32_lookup_precedence() -> None:
    class _FakeTypeInfo:
        def __init__(self, spelled: str) -> None:
            self._spelled = spelled

    d32_name = "ROOT::Math::LorentzVector<ROOT::Math::PtEtaPhiM4D<Double32_t> >"
    d64_name = "ROOT::Math::LorentzVector<ROOT::Math::PtEtaPhiM4D<double> >"
    LOADED_CLASSES.pop(d32_name, None)
    LOADED_CLASSES.pop(d64_name, None)
    cl32 = TClass.GetClass(d32_name)
    assert TClass.GetClass(_FakeTypeInfo(d64_name)) == cl32
    cl64 = TClass.GetClass(d64_name)
    assert TClass.GetClass(_FakeTypeInfo(d64_name)) == cl64

    other_name = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzM4D<double> >"
    LOADED_CLASSES.pop(other_name, None)
    assert TClass.GetClass(_FakeTypeInfo(other_name)).GetName() == other_name


def test_selection_metadata_parses_linkdef_and_xml_rules(tmp_path: Path) -> None:
    linkdef = tmp_path / "MainLinkDef.h"
    linkdef.write_text(
        "#pragma link off all globals;\n"
        "#pragma link off class demo_ns::Dropped;\n"
        "#pragma link C++ function helper;\n"
        "#pragma link C++ class demo_ns::*;\n"
        "#pragma link C++ options=version(4) class demo_ns::Kept+-!;\n"
        "#pragma link C++ class PlainMeta;\n",
        encoding="utf-8",
    )
    attrs, excluded = selection_metadata(linkdef, None)
    assert excluded == {"demo_ns::Dropped"}
    assert attrs["demo_ns::Kept"]["ClassVersion"] == "4"
    assert "PlainMeta" not in attrs

    sel_xml = tmp_path / "selection.xml"
    sel_xml.write_text(
        '<lcgdict>\n'
        '  <class name="demo_ns::Kept" id="abc">\n'
        '    <field name="tmp" transient="true"/>\n'
        '  </class>\n'
        '  <exclusion><class name="demo_ns::Dropped"/><class pattern="Skip*"/></exclusion>\n'
        '</lcgdict>\n',
        encoding="utf-8",
    )
    xml_attrs, xml_excl = selection_metadata(None, sel_xml)
    assert xml_excl == {"demo_ns::Dropped"}
    assert xml_attrs["demo_ns::Kept"]["id"] == "abc"
    assert xml_attrs["__transient__"]["fields"] == "tmp"

    plain_xml = tmp_path / "plain_sel.xml"
    plain_xml.write_text('<lcgdict><class name="PlainMeta"/></lcgdict>\n', encoding="utf-8")
    assert selection_metadata(None, plain_xml) == ({}, set())
    assert selection_metadata(None, None) == ({}, set())


def test_dictionary_rootmap_generation_and_aclic_header_selection(tmp_path: Path) -> None:
    (tmp_path / "AuxOnly.h").write_text("struct AuxOnly { int a; };\n", encoding="utf-8")
    hdr = tmp_path / "MainBox.h"
    hdr.write_text(
        '#include "AuxOnly.h"\n'
        "namespace demo_ns { struct Kept { int x; int tmp; }; }\n"
        "struct PlainMeta { int z; };\n"
        "enum DemoColor { kRed = 1 };\n"
        "typedef demo_ns::Kept KeptAlias;\n",
        encoding="utf-8",
    )
    sel_xml = tmp_path / "plain_sel.xml"
    sel_xml.write_text('<lcgdict><class name="PlainMeta"/></lcgdict>\n', encoding="utf-8")

    rmap_path = tmp_path / "libMainBox.rootmap"
    built = build_dictionary("MainBox", [hdr], selection=sel_xml, out=tmp_path,
                             rootmap_file=rmap_path)
    assert parse_rootmap(rmap_path.read_text(encoding="utf-8"))["demo_ns"] == "libMainBox.so"

    lib = read(built)
    assert lib is not None
    lib.enums.append({"name": ""})
    rmap_text = generate_rootmap(lib)
    assert "[ libMainBox.so ]" in rmap_text and "enum DemoColor" in rmap_text
    assert write_rootmap(lib, tmp_path / "sub").name == "sub"
    (tmp_path / "dir_out").mkdir()
    assert write_rootmap(lib, tmp_path / "dir_out").name == "libMainBox.rootmap"

    cli_rmap = tmp_path / "cli_out.rootmap"
    args = ["build", "dictionary", "--name", "MainBoxCli", "--selection", str(sel_xml),
            "--out", str(tmp_path), "--rootmap-file", str(cli_rmap), str(hdr)]
    assert cli_main(args) == 0 and cli_rmap.is_file()
    assert load(str(built)) == 0
    unload(str(built))


def test_aclic_selects_macro_local_classes_over_included_headers(tmp_path: Path) -> None:
    (tmp_path / "IncOnly.h").write_text("struct IncOnly { int a; };\n", encoding="utf-8")
    hdr = tmp_path / "TopOnly.h"
    hdr.write_text('#include "IncOnly.h"\nstruct TopOnly { int b; };\n', encoding="utf-8")
    aclic_lib = build_aclic(hdr, "TopOnly_h", tmp_path)
    assert "IncOnly" not in aclic_lib.selected
    assert "TopOnly" in aclic_lib.selected

    standalone = tmp_path / "Solo.h"
    standalone.write_text("struct Solo { int k; };\n", encoding="utf-8")
    assert build_aclic(standalone, "Solo_h", tmp_path).selected == []
    solo_decl = type("D", (), {"classes": ["Solo"]})()
    assert _aclic_selected("struct Solo { int k; };\n", solo_decl) == []


def test_aclic_selects_a_linked_template_instance_and_gives_it_streamer_info(
    tmp_path: Path,
) -> None:
    macro = tmp_path / "box.C"
    macro.write_text(
        "template <int N> struct Box { int value; };\n#pragma link C++ class Box<3>+;\n",
        encoding="utf-8",
    )
    built = build_aclic(macro, "Box_h", tmp_path)
    assert "Box<3>" in built.selected
    load_library(built)
    found = TClass.GetClass("Box<3>")
    assert found is not None
    info = found.GetStreamerInfo()
    assert info is not None and info.GetNelement() == 0


def test_cpycppyy_type_and_scope_checks() -> None:
    api = cppyy.gbl.CPyCppyy
    assert ROOT.CPyCppyy is api

    class _CppBound:
        __cpp_name__ = "CppBound"

    class _Sub(_CppBound):
        pass

    class _ScopeObj:
        __cpp_name__ = "NsObj"

    def _identity(arg: Any, *_: Any) -> Any:
        return arg

    assert api.Scope_Check(_CppBound) is True
    assert api.Scope_CheckExact(_CppBound) is False
    assert api.Scope_CheckExact(_Sub) is False
    assert api.Scope_CheckExact(_ScopeObj()) is True
    assert api.Scope_CheckExact(types.ModuleType("plain_mod")) is False
    assert api.Scope_CheckExact(cppyy.interop._NamespaceModule("x", object(), "", _identity))
    assert api.Object_IsInstance(_CppBound(), _CppBound) is True


def test_cpycppyy_sequence_and_callable_checks() -> None:
    api = cppyy.gbl.CPyCppyy
    assert api.Sequence_Check([1, 2]) is True
    assert api.Sequence_Check({"a": 1}) is False
    assert api.Sequence_Check({1, 2}) is False
    assert api.Sequence_Check(42) is False
    assert api.Callable_Check(len) is True


def test_cpycppyy_exec_eval_import_and_ownership(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = cppyy.gbl.CPyCppyy
    ns: dict[str, Any] = {}
    assert api.Exec("val = 6 * 7", ns) is True
    assert api.Eval("val + 1", ns) == 43
    assert api.Exec("x = 1") is True
    assert api.Eval("2 + 3") == 5
    assert api.Import("math").sqrt(9) == 3.0
    with pytest.raises(ImportError):
        api.Import("123-bad")

    item = ROOT.TObject()
    assert cppyy._backend.GetOwnership(item) is True
    cppyy._backend.SetOwnership(item, False)
    assert cppyy._backend.GetOwnership(item) is False
    assert item.__python_owns__ is False

    monkeypatch.setattr("xrdroot.plugins.lookup", lambda name: None)
    with pytest.raises(AttributeError):
        _ = ROOT.CPyCppyy


def test_cppyy_ll_low_level_views_array_new_and_malloc() -> None:
    view = cppyy.ll.array_new["int"](6)
    assert isinstance(view, cppyy.ll.LowLevelView)
    assert view.typecode == np.dtype("int32").char and view.itemsize == 4
    assert view.shape == (6,) and len(view) == 6
    assert "data" in view.__array_interface__
    view[0] = 99
    assert view[0] == 99 and list(view[:2]) == [99, 0]
    view.reshape((2, 3))
    assert view.shape == (2, 3)

    direct = cppyy.ll.array_new("double", 3)
    assert len(direct) == 3
    cppyy.ll.array_delete(direct)

    raw = cppyy.ll.malloc(8)
    typed = cppyy.ll.malloc["double"](4)
    assert raw.itemsize == 1 and len(raw) == 8
    assert typed.itemsize == 8 and len(typed) == 4
    cppyy.ll.free(typed)
    cppyy.ll.free(raw)
