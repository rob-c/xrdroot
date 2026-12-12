"""Tests for LinkDef/genreflex selection parsing, Meta reflection depth, cppyy, and Numba."""

from __future__ import annotations

import pytest

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pycint.library import selection
from xrdroot.pyroot import numbadeclare
from xrdroot.pyroot.core import reflection, troot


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
