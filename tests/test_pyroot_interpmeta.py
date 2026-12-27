"""Tests for interpreter reflection handles, dictionary attributes, TMethodCall, TMethodArg,
typedef lookup, error handlers, TPython C-API helpers, macro path parsing, and cppyy regex
method composition.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.cppstd.stdlib import getenv
from xrdroot.pycint.execute import _matching_open_paren, _split_macro_spec
from xrdroot.pycint.library import build_dictionary, load, read
from xrdroot.pycint.library.loading import forget_all
from xrdroot.pycint.library.selection import xml_attributes
from xrdroot.pycxx.runtime.cstdio import getenv as cstdio_getenv
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pycxx.runtime.overloads import Signature
from xrdroot.pyroot.core.interpmeta import (
    CLASS_ATTRIBUTES,
    CLASS_SHARED_LIBS,
    DECLARED_SOURCES,
    CallFunc,
    TDictAttributeMap,
    TInterpreterValue,
    TMethodCall,
    _argument_expression,
    _bind_argument,
    _clean_stl_type,
    _declared_types,
    _eval_arg,
    _find_global,
    _format_parameters,
    _parse_arg_string,
    _resolve_callable,
    _resolve_typedef,
    _write_out,
    class_attributes,
    evaluate_into,
    get_class_shared_libs,
    get_shared_lib_deps,
    make_types_list,
    note_class_attributes,
    record_declared_sources,
    set_class_shared_libs,
)
from xrdroot.pyroot.core.messages import (
    DefaultErrorHandler,
    GetErrorHandler,
    SetErrorHandler,
    message,
)
from xrdroot.pyroot.core.reflection import (
    INTERPRETED_METHODS,
    ClassInfo,
    TClass,
    TClassTable,
    TDataType,
    TMethod,
    TMethodArg,
)
from xrdroot.pyroot.core.tpython import TPython

_FRAME_VISIBLE_FN_RESULT = 123


def _frame_visible_fn(x: int) -> int:
    return x + _FRAME_VISIBLE_FN_RESULT


def test_dict_attribute_map_stores_and_queries_properties() -> None:
    attrs = TDictAttributeMap()
    assert attrs.GetPropertySize() == 0
    assert not attrs.HasKey("id")
    assert attrs.GetPropertyAsString("id") == ""
    attrs.AddProperty("id", "MyID")
    attrs.AddProperty("count", 42)
    assert attrs.HasKey("id")
    assert attrs.GetPropertyAsString("id") == "MyID"
    assert attrs.GetPropertyAsString("count") == "42"
    assert attrs.GetPropertySize() == 2


def test_dict_attribute_map_removes_and_clears_properties() -> None:
    attrs = TDictAttributeMap()
    attrs.AddProperty("id", "MyID")
    assert attrs.RemovePropertyString("id") == "MyID"
    assert attrs.RemovePropertyString("missing") == ""
    attrs.AddProperty("k", "v")
    attrs.Clear()
    assert attrs.GetPropertySize() == 0


def test_class_attribute_registry_handles_empty_and_created_maps() -> None:
    name = "_TestAttrClass"
    CLASS_ATTRIBUTES.pop(name, None)
    try:
        assert class_attributes(name) is None
        note_class_attributes({name: {}})
        assert class_attributes(name) is None
        note_class_attributes({name: {"k": "v"}})
        found = class_attributes(name)
        assert found is not None and found.GetPropertyAsString("k") == "v"
        created = class_attributes("_TestAttrCreated", create=True)
        assert created is not None and class_attributes("_TestAttrCreated") is created
    finally:
        CLASS_ATTRIBUTES.pop(name, None)
        CLASS_ATTRIBUTES.pop("_TestAttrCreated", None)


def test_tinterpreter_value_holds_scalar_values() -> None:
    val = TInterpreterValue()
    assert not val.IsValid()
    val.set_value(42)
    assert val.IsValid() and val.GetAsPointer() == 42
    assert val.GetAsLong() == 42 and val.GetAsDouble() == 42.0
    assert val.ToString() == "42" and val.GetTypeName() == "int"
    assert val.ToTypeAndValueString() == "(int) 42"
    val._destruct()
    assert not val.IsValid()


def test_tinterpreter_value_runs_destructor_for_owned_objects() -> None:
    destroyed: list[str] = []

    class _Owned:
        def _destruct(self) -> None:
            destroyed.append("gone")

    owned = TInterpreterValue()
    owned.set_value(_Owned(), text="owned", type_name="Owned")
    assert owned.ToTypeAndValueString() == "(Owned) owned"
    owned._destruct()
    assert destroyed == ["gone"]
    del owned


def test_arg_parser_evaluator_and_out_writer_cover_cpp_literals() -> None:
    assert _parse_arg_string("") == ()
    assert _parse_arg_string("true, false, nullptr, NULL, 7, 'a,b', (1, 2)") == (
        True,
        False,
        None,
        None,
        7,
        "a,b",
        (1, 2),
    )
    assert _eval_arg("TH1F") is ROOT.TH1F
    assert _eval_arg("unknown_symbol_xyz") == "unknown_symbol_xyz"
    box = Cell(0, "int")
    _write_out(box, 99)
    assert box.value == 99
    _write_out(object(), 99)


def test_find_global_and_resolve_callable_search_scopes() -> None:
    assert _find_global("TH1F") is ROOT.TH1F
    DECLARED["_tmp_declared_fn"] = lambda: 7
    try:
        assert _find_global("_tmp_declared_fn")() == 7
    finally:
        DECLARED.pop("_tmp_declared_fn", None)
    assert _find_global("_frame_visible_fn") is _frame_visible_fn
    assert _find_global("_definitely_missing_xyz_999") is None
    assert _resolve_callable(None, "_frame_visible_fn") is _frame_visible_fn
    assert _resolve_callable(TClass.GetClass("TNamed"), "GetName") is ROOT.TNamed.GetName
    assert _resolve_callable(ROOT.TNamed, "GetName") is ROOT.TNamed.GetName
    assert _resolve_callable(TClass.GetClass("_UnknownClassXyz"), "Foo") is None


def test_callfunc_executes_global_bound_and_cell_targets() -> None:
    cf = CallFunc()
    cf.set_func(ClassInfo(None), "_frame_visible_fn", "7")
    assert cf.valid
    out_val = TInterpreterValue()
    assert cf.exec_on(None, out_val) == 130 and out_val.GetAsLong() == 130
    out_cell = Cell(0, "int")
    cf.set_args("10")
    assert cf.exec_on(0, out_cell) == 133 and out_cell.value == 133
    cf.reset_arg()
    cf.set_arg(1)
    assert cf.exec_on(None) == 124


def test_callfunc_executes_on_instance_and_rejects_missing_symbol() -> None:
    named = ROOT.TNamed("orig", "title")
    cf_inst = CallFunc()
    cf_inst.set_func(None, "SetName", '"renamed"')
    cf_inst.exec_on(named)
    assert named.GetName() == "renamed"

    cf_bad = CallFunc()
    cf_bad.set_func(ClassInfo(None), "_missing_fn_xyz", "")
    assert not cf_bad.valid
    with pytest.raises(AttributeError):
        cf_bad.exec_on()


def test_tmethodcall_executes_static_and_instance_overloads() -> None:
    mc_static = TMethodCall(TClass.GetClass("TH1F"), "Class_Name", "")
    assert mc_static.GetMethodName() == "Class_Name"
    txt = Cell("", "char*")
    assert mc_static.Execute(txt) == "TH1F" and txt.value == "TH1F"
    assert mc_static.Execute() == "TH1F"

    named = ROOT.TNamed("renamed", "title")
    mc_inst = TMethodCall()
    mc_inst.InitWithPrototype(TClass.GetClass("TNamed"), "GetName", "")
    assert mc_inst.IsValid() and mc_inst.GetMethod() is not None
    assert mc_inst.Execute(named) == "renamed"
    assert mc_inst.Execute(named, "") == "renamed"
    ret = Cell("", "char*")
    mc_inst.Execute(named, "", ret)
    assert ret.value == "renamed"


def test_tmethodcall_falls_back_to_tclass_and_rejects_missing() -> None:
    mc_tclass = TMethodCall(TClass.GetClass("_UnknownFallbackXyz"), "GetName", "")
    assert mc_tclass.Execute() == "_UnknownFallbackXyz"

    mc_none = TMethodCall(None, "_missing_method_xyz", "")
    assert mc_none.GetMethod() is None and not mc_none.IsValid()
    with pytest.raises(AttributeError):
        mc_none.Execute()


def test_declared_source_recording_and_evaluate_into() -> None:
    DECLARED_SOURCES.pop("_sample_body_fn", None)
    try:
        record_declared_sources("int _sample_body_fn(int x) { return x + 1; }")
        val = ROOT.gInterpreter.CreateTemporary()
        assert evaluate_into("_sample_body_fn", val)
        assert "_sample_body_fn" in val.ToString()
        assert "return x + 1;" in val.ToString()

        val2 = ROOT.gInterpreter.CreateTemporary()
        assert ROOT.gInterpreter.Evaluate("2 + 3", val2)
        assert val2.GetAsLong() == 5
    finally:
        DECLARED_SOURCES.pop("_sample_body_fn", None)


def test_typedef_resolution_handles_fundamentals_and_stl_members() -> None:
    assert _clean_stl_type("std::string") == "string"
    assert _clean_stl_type("string") == "string"
    assert _clean_stl_type("std::vector<int>") == "vector<int>"
    assert _resolve_typedef("int").GetTypeName() == "int"
    assert _resolve_typedef("Int_t").GetTypeName() == "int"
    assert _resolve_typedef("KeySym_t").GetTypeName() == "unsigned long"
    assert _resolve_typedef("TBuffer::CacheList_t").GetTypeName() == "vector<TVirtualArray*>"


def test_typedef_resolution_handles_container_member_typedefs() -> None:
    assert _resolve_typedef("vector<int>::value_type").GetTypeName() == "int"
    assert _resolve_typedef("std::vector<std::string>::reference").GetTypeName() == "string"
    assert _resolve_typedef("std::map<std::string, int>::key_type").GetTypeName() == "string"
    val_t = _resolve_typedef("std::map<std::string, int>::value_type")
    assert val_t.GetTypeName() == "pair<const string,int>"
    assert _resolve_typedef("TBuffer::CacheList_notAtype") is None


def test_groot_list_of_types_and_get_global() -> None:
    types = make_types_list()
    assert types.FindObject("int").GetTypeName() == "int"
    assert types.FindObject("Int_t").GetTypeName() == "int"
    assert types.FindObject("Int_t").GetName() == "Int_t"
    assert types.FindObject(123) is None and types.FindObject("NotARealTypedef") is None

    gtypes = ROOT.gROOT.GetListOfTypes()
    assert gtypes.FindObject("UInt_t").GetTypeName() == "unsigned int"
    assert ROOT.gROOT.GetListOfTypes() is gtypes

    ROOT.gTestCustomGlobal = 3.14
    try:
        found = ROOT.gROOT.GetGlobal("gTestCustomGlobal", True)
        assert found is not None and found.GetName() == "gTestCustomGlobal"
        assert ROOT.gROOT.GetGlobal("gTestCustomGlobal") is found
        assert ROOT.gROOT.GetGlobal("_no_such_global_xyz") is None
    finally:
        del ROOT.__dict__["gTestCustomGlobal"]


def test_tinterpreter_shared_libs_and_classinfo_api() -> None:
    interp = ROOT.gInterpreter
    set_class_shared_libs("SomeCls", "libSomeCls")
    assert get_class_shared_libs("SomeCls") == "libSomeCls"
    interp.SetClassSharedLibs("SomeCls2", "libSomeCls2")
    assert interp.GetClassSharedLibs("SomeCls2") == "libSomeCls2"
    assert interp.GetClassSharedLibs("_NoSuchCls") == ""
    CLASS_SHARED_LIBS.pop("SomeCls", None)
    CLASS_SHARED_LIBS.pop("SomeCls2", None)

    ci_global = interp.ClassInfo_Factory("")
    assert interp.ClassInfo_IsValid(ci_global) and not interp.ClassInfo_IsValid(None)
    assert interp.ClassInfo_Name(ci_global) == "" and interp.ClassInfo_FullName(ci_global) == ""
    assert interp.ClassInfo_Size(ci_global) == 0 and interp.ClassInfo_Size(None) == 0
    ci_named = interp.ClassInfo_Factory("TNamed")
    assert interp.ClassInfo_Name(ci_named) == "TNamed" and interp.ClassInfo_Factory("int") is None
    interp.ClassInfo_Delete(ci_named)


def test_tinterpreter_callfunc_and_diagnostics_api() -> None:
    interp = ROOT.gInterpreter
    ci_global = interp.ClassInfo_Factory("")
    cf = interp.CallFunc_Factory()
    interp.CallFunc_SetFunc(cf, ci_global, "_frame_visible_fn", "5")
    assert interp.CallFunc_IsValid(cf) and not interp.CallFunc_IsValid(None)
    assert interp.CallFunc_ExecInt(cf) == 128 and interp.CallFunc_ExecDouble(cf) == 128.0
    interp.CallFunc_SetFuncProto(cf, ci_global, "_frame_visible_fn", "int")
    interp.CallFunc_ResetArg(cf)
    interp.CallFunc_SetArg(cf, 2)
    assert interp.CallFunc_Exec(cf) == 125
    interp.CallFunc_SetArgs(cf, "3")
    assert interp.CallFunc_ExecInt(cf) == 126
    interp.CallFunc_Delete(cf)
    interp.ReportDiagnosticsToErrorHandler(True)
    interp.ReportDiagnosticsToErrorHandler(False)


def test_tclass_custom_streamer_tstring_drawn_and_proto() -> None:
    assert TClass.kForwardDeclared == 1
    assert TClass.GetClass("TObject").HasCustomStreamerMember()
    assert not TClass.GetClass("TNamed").HasCustomStreamerMember()
    assert TClass.GetClass("TEntryList").HasCustomStreamerMember()
    assert not TClass.GetClass("TEntryListArray").HasCustomStreamerMember()
    assert ROOT.TString.Class().HasCustomStreamerMember()
    assert ROOT.TString("hi").IsA().GetName() == "TString"
    assert ROOT.TArrow.Class().GetName() == "TArrow"
    assert ROOT.TArrow().IsA().GetName() == "TArrow"


def test_tclass_attributes_autoload_and_proto_table() -> None:
    cl = TClass.GetClass("_AttrTestCls2")
    CLASS_ATTRIBUTES.pop("_AttrTestCls2", None)
    try:
        assert cl.GetAttributeMap() is None
        created = cl.CreateAttributeMap()
        created.AddProperty("a", "b")
        assert cl.GetAttributeMap() is created
    finally:
        CLASS_ATTRIBUTES.pop("_AttrTestCls2", None)

    assert TClassTable.GetProto("TNamed") is not None
    assert TClassTable.GetProtoNorm("TNamed") is not None
    CLASS_SHARED_LIBS["_AutoLoadProbe"] = "_nonexistent_lib_xyz"
    try:
        assert TClass.GetClass("_AutoLoadProbe", load=True) is not None
    finally:
        CLASS_SHARED_LIBS.pop("_AutoLoadProbe", None)


def test_tmethod_arg_and_property_bits() -> None:
    arg = TMethodArg("const char*")
    assert arg == "const char*" and arg.GetFullTypeName() == "const char*"
    assert arg.GetTypeName() == "char" and arg.GetName() == ""

    assert TMethod("bare").Property() == ROOT.kIsPublic
    plain = TMethod("p", None, ("p", "void", (), False, False, False, False, False, "method"))
    assert plain.Property() == ROOT.kIsPublic
    sig = ("cs", "int", ("const int&",), True, True, False, False, False, "method")
    const_static = TMethod("cs", None, sig)
    assert const_static.Property() & ROOT.kIsConstMethod
    assert const_static.Property() & ROOT.kIsStatic
    args = const_static.GetListOfMethodArgs()
    assert args == ["const int&"] and args[0].GetFullTypeName() == "const int&"


def test_datamember_accessors_and_tdatatype_typedef_names() -> None:
    dm = TClass.GetClass("TNamed").GetDataMember("fName")
    assert dm is not None and dm.SetterMethod(TClass.GetClass("TNamed")) is not None
    assert dm.GetterMethod(TClass.GetClass("TNamed")) is not None
    assert dm.SetterMethod() is not None and dm.GetterMethod() is not None

    dt = TDataType("Int_t", 3, 4, type_name="int")
    assert dt.GetName() == "Int_t" and dt.GetTypeName() == "int" and dt.GetFullTypeName() == "int"


def test_error_handler_registration_and_dispatch(capsys: pytest.CaptureFixture[str]) -> None:
    captured: list[tuple[int, bool, str, str]] = []

    def custom(level: int, abort: bool, location: str, msg: str) -> None:
        captured.append((level, abort, location, msg))

    prev = GetErrorHandler()
    assert prev is DefaultErrorHandler
    try:
        assert SetErrorHandler(custom) is DefaultErrorHandler
        assert GetErrorHandler() is custom
        message("Warning", "Loc", "hello %s", "world")
        assert captured == [(ROOT.kWarning, False, "Loc", "hello world")]
        DefaultErrorHandler(ROOT.kWarning, False, "Direct", "hi")
        assert "Warning in <Direct>: hi" in capsys.readouterr().err
        DefaultErrorHandler(ROOT.kInfo, False, "", "bare")
        assert "Info: bare" in capsys.readouterr().err
        with pytest.raises(SystemExit):
            DefaultErrorHandler(ROOT.kFatal, True, "Fatal", "boom")
    finally:
        SetErrorHandler(prev)


def test_tpython_execscript_and_capi_helpers(tmp_path: Path) -> None:
    script = tmp_path / "echo_argv.py"
    script.write_text("import sys\nCAPTURED_ARGV = list(sys.argv)\n", encoding="utf-8")
    TPython.ExecScript(str(script))
    TPython.ExecScript(str(script), 2, ["a", "b"])

    obj = ROOT.TNamed("n", "t")
    ptr = TPython.CPPInstance_AsVoidPtr(obj)
    assert ptr is obj and TPython.CPPInstance_FromVoidPtr(ptr, "TNamed") is obj
    assert not TPython.CPPInstance_FromVoidPtr(0, "TNamed")
    assert not TPython.CPPInstance_FromVoidPtr(None)
    assert TPython.CPPInstance_Check(obj) and not TPython.CPPInstance_Check(42)
    assert not TPython.CPPInstance_CheckExact(obj)


def test_pyroot_pointer_helpers_and_new_exports() -> None:
    obj = ROOT.TNamed("n", "t")
    addr = ROOT.AddressOf(obj)
    assert isinstance(addr, int) and addr > 0 and ROOT.AsCObject(obj) == addr
    assert ROOT.BindObject(addr, "TNamed") is obj
    assert ROOT.BindObject(addr, ROOT.TNamed) is obj
    assert not ROOT.BindObject(0, "TNamed")
    assert ROOT.BindObject(obj, "TNamed") is obj  # an object, not an address, is itself
    with pytest.raises(TypeError, match="no object is known at address"):
        ROOT.BindObject(addr + 1, "TNamed")  # an address nothing was taken of
    assert ROOT.TVectorF is ROOT.TVectorD
    assert ROOT.gApplication is not None
    assert ROOT.TEntryListArray().ClassName() == "TEntryListArray"


def test_cppyy_regex_compose_method_and_lookup_hook() -> None:
    cppyy.cppdef(
        """
        namespace pyz_ns {
            struct Buf {
                int n = 3;
                int GetX() { return 2; }
                int GetY() { return 5; }
                int Other() { return 9; }
            };
            struct Unmatched { int GetX() { return 1; } };
        }
        """
    )
    composer = cppyy.py.compose_method("pyz_ns::Buf$", "Get[XY]$", lambda self, v: v * self.n)
    global_composer = cppyy.py.compose_method("NoNsClass$", "GetX$", lambda self, v: v)
    cppyy.py.add_pythonization(composer)
    cppyy.py.add_pythonization(global_composer)
    try:
        buf = cppyy.gbl.pyz_ns.Buf()
        assert buf.GetX() == 6 and buf.GetY() == 15 and buf.Other() == 9
        assert cppyy.gbl.pyz_ns.Unmatched().GetX() == 1
    finally:
        assert cppyy.py.remove_pythonization(composer)
        assert cppyy.py.remove_pythonization(global_composer)


def test_macro_spec_with_parentheses_and_process_line_redirection(tmp_path: Path) -> None:
    assert _split_macro_spec('dir-with(paren)//run.C(42, ")")') == (
        "dir-with(paren)//run.C",
        "",
        '42, ")"',
    )
    assert _split_macro_spec('runscript.C("a/b/c.script", false);') == (
        "runscript.C",
        "",
        '"a/b/c.script", false',
    )
    assert _split_macro_spec("dir-with(paren)//run.C+g") == ("dir-with(paren)//run.C", "+g", "")
    assert _split_macro_spec("dir-with(paren)//run.C") == ("dir-with(paren)//run.C", "", "")
    assert _split_macro_spec("bad)") == ("bad)", "", "")
    assert _matching_open_paren("no_open)") is None and _matching_open_paren('f("unclosed)') is None
    assert _matching_open_paren('f("a\\"b")') == 1 and _matching_open_paren("f((1))") == 1
    with pytest.raises(ValueError):
        _split_macro_spec("   ")

    out_file = tmp_path / "redir.txt"
    ROOT.gROOT.ProcessLine(f".> {out_file}")
    print("line1")
    ROOT.gROOT.ProcessLine(".>")
    ROOT.gROOT.ProcessLine(".>")
    assert out_file.read_text(encoding="utf-8").splitlines() == ["line1"]


def test_genreflex_xml_attributes_roundtrip_through_dictionary_build_and_load(
    tmp_path: Path,
) -> None:
    assert xml_attributes("not valid xml <<<") == {}
    header = tmp_path / "Props.h"
    header.write_text("struct PropsCls { int x = 1; };\n", encoding="utf-8")
    sel = tmp_path / "selection.xml"
    sel.write_text(
        '<lcgdict><class name="PropsCls" id="ID1" extra="42"/>'
        '<class name="NoExtra"/><enum name="IgnoredEnum" id="9"/><function name="f"/></lcgdict>',
        encoding="utf-8",
    )
    parsed = xml_attributes(sel.read_text(encoding="utf-8"))
    assert parsed == {"PropsCls": {"id": "ID1", "extra": "42"}}

    CLASS_ATTRIBUTES.pop("PropsCls", None)
    forget_all()
    try:
        lib_path = build_dictionary("PropsDict", [header], selection=sel, out=tmp_path)
        manifest = read(lib_path)
        assert manifest.attributes == {"PropsCls": {"id": "ID1", "extra": "42"}}
        assert load(str(lib_path)) == 0
        amap = TClass.GetClass("PropsCls").GetAttributeMap()
        assert amap is not None
        assert amap.GetPropertyAsString("id") == "ID1"
        assert amap.GetPropertyAsString("extra") == "42"
    finally:
        CLASS_ATTRIBUTES.pop("PropsCls", None)
        forget_all()


def test_getenv_exports_from_cppstd_and_pycxx_runtime() -> None:
    os.environ["_XRDROOT_TEST_ENV"] = "ok"
    try:
        assert getenv("_XRDROOT_TEST_ENV") == "ok"
        assert cstdio_getenv("_XRDROOT_TEST_ENV") == "ok"
        assert getenv("_XRDROOT_MISSING_ENV_XYZ") is None
    finally:
        os.environ.pop("_XRDROOT_TEST_ENV", None)


def test_class_shared_libs_answers_roots_autoload_table_and_skips_libcore() -> None:
    """``GetClassSharedLibs`` reads the libraries ROOT's non-modules autoloader knows, and its
    ``skipCore`` argument drops ``libCore.so`` from a hand-registered dependency list."""
    interp = ROOT.gInterpreter
    assert interp.GetClassSharedLibs("TLorentzVector") == "libPhysics.so"
    assert interp.GetClassSharedLibs("ROOT::Math::PxPyPzE4D<float>") == "libGenVector.so"
    assert (
        interp.GetClassSharedLibs(
            "vector<ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> > >"
        )
        == "libGenVector.so"
    )
    set_class_shared_libs("CoreDependent", "libCore.so libCoreDependent.so")
    try:
        assert get_class_shared_libs("CoreDependent") == "libCoreDependent.so"
        assert get_class_shared_libs("CoreDependent", skip_core=False) == (
            "libCore.so libCoreDependent.so"
        )
        assert interp.GetClassSharedLibs("CoreDependent", False) == "libCore.so libCoreDependent.so"
        assert interp.GetClassSharedLibs("_NoSuchClassForLibs") == ""
    finally:
        CLASS_SHARED_LIBS.pop("CoreDependent", None)


def test_shared_lib_deps_answers_known_libraries_and_reports_a_missing_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    interp = ROOT.gInterpreter
    assert interp.GetSharedLibDeps("libGenVector.so") == "libGenVector.so"
    treeplayer = interp.GetSharedLibDeps("libTreePlayer.so")
    assert treeplayer is not None and treeplayer.startswith(
        "libTreePlayer.so libGpad.so libGraf.so libGraf3d.so libHist.so"
    )
    assert interp.GetSharedLibDeps("libTreePlayer.so", True) == treeplayer
    assert get_shared_lib_deps("libMissingDeps.so") is None
    assert capsys.readouterr().err == (
        "Error in <TCling__GetSharedLibImmediateDepsSlow>: "
        "Cannot find library 'libMissingDeps.so'\n"
    )


def _with_signature(
    function: object, returns: str, prototype: str, *, fewest: int = 0, most: int = 0
) -> object:
    vars(function)["__cpp_signature__"] = Signature(
        fewest, most, (), (), f"({prototype})", prototype, returns
    )
    return function


def _wrapper_for(name: str, proto: str) -> str:
    cf = CallFunc()
    cf.method_name = name
    cf.proto = proto
    return ROOT.gInterpreter.CallFunc_GetWrapperCode(cf)


def test_call_func_wrapper_formats_parameters_and_arguments() -> None:
    assert _format_parameters("int*, int&&, float") == ["int *", "int &&", "float"]
    assert _format_parameters("") == []
    assert _argument_expression("int *", 0) == "*(int**)args[0]"
    assert _argument_expression("int &&", 1) == "(int&&)*(int*)args[1]"
    assert _argument_expression("float", 2) == "*(float*)args[2]"


def test_call_func_wrapper_generates_global_function_wrappers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def flag(a: int, b: float) -> bool:
        return False

    _with_signature(flag, "bool", "int,float", fewest=2, most=2)
    monkeypatch.setitem(DECLARED, "_CallFuncFlag", flag)
    text = _wrapper_for("_CallFuncFlag", "int, float")
    assert "((bool (&)(int, float))_CallFuncFlag)" in text
    assert text.npos == -1

    def pointer(a: int, b: float) -> int:
        return 0

    _with_signature(pointer, "int*", "int,float", fewest=2, most=2)
    monkeypatch.setitem(DECLARED, "_CallFuncPointer", pointer)
    text = _wrapper_for("_CallFuncPointer", "int, float")
    assert text.count("((int* (&)(int, float))_CallFuncPointer)") == 2

    def reference(a: int, b: float) -> int:
        return 0

    _with_signature(reference, "int&", "int*,float", fewest=2, most=2)
    monkeypatch.setitem(DECLARED, "_CallFuncReference", reference)
    text = _wrapper_for("_CallFuncReference", "int*, float")
    assert text.count("((int& (&)(int *, float))_CallFuncReference)") == 2


def test_call_func_wrapper_generates_void_variadic_and_default_wrappers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def nothing(j: int) -> None:
        return None

    _with_signature(nothing, "void", "int", fewest=1, most=1)
    monkeypatch.setitem(DECLARED, "_CallFuncVoid", nothing)
    text = _wrapper_for("_CallFuncVoid", "int")
    assert "(void)(_CallFuncVoid)" not in text
    assert "(*_CallFuncVoid)" not in text

    def variadic(j: int) -> None:
        return None

    _with_signature(variadic, "void", "int", fewest=1, most=255)
    monkeypatch.setitem(DECLARED, "_CallFuncVariadic", variadic)
    text = _wrapper_for("_CallFuncVariadic", "int")
    assert "((void (&)(int, ...))_CallFuncVariadic)" in text

    def defaulted(j: int = 0) -> int:
        return j

    _with_signature(defaulted, "int", "int", fewest=0, most=1)
    monkeypatch.setitem(DECLARED, "_CallFuncDefaulted", defaulted)
    text = _wrapper_for("_CallFuncDefaulted", "")
    assert text.count("_CallFuncDefaulted()") == 2


def test_call_func_wrapper_handles_templates_members_and_unknown_functions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def template(a: int) -> bool:
        return False

    target = SimpleNamespace(function=template, __cxx_returns__="bool")
    monkeypatch.setitem(DECLARED, "_CallFuncTemplate", target)
    assert _find_global("_CallFuncTemplate<int>") is target
    assert _find_global("_CallFuncAbsent<int>") is None
    text = _wrapper_for("_CallFuncTemplate", "int")
    assert "((bool (&)(int))_CallFuncTemplate<int>)" in text

    class _MemberClass:
        def GetName(self) -> str:
            return "_CallFuncMember"

        def GetMethodWithPrototype(self, *args: object) -> object:
            return SimpleNamespace(GetReturnTypeName=lambda: "bool")

    cf = CallFunc()
    cf.klass = _MemberClass()
    cf.method_name = "foo"
    cf.proto = "int"
    text = ROOT.gInterpreter.CallFunc_GetWrapperCode(cf)
    assert "((_CallFuncMember*)obj)->foo(*(int*)args[0])" in text

    cf.klass = SimpleNamespace(GetMethodWithPrototype=lambda *args: None)
    assert "obj)->foo" not in ROOT.gInterpreter.CallFunc_GetWrapperCode(cf)

    cf.klass = None
    cf.method_name = "_CallFuncAbsent"
    assert "obj)->foo" not in ROOT.gInterpreter.CallFunc_GetWrapperCode(cf)

    def plain() -> None:
        return None

    monkeypatch.setitem(DECLARED, "_CallFuncPlain", plain)
    assert "extern " in _wrapper_for("_CallFuncPlain", "")


def test_call_func_declared_types_for_functions_and_classes() -> None:
    def function(arg: int) -> int:
        return arg

    vars(function)["__cpp_signature__"] = Signature(
        1, 1, (), ("_CallFuncArgClass",), "()", "int", "int"
    )
    assert _declared_types(None, function, "f", 1) == ("_CallFuncArgClass",)
    template = SimpleNamespace(function=function)
    assert _declared_types(None, template, "f", 1, "int, float") == ("int", "float")
    assert _declared_types(None, object(), "f", 0) == ()
    py_cls = SimpleNamespace(
        _cxx_methods_=(("foo", "int", ("int", "float"), (), "function"),)
    )
    klass = SimpleNamespace(_class=lambda: py_cls)
    assert _declared_types(klass, None, "foo", 2) == ("int", "float")
    assert _declared_types(klass, None, "bar", 2) == ()
    assert _declared_types(object(), None, "foo", 0) == ()


def test_call_func_bind_argument_handles_plain_and_declared_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _ArgClass:
        def __init__(self, member: int = 1) -> None:
            self.fMember = member

    monkeypatch.setitem(DECLARED, "_CallFuncArgClass", _ArgClass)
    assert _bind_argument(1, (), 0) == 1
    assert _bind_argument(1, ("int",), 0) == 1
    assert _bind_argument(1, ("_CallFuncArgClass",), 0) == 1
    made = _bind_argument(Cell(5, "int"), ("_CallFuncArgClass",), 0)
    assert isinstance(made, _ArgClass)
    assert made.fMember == 5
    templated = _bind_argument(Cell(7, "int"), ("_CallFuncArgClass<int>",), 0)
    assert templated.fMember == 7


def test_call_func_exec_int_unwraps_cells_and_void_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(DECLARED, "_CallFuncNone", lambda: None)
    cf = CallFunc()
    cf.method_name = "_CallFuncNone"
    assert ROOT.gInterpreter.CallFunc_ExecInt(cf) == 0

    monkeypatch.setitem(DECLARED, "_CallFuncCell", lambda: Cell(7, "int"))
    cf.method_name = "_CallFuncCell"
    assert ROOT.gInterpreter.CallFunc_ExecInt(cf) == 7


def test_call_func_exec_with_return_and_execute_with_args(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        DECLARED, "_CallFuncReturnObject", lambda: SimpleNamespace(fMember=9)
    )
    cf = CallFunc()
    cf.method_name = "_CallFuncReturnObject"
    ret = Cell(None)
    ROOT.gInterpreter.CallFunc_ExecWithReturn(cf, 0, ret)
    assert ret.value == [9]

    monkeypatch.setitem(DECLARED, "_CallFuncReturnInt", lambda: 4)
    cf.method_name = "_CallFuncReturnInt"
    ret = Cell(None)
    ROOT.gInterpreter.CallFunc_ExecWithReturn(cf, 0, ret)
    assert ret.value == [4]

    string_class = TClass.GetClass("std::string")
    overloads = string_class.GetListOfMethodOverloads("find")
    assert overloads.GetSize() == 1
    assert string_class.GetListOfMethodOverloads("absent").GetSize() == 0
    method = overloads.At(0)
    value = Cell(0, "unsigned long")
    args = [Cell("aaa")]
    ROOT.gInterpreter.ExecuteWithArgsAndReturn(method, Cell("blaaah"), args, 1, value)
    assert value.value == 2


def test_tclass_methods_keep_interpreted_and_pointer_lists() -> None:
    kept = [object()]
    INTERPRETED_METHODS["_CallFuncInterpreted"] = kept
    try:
        assert TClass("_CallFuncInterpreted")._methods() == kept
    finally:
        INTERPRETED_METHODS.pop("_CallFuncInterpreted", None)
    assert TClass("_CallFuncUnknown")._methods() == []
