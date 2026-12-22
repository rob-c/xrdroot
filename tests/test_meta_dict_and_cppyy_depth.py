"""Tests for LinkDef/genreflex selection parsing, Meta reflection depth, cppyy, and Numba."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pycint.library import build, checks, loading, manifest, selection
from xrdroot.pyroot import numbadeclare
from xrdroot.pyroot.core import interpmeta, reflection, troot


def test_parse_linkdef_handles_options_flags_and_all_pragma_kinds() -> None:
    linkdef = """
    #pragma link off all globals;
    #pragma link off all classes;
    #pragma link C++ nestedclasses;
    #pragma link C++ nestedtypedefs;
    #pragma link C++ options=version(3) class MyNs::Hit+!;
    #pragma link C++ class Legacy-;
    #pragma link C++ function helper(int);
    #pragma link C++ global gCounter;
    #pragma link C++ defined_in "include/MyHit.h";
    #pragma link C++ ;
    """
    rules = selection.parse_linkdef(linkdef)
    kinds = [r.kind for r in rules]
    assert kinds == [
        "all",
        "all",
        "nestedclasses",
        "nestedtypedefs",
        "class",
        "class",
        "function",
        "global",
        "defined_in",
    ]
    hit, legacy, defined = rules[4], rules[5], rules[8]
    assert (
        rules[0].off,
        rules[2].name,
        hit.name,
        hit.version,
        hit.streamer_v3,
        hit.no_input_operator,
        legacy.no_streamer,
        defined.name,
    ) == (True, "", "MyNs::Hit", 3, True, True, True, "include/MyHit.h")


def test_parse_selection_xml_separates_selected_excluded_and_transient_fields() -> None:
    xml_doc = """
    <lcgdict>
      <!-- comment ignored -->
      <class name="Track" id="ABC">
        <field name="fCache" transient="true"/>
        <field name="fPt" transient="false"/>
      </class>
      <function name="calc"/>
      <variable name="gScale"/>
      <exclusion>
        <class name="InternalHelper"/>
      </exclusion>
    </lcgdict>
    """
    parsed = selection.parse_selection_xml(xml_doc)
    sel_tags = [(e["tag"], e["attributes"].get("name")) for e in parsed["selected"]]
    exc_tags = [(e["tag"], e["attributes"].get("name")) for e in parsed["excluded"]]
    assert (sel_tags, exc_tags, parsed["transient"]) == (
        [
            ("class", "Track"),
            ("field", "fCache"),
            ("field", "fPt"),
            ("function", "calc"),
            ("variable", "gScale"),
        ],
        [("class", "InternalHelper")],
        ["fCache"],
    )


def test_meta_tdatatype_tmethodarg_tprotoclass_tenum_and_tglobal() -> None:
    dt = reflection.TDataType.GetDataType(3)
    assert dt is not None
    assert (dt.Property(), dt.AsString(42), dt.AsString(Cell(99, "int"))) == (
        reflection.kIsFundamental,
        "42",
        "99",
    )

    arg_full = reflection.TMethodArg("const std::string& = \"x\"")
    arg_ptr = reflection.TMethodArg("int*")
    arg_plain = reflection.TMethodArg("double")
    expected_full_bits = reflection.kIsConstant | reflection.kIsReference | reflection.kIsDefault
    assert (
        arg_full.GetFullTypeName(),
        arg_full.GetTypeName(),
        arg_full.GetDefault(),
        arg_full.Property(),
        arg_ptr.Property(),
        arg_plain.GetDefault(),
        arg_plain.GetTypeNormalizedName(),
    ) == (
        "const std::string&",
        "std::string",
        '"x"',
        expected_full_bits,
        reflection.kIsPointer,
        "",
        "double",
    )

    cl = ROOT.TClass.GetClass("TNamed")
    proto = reflection.TProtoClass(cl)
    proto_named = reflection.TProtoClass("TNamed")
    proto_empty = reflection.TProtoClass()
    target_cl = reflection.TClass("TNamed")
    assert (
        proto.GetClassName(),
        proto.GetClassVersion(),
        proto.GetListOfDataMembers().GetEntries() >= 0,
        proto.GetListOfBaseClasses().GetEntries() >= 0,
        proto.FillTClass(target_cl),
        proto.FillTClass(None),
        proto_named.GetClassName(),
        proto_empty.GetListOfDataMembers().GetEntries(),
        proto_empty.GetListOfBaseClasses().GetEntries(),
    ) == ("TNamed", cl.GetClassVersion(), True, True, True, False, "TNamed", 0, 0)

    enum_unscoped = troot.TEnum("Color", [("kRed", 0)], scoped=False)
    enum_scoped = troot.TEnum("Mode", [("kFast", 1)], scoped=True)
    glob = troot.TGlobal("kRed", "", "Color", 0)
    assert (
        enum_unscoped.IsValid(),
        enum_unscoped.Property(),
        enum_scoped.Property(),
        glob.Property(),
        glob.GetArrayDim(),
        glob.GetMaxIndex(0),
    ) == (
        True,
        reflection.kIsEnum,
        reflection.kIsEnum | reflection.kIsScopedEnum,
        reflection.kIsConstant | reflection.kIsStatic,
        0,
        -1,
    )


def test_cppyy_hierarchy_pythonization_director_overload_and_numba_typedefs() -> None:
    seen: list[str] = []

    def pyz(klass: type, name: str) -> None:
        seen.append(name)
        klass._pyz_tag = name  # type: ignore[attr-defined]

    cppyy.add_pythonization(pyz, "MyPyzNS")
    try:

        class BaseCpp:
            __cpp_name__ = "MyPyzNS::BaseCpp"

        class PlainMixin:
            pass

        class SubCpp(BaseCpp, PlainMixin):
            __cpp_name__ = "MyPyzNS::SubCpp"

        cppyy.py.pythonized(SubCpp, "SubCpp", "MyPyzNS")
        assert (seen, getattr(BaseCpp, "_pyz_tag", None), getattr(SubCpp, "_pyz_tag", None)) == (
            ["MyPyzNS::BaseCpp", "MyPyzNS::SubCpp"],
            "MyPyzNS::BaseCpp",
            "MyPyzNS::SubCpp",
        )
    finally:
        cppyy.remove_pythonization(pyz, "MyPyzNS")

    class CppParent:
        __cpp_name__ = "CppParent"

    class PyChild(CppParent):
        pass

    cppyy.enable_cross_inheritance(PyChild)
    assert (
        cppyy.is_python_subclass(PyChild()),
        cppyy.is_python_subclass(CppParent()),
        getattr(PyChild, "_cppyy_director", False),
        cppyy.gbl.CPyCppyy.MakeNullPointer(CppParent) is cppyy.nullptr,
    ) == (True, False, True, True)

    overloads = [
        ((int,), lambda x: ("int", x)),
        ((float,), lambda x: ("float", x)),
        ((CppParent,), lambda x: ("parent", x)),
        ((int, int), lambda a, b: ("pair", a + b)),
    ]
    assert (
        cppyy.dispatch_overload(overloads, 5),
        cppyy.dispatch_overload(overloads, True),
        cppyy.dispatch_overload(overloads, 2.5),
        cppyy.dispatch_overload(overloads, PyChild())[0],
        cppyy.dispatch_overload(overloads, 3, 4),
    ) == (("int", 5), ("int", True), ("float", 2.5), "parent", ("pair", 7))
    assert cppyy.dispatch_overload([((float,), lambda x: x * 2)], 3) == 6
    with pytest.raises(TypeError, match=r"no C\+\+ overload matches"):
        cppyy.dispatch_overload(overloads, "nope")

    # ROOT typedef normalization in ROOT.Numba.Declare CxxType.
    assert (
        numbadeclare.CxxType("Int_t").element,
        numbadeclare.CxxType("Double_t").element,
        numbadeclare.CxxType("RVec<Float_t>").element,
        numbadeclare.CxxType("std::vector<Long64_t>").element,
    ) == ("int", "double", "float", "long")


def test_genreflex_field_attributes_rootmap_exclusions_and_member_maps() -> None:
    xml = """
    <rootdict>
      <class> <field name="ignored" k="v"/> </class>
      <class name="DemoProp">
        <field mapping="no_name">
        <field name="plain"/>
        <field name="m_v" mapping="blob">
      </class>
      <class />
      <class name="KeepMe" />
      <class pattern="HideMe*" rootmap="false" />
    </rootdict>
    """
    fields = selection.xml_field_attributes(xml)
    rm_meta = selection._xml_rootmap_meta(xml)
    interpmeta.note_class_attributes({
        "__member__:DemoProp:m_v": {"mapping": "blob"},
        "__transient__": {"fields": "x"},
        "DemoProp": {"id": "42"},
    })
    cls = ROOT.TClass.GetClass("TH1F")
    dm_v = reflection.TDataMember(reflection.TClass("DemoProp"), "m_v", "int", "", ())
    dm_new = reflection.TDataMember(reflection.TClass("DemoProp"), "m_new", "int", "", ())
    am_v = dm_v.GetAttributeMap()
    am_none = dm_new.GetAttributeMap()
    am_created = dm_new.CreateAttributeMap()
    am_again = dm_new.CreateAttributeMap()
    assert (
        fields,
        "HideMe*" in rm_meta["__no_rootmap__"]["rules"],
        "KeepMe" in rm_meta["__patterns__"]["rules"],
        am_v.GetPropertyAsString("mapping"),
        am_none,
        am_created is am_again,
        cls.GetNmethods() > 0,
        (ROOT.TBuffer.EMode.kRead, ROOT.TBuffer.EMode.kWrite),
    ) == (
        {"__member__:DemoProp:m_v": {"mapping": "blob"}},
        True,
        True,
        "blob",
        None,
        True,
        True,
        (0, 1),
    )


def test_directory_get_object_checked_and_make_project_compile_and_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from xrdroot import plugins

    p = tmp_path / "checked.root"
    f = ROOT.TFile(str(p), "RECREATE")
    h = ROOT.TH1F("h", "h", 4, 0, 1)
    h.Write()
    f.Close()

    fr = ROOT.TFile(str(p))
    assert (
        fr.GetObjectChecked("missing", "TH1F"),
        fr.GetObjectChecked("h", "TTree"),
        fr.GetObjectChecked("h", "TH1F").GetName(),
        fr.GetObjectChecked("h", ROOT.TClass.GetClass("TH1F")).GetName(),
    ) == (None, None, "h", "h")

    proj = tmp_path / "proj"
    fr.MakeProject(str(proj), "*", "RECREATE++")
    out1 = capsys.readouterr().out
    assert (
        (proj / "MAKEP").is_file(),
        "MAKEP file has been generated" in out1,
        "has been dynamically linked" in out1,
    ) == (True, True, True)

    proj_nobuild = tmp_path / "proj_nb"
    monkeypatch.setattr(plugins, "lookup", lambda _pt: None)
    fr.MakeProject(str(proj_nobuild), "*", "RECREATE+")
    assert (proj_nobuild / "MAKEP").is_file()

    def _boom(*_a: Any, **_kw: Any) -> None:
        raise RuntimeError("boom")

    proj_err = tmp_path / "proj_err"
    monkeypatch.setattr(plugins, "lookup", lambda _pt: _boom)
    fr.MakeProject(str(proj_err), "*", "RECREATE++")
    assert "has been dynamically linked" in capsys.readouterr().out
    fr.Close()


def test_rootmap_header_autoload_nested_classes_and_rootmap_suppression(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    rm = tmp_path / "custom.rootmap"
    rm.write_text("[ libHist ]\nheader my_hdr.h\nheader \nclass Ignored\n", encoding="utf-8")
    parsed = loading.parse_rootmap_headers(rm.read_text(encoding="utf-8"))
    first = loading._rootmap_headers(rm)
    second = loading._rootmap_headers(rm)
    missing = loading._rootmap_headers(tmp_path / "no_such.rootmap")
    assert (
        parsed["my_hdr.h"],
        first is second,
        missing,
        loading.autoload_header("my_hdr.h"),
        loading.autoload_header("unmapped_hdr.h"),
    ) == ("libHist", True, {}, True, False)

    hdr = tmp_path / "nested.h"
    hdr.write_text("class Box { public: class Item {}; };\n", encoding="utf-8")
    built = build.build_dictionary("nested_w9", [hdr], out=tmp_path)
    lib = manifest.read(built)
    assert lib is not None
    loaded = loading.load_library(lib)
    assert hasattr(loading.DECLARED["Box"], "Item")
    assert loading._resolve_owner("NoSuchOuter::Inner") is None
    loading._nested_classes(loaded)

    lib.attributes["__no_rootmap__"] = {"rules": "Hide*"}
    lib.attributes["__patterns__"] = {"rules": "Box\nHide*"}
    assert (
        loading.provides(lib, "HideMe"),
        loading.provides(lib, "Unlisted"),
        loading.provides(lib, "Box"),
    ) == (False, False, True)


def test_scoped_enum_autoload_genvector_default_tag_and_cppyy_global_pythonization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    n1 = (
        "ROOT::Math::DisplacementVector2D<"
        "ROOT::Math::Cartesian2D<double>,ROOT::Math::DefaultCoordinateSystemTag>"
    )
    n2 = "ROOT::Math::DisplacementVector2D<ROOT::Math::Cartesian2D<double> >"
    assert ROOT.TClass.GetClass(n1) is ROOT.TClass.GetClass(n2)

    troot.note_enum("W9Scope::MyEnum", [("kA", 0)], "W9Scope", "int", True)
    assert ROOT.TClass.GetClass("W9Scope::MyEnum", False) is None

    called: list[str] = []
    monkeypatch.setattr(troot.gInterpreter, "autoloading", False)
    reflection._autoload_qualified("W9Ns::Missing")
    monkeypatch.setattr(troot.gInterpreter, "autoloading", True)
    monkeypatch.setattr(troot.gInterpreter, "AutoLoad", lambda _n: 0)
    monkeypatch.setattr(troot, "_translator", lambda _k: (lambda n: called.append(n)))
    reflection._autoload_qualified("W9Ns::MissingEnum")
    monkeypatch.setattr(troot, "_translator", lambda _k: None)
    reflection._autoload_qualified("W9Ns::MissingEnum")
    assert called == ["W9Ns::MissingEnum"]

    with pytest.raises(TypeError, match="callable"):
        cppyy.py.add_pythonization(123)  # type: ignore[arg-type]

    seen: list[str] = []

    def _glob(klass: type, name: str) -> None:
        seen.append(name)

    cppyy.py.add_pythonization(_glob)
    try:

        class ScopedCls:
            __cpp_name__ = "GlobalTestNS::ScopedCls"

        cppyy.py.pythonized(ScopedCls, "ScopedCls", "GlobalTestNS")
        assert "GlobalTestNS::ScopedCls" in seen
    finally:
        cppyy.py.remove_pythonization(_glob)


def test_genreflex_verbose_stl_patterns_private_nested_and_typedef_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hdr = tmp_path / "w10_gen.h"
    hdr.write_text(
        "#include <map>\n"
        "template<class T, int I> class W10Box {};\n"
        "typedef W10Box<double,2> W10Box2;\n"
        "typedef W10Box<double,3> W10Box3;\n"
        "class W10Keep {};\n"
        "class W10Outer { protected: struct Secret {}; public: struct Open {}; };\n"
        "std::map<int, bool> w10_m1;\n"
        "std::map<float, float> w10_m2;\n",
        encoding="utf-8",
    )
    sel = tmp_path / "w10_sel.xml"
    sel.write_text(
        "<rootdict>\n"
        '  <class name="W10Keep" />\n'
        '  <class name="W10Outer::Secret" />\n'
        '  <class pattern="W10Box*" />\n'
        '  <class pattern="W10Keep*" />\n'
        '  <class pattern="std::map<int,*>" />\n'
        '  <exclusion><class name="W10Box<double,3>" /></exclusion>\n'
        "</rootdict>\n",
        encoding="utf-8",
    )
    built = build.build_dictionary(
        "w10_gen", [hdr], selection=sel, out=tmp_path, verbose=True
    )
    io = capsys.readouterr()
    lib = manifest.read(built)
    assert lib is not None
    loading.load_library(lib)
    build._report_selected(None, [hdr], build.Declared([], [], {}, [], {}, {}), set())
    assert (
        "through typedef/alias W10Box2) -> W10Box<double, 2> for ROOT: W10Box<double,2>" in io.out,
        "W10Box3" not in io.out,
        "Selected class -> W10Keep for ROOT: W10Keep" in io.out,
        "private or protected class" in io.err,
        ROOT.TClass.GetDict("std::map<int, bool>") is not None,
        ROOT.gROOT.GetListOfTypes().FindObject("W10Box2") is not None,
        ROOT.TClass.GetClass("TH1F").GetNdata() >= 0,
        build._header_typedefs([hdr], {"NoMatch": "RawTarget"})["NoMatch"],
        checks._brace_body("unclosed", 0),
        checks.private_nested([tmp_path / "missing.h"], ["A::B"]),
    ) == (True, True, True, True, True, True, True, "RawTarget", "unclosed", [])


def test_rootmap_duplicate_warnings_and_rootmap_class_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "r1.rootmap").write_text(
        "[ liba.so ]\nclass DupCls\nclass \n# note\nheader a.h\nclass SameCls\n",
        encoding="utf-8",
    )
    (tmp_path / "r2.rootmap").write_text(
        "[ libb.so ]\nclass DupCls\n[ liba.so ]\nclass SameCls\n",
        encoding="utf-8",
    )
    loading.warn_duplicate_rootmaps()
    err = capsys.readouterr().err
    assert (
        loading._rootmap_classes(tmp_path / "missing.rootmap"),
        "While processing ./r2.rootmap, class DupCls was found to be associated to libb.so" in err,
        "SameCls" not in err,
    ) == ([], True, True)


def test_xml_io_rules_and_schema_rule_cout_and_range_for(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from xrdroot.pycint.library.selection import xml_io_rules
    from xrdroot.pyroot.core.schemarules import (
        RULES,
        TSchemaRule,
        apply_code_rules,
        register_rule,
    )

    xml_text = (
        "<rootdict>"
        '<ioread sourceClass="W11Obj" targetClass="W11Obj" source="int ver" target="ver">'
        '<![CDATA[ std::cout << \\"v=\\" << onfile.ver << std::endl; ver = 99; ]]></ioread>'
        '<ioread sourceClass="W11Obj" targetClass="W11Obj" source="vector<int> arr" target="arr">'
        '<![CDATA[ int i=0; for (int c : onfile.arr) { arr[i++] = c; '
        'std::cout << "c=" << c << "\\n"; } ; ]]></ioread>'
        '<read sourceClass="OnlySource"><code/></read>'
        '<ioread sourceClass="W11Obj" targetClass="W11Obj" source="int ver"></ioread>'
        "</rootdict>"
    )
    parsed = xml_io_rules(xml_text)
    assert len(parsed) == 3 and "code" not in parsed[2]
    assert 'std::cout << "v="' in parsed[0]["code"]

    class W11Obj:
        def __init__(self) -> None:
            self.ver = 2
            self.arr = [0, 0]

    obj = W11Obj()
    RULES.pop("W11Obj", None)
    try:
        for entry in parsed[:2]:
            register_rule(entry)
        assert apply_code_rules("W11Obj", {"ver": 1, "arr": [4, 7]}, obj)
        out = capsys.readouterr().out
        assert (obj.ver, obj.arr, out) == (99, [4, 7], "v=1\nc=4\nc=7\n")

        extra = TSchemaRule()
        extra.SetSourceClass("W11Obj")
        extra.SetTargetClass("W11Obj")
        extra.SetSource("vector<int> arr")
        extra.SetCode(
            "{ int j=0; arr[j] = 11; for (int x : onfile.arr) noop(x); "
            'bad = 1 / 0; ;; std::cout << "ok\\t\\"x\\""; }'
        )
        assert extra.Apply({"arr": [1]}, obj) and obj.arr[0] == 11
        assert capsys.readouterr().out == 'ok\t"x"'
        extra.SetCode("{ int k = 1; }")
        assert not extra.Apply({"arr": [1]}, obj)
    finally:
        RULES.pop("W11Obj", None)


def test_reflex_artifacts_rootmap_and_debug_autoparse(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hdr = tmp_path / "w11_reflex.h"
    hdr.write_text(
        "#include <vector>\n#include <set>\n"
        "class OuterW11 { public: class InnerW11 {}; typedef InnerW11 InTd; "
        "template <class T> class Tm {}; };\n"
        "class RawA {}; typedef RawA AliasA;\n"
        "namespace ns11 { class C11 {}; typedef RawA NsAlias; }\n"
        "typedef std::vector<float> floats11;\n"
        "typedef int INT11;\n",
        encoding="utf-8",
    )
    sel = tmp_path / "w11_sel.xml"
    sel.write_text(
        "<rootdict>\n"
        '  <class name="OuterW11::InnerW11" noStreamer="false" />\n'
        '  <class name="OuterW11::InTd" />\n'
        '  <class name="OuterW11::Tm<int>" noStreamer="true" />\n'
        '  <class name="ns11::C11" />\n'
        '  <class name="ns11::NsAlias" />\n'
        '  <class name="AliasA" />\n'
        '  <class name="vector<int>" />\n'
        '  <class name="floats11" />\n'
        '  <class name="set<INT11>" />\n'
        '  <class name="vector<vector<int>>" />\n'
        "</rootdict>\n",
        encoding="utf-8",
    )
    built = build.build_dictionary(
        "w11_mod_dictrflx", [hdr], selection=sel, out=tmp_path, debug=True
    )
    out = capsys.readouterr().out
    rmap = (tmp_path / "w11_mod.rootmap").read_text(encoding="utf-8")
    cxx = (tmp_path / "w11_mod.cxx").read_text(encoding="utf-8")
    lib = manifest.read(built)
    assert lib is not None
    build._append_unique_rules(lib, [{"targetClass": "A", "source": "x", "target": "y"}])
    build._append_unique_rules(lib, [{"targetClass": "A", "source": "x", "target": "y"}])
    build._report_excluded_autoparse(None, [hdr])
    no_ns = manifest.Library("libplain_dictrflx", "dictionary", "", "p.h", classes=["Plain"])
    no_ns_rmap = manifest.generate_reflex_rootmap(no_ns)
    plain_built = build.build_dictionary(
        "w11_plain", [hdr], selection=sel, out=tmp_path, rootmap=False
    )
    build.build_dictionary(
        "w11_norm_dictrflx", [hdr], selection=sel, out=tmp_path, rootmap=False
    )
    # Rebuilding into a dir that already covers the classes skips writing a duplicate rootmap.
    build.build_dictionary("w11_dup_dictrflx", [hdr], selection=sel, out=tmp_path)
    empty_lib = manifest.Library("libempty_dictrflx", "dictionary", "", "e.h")
    assert (
        "{ decls }\nnamespace ns11 {  }\n\n[ libw11_mod_dictrflx.so ]" in rmap,
        "class OuterW11" in rmap and "class RawA" in rmap and "class OuterW11::Tm<int>" in rmap,
        "void OuterW11::InnerW11::Streamer(TBuffer &R__b) {}" in cxx,
        "OuterW11::Tm<int>::Streamer" not in cxx,
        "Info: Class vector<float> is not included in the set of autoparse keys." in out,
        "Info: Class vector<vector<int> > is not included in the set of autoparse keys." in out,
        "Info: Class set<int> is not included in the set of autoparse keys." in out,
        "{ decls }" not in no_ns_rmap and "class Plain" in no_ns_rmap,
        plain_built.is_file() and not (tmp_path / "w11_norm.rootmap").exists(),
        not (tmp_path / "w11_dup.rootmap").exists(),
        build._rootmap_already_covered(tmp_path, empty_lib) is False,
        len(lib.rules) == 1,
    ) == (True, True, True, True, True, True, True, True, True, True, True, True)


def test_split_tree_reading_applies_registered_schema_rules(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import numpy as np

    from xrdroot.pyroot.core.schemarules import RULES, register_rule
    from xrdroot.pyroot.trees.reading import (
        _apply_split_rules,
        _record_split_field,
        _value_nbytes,
    )

    class SplitRec:
        def __init__(self) -> None:
            self.ver = 0

    class Addr:
        def __init__(self, obj: Any, name: str) -> None:
            self.obj, self.name = obj, name

    rec = SplitRec()
    rows: dict[int, tuple[Any, dict[str, Any]]] = {}
    _record_split_field(None, Addr(rec, "ver"), 1)
    _record_split_field(rows, Addr(rec, "ver"), 1)
    assert rows == {}
    _apply_split_rules(rows)
    RULES.pop("SplitRec", None)
    try:
        register_rule(
            'sourceClass="SplitRec" targetClass="SplitRec" source="int ver" '
            'code="std::cout << onfile.ver; ver = 42;"'
        )
        _record_split_field(rows, Addr(rec, "ver"), 7)
        _apply_split_rules(rows)
        assert (
            rec.ver,
            capsys.readouterr().out,
            _value_nbytes(np.int32(5)),
            _value_nbytes("abc"),
            _value_nbytes([1, 2]),
        ) == (42, "7", 4, 3, 16)
    finally:
        RULES.pop("SplitRec", None)


def test_xml_typedef_selection_and_unselected_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from xrdroot.pycint.library.selection import xml_class_rules
    from xrdroot.pyroot.core import reflection

    hdr = tmp_path / "w12_td.h"
    hdr.write_text(
        "#include <vector>\n"
        "class TdA {}; class TdB {};\n"
        "typedef TdA AliasTdA;\n"
        "typedef TdB AliasTdB;\n"
        "namespace ns12 { class TdC {}; typedef TdC AliasTdC; }\n"
        "std::vector<int, std::allocator<int>> w12_vec;\n",
        encoding="utf-8",
    )
    sel = tmp_path / "w12_td.xml"
    sel.write_text(
        "<rootdict>\n"
        "  <class name='AliasTdA' />\n"
        '  <typedef name="AliasTdB" />\n'
        '  <class name="ns12::AliasTdC" />\n'
        '  <class name="TdA" />\n'
        "</rootdict>\n",
        encoding="utf-8",
    )
    assert xml_class_rules(sel.read_text(encoding="utf-8") + '<class pattern="X*" />') == [
        "AliasTdA",
        "ns12::AliasTdC",
        "TdA",
    ]
    built = build.build_dictionary("w12_td_dictrflx", [hdr], selection=sel, out=tmp_path)
    lib = manifest.read(built)
    assert lib is not None
    assert ("TdA" in lib.selected, "ns12::TdC" in lib.selected, "TdB" not in lib.selected) == (
        True,
        True,
        True,
    )
    loading.load_library(lib)
    try:
        ROOT.TClass.GetClass("TdA")
        err_a = capsys.readouterr().err
        ROOT.TClass.GetClass("TdB", True, True)
        err_silent = capsys.readouterr().err
        ROOT.TClass.GetClass("TdB")
        err_first = capsys.readouterr().err
        ROOT.TClass.GetClass("TdB")
        err_second = capsys.readouterr().err
        assert (
            err_a,
            err_silent,
            "no dictionary for class TdB is available" in err_first,
            err_second,
        ) == ("", "", True, "")
    finally:
        reflection.UNSELECTED_DICT.discard("TdB")
        reflection._WARNED_UNSELECTED.discard("TdB")


def test_reflex_rootmap_patterns_and_stl_allocators() -> None:
    from xrdroot.pyroot.core import reflection

    pat_lib = manifest.Library(
        "libpat_dictrflx",
        "dictionary",
        "",
        "p.h",
        classes=["RootType", "pool::IClassHandler", "pool::Keep"],
        attributes={
            "__patterns__": {"rules": "pool::*"},
            "__no_rootmap__": {"rules": "pool::IClass*"},
        },
    )
    only_pat = manifest.Library(
        "libpat2_dictrflx",
        "dictionary",
        "",
        "p.h",
        classes=["RootType", "pool::Keep"],
        attributes={"__patterns__": {"rules": "pool::*"}},
    )
    reflection.note_generated_dictionary("vector<int>", "w12_alloc_test")
    try:
        assert (
            manifest.reflex_rootmap_classes(pat_lib),
            manifest.reflex_rootmap_classes(only_pat),
            build._normalised_stl("vector", "int, std::allocator<int>"),
            ROOT.std.vector["int", "std::allocator<int>"] is ROOT.std.vector["int"],
            ROOT.std.map["int", "double", "std::less<int>", "std::allocator<int>"]
            is ROOT.std.map["int", "double"],
            ROOT.TClassTable.GetDict("vector<int, __gnu_cxx::__mt_alloc<int>>") is not None,
            ROOT.TClassTable.GetDict("vector<int, NoMatch>") is None,
        ) == (["pool::Keep"], ["pool::Keep"], "vector<int>", True, True, True, True)
    finally:
        reflection.GENERATED.discard("vector<int>")
    with pytest.raises(TypeError, match="takes 1 template argument"):
        _ = ROOT.std.vector["int", "int"]


def test_makeproject_order_top_level_count_and_rflx_cxx_stub(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    from xrdroot.pyroot.core import files as core_files
    from xrdroot.pyroot.core import reflection

    base = ("TStreamerBase", "BaseW13", "", 0, 0, 0, 0, (0, 0, 0, 0, 0), "BASE", (0,))
    described = [("BaseW13", (0x11, 1, ())), ("DerivedW13", (0x22, 1, (base,)))]
    reflection.FILE_INFOS.pop("BaseW13", None)
    reflection.FILE_INFOS.pop("DerivedW13", None)
    try:
        reflection.note_file_infos(described, preserve_order=True)
        printed = capfd.readouterr().err
        assert printed.index("class BaseW13") < printed.index("class DerivedW13")
    finally:
        reflection.FILE_INFOS.pop("BaseW13", None)
        reflection.FILE_INFOS.pop("DerivedW13", None)

    decl = core_files._Declared((), ())
    chosen = {
        "Outer": decl,
        "Outer::Inner": decl,
        "Tmpl<int>": decl,
        "Tmpl<int>::Nested": decl,
    }
    hdr = tmp_path / "w13_rflx.h"
    hdr.write_text("class W13Stub {};\n", encoding="utf-8")
    sel = tmp_path / "w13_rflx.xml"
    sel.write_text('<lcgdict><class name="W13Stub" /></lcgdict>\n', encoding="utf-8")
    build.build_dictionary("W13Stub_rflx", [hdr], selection=sel, out=tmp_path, rootmap=False)
    assert (
        core_files._top_level_count(chosen),
        core_files._known("Rec::TrackParticle::Entry"),
        core_files._known("TH1F"),
        (tmp_path / "W13Stub_rflx.cxx").read_text(encoding="utf-8"),
    ) == (3, False, True, "// generated reflex dictionary stub\n")
