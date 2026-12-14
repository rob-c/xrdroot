"""A saved dictionary can be read in a process without Clang or a native library."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest
from pycxx.native import Declaration, Dictionary

from xrdroot import cppyy
from xrdroot import pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.library import native


def test_registering_a_dictionary_is_lazy_and_cannot_cover_existing_names(tmp_path: Path) -> None:
    entry = Declaration("OptInExample", "namespace", "", "invalid", 1)
    function = Declaration("OptInExample::sum", "function_decl", "int (int)", "invalid", 2)
    dictionary = Dictionary(tmp_path / "missing.hpp", None, (entry, function), "unused")
    saved = tmp_path / "api.json"
    dictionary.write(saved)
    session = cppyy.load_native_dictionary(saved)
    assert session.describe("OptInExample::sum") == (function,)
    assert cppyy.gbl.OptInExample is ROOT.OptInExample
    assert "sum" in dir(ROOT.OptInExample)
    with pytest.raises(ValueError, match="OptInExample"):
        cppyy.load_native_dictionary(dictionary)


def test_native_libraries_require_an_explicit_header(tmp_path: Path, monkeypatch) -> None:
    def missing(*args):
        raise ImportError("no clang")

    with monkeypatch.context() as patch:
        patch.setattr(native.Dictionary, "generate", missing)
        with pytest.raises(UnsupportedFeatureError, match="xrdroot") as error:
            cppyy.load_library("libMissing", header="missing.hpp")
        assert "pip install" in str(error.value)

    def available(header, library):
        assert header == "example.hpp" and library == "libExample.so"
        decl = Declaration("DeferredLibrary", "namespace", "", "invalid", 1)
        return Dictionary(tmp_path / header, tmp_path / library, (decl,), "unused")

    monkeypatch.setattr(native.Dictionary, "generate", available)
    assert cppyy.load_library("libExample.so", header="example.hpp")
    assert ROOT.DeferredLibrary is cppyy.gbl.DeferredLibrary


def test_a_translated_macro_can_call_a_native_function(tmp_path: Path) -> None:
    pytest.importorskip("clang.cindex")
    if not shutil.which("clang++"):
        pytest.skip("Generating a native call requires clang++.")
    source = tmp_path / "algorithm.hpp"
    source.write_text("namespace NativeAlgorithm { int square(int x) {return x*x;} }")
    cppyy.load_native_dictionary(Dictionary.generate(source))
    assert ROOT.NativeAlgorithm.square(3) == 9
    assert ROOT.gInterpreter.Calc("NativeAlgorithm::square(7)") == 49


def test_compiled_metadata_supplies_the_class_layout(tmp_path: Path, monkeypatch) -> None:
    entries = (
        Declaration("AbiLayout", "namespace", "", "invalid", 1),
        Declaration("AbiLayout::Base", "struct_decl", "", "public", 2, size=1),
        Declaration("AbiLayout::Hit", "struct_decl", "", "public", 3, size=16),
        Declaration("AbiLayout::Hit::Base", "cxx_base_specifier", "AbiLayout::Base", "public", 3),
        Declaration("AbiLayout::Hit::energy", "field_decl", "double", "public", 4, offset_bits=64),
        Declaration("AbiLayout::Hit::scale", "cxx_method", "double (int)", "public", 5,
                    result="double", parameters=("int",), constant=True, virtual=True),
    )
    item = Dictionary(tmp_path / "missing.hpp", None, entries, "unused")
    monkeypatch.setattr(Dictionary, "from_library", lambda path: item)
    session = cppyy.load_compiled_dictionary(tmp_path / "example.so")
    assert session.describe("AbiLayout::Hit::scale") == (entries[-1],)
    cls = ROOT.TClass.GetClass("AbiLayout::Hit")
    assert cls.Size() == cppyy.sizeof("AbiLayout::Hit") == cppyy.sizeof(ROOT.AbiLayout.Hit) == 16
    assert cls.GetDeclFileLine() == 3
    assert ROOT.TClass.GetDict("AbiLayout::Hit").Size() == 16
    assert cls.GetDataMember("energy").GetOffset() == 8
    assert cls.GetMethodWithPrototype("scale", "int").GetReturnTypeName() == "double"
    assert cls.InheritsFrom("AbiLayout::Base")
    with pytest.raises(FileNotFoundError):
        cls.New()


def test_cppdef_can_opt_into_a_native_declaration(monkeypatch) -> None:
    def build(self, code):
        assert code == "namespace TrustedNative {}"
        entry = Declaration("TrustedNative", "namespace", "", "invalid", 1)
        return Dictionary(Path("unused.hpp"), None, (entry,), "unused")

    monkeypatch.setattr(native.Session, "declare", build)
    assert cppyy.cppdef("namespace TrustedNative {}", native=True)
    assert ROOT.TrustedNative is cppyy.gbl.TrustedNative


def test_a_native_class_is_constructed_from_its_dictionary_and_accepts_python_overrides() -> None:
    pytest.importorskip("clang.cindex")
    if not shutil.which("clang++"):
        pytest.skip("Generating a native call requires clang++.")
    assert cppyy.cppdef("""
    namespace NativeServices {
        struct Tool {
            virtual ~Tool() = default;
            virtual int factor() const {return 5;}
        };
        int apply(const Tool& t) {return t.factor() * 3;}
    }
    """, native=True)
    service = cppyy.gbl.NativeServices
    info = ROOT.TClass.GetClass(service.Tool)
    assert info.GetName() == "NativeServices::Tool"
    assert service.apply(info.New()) == 15

    class Custom(service.Tool):
        def factor(self):
            return 7

    assert service.apply(Custom()) == 21


def test_python_and_cpp_agree_on_scoped_interpreter_status_codes() -> None:
    assert ROOT.TInterpreter.EErrorCode.kProcessing == 99
    assert ROOT.gInterpreter.Calc("TInterpreter::EErrorCode::kProcessing") == 99


def test_a_shared_session_can_extend_only_its_own_namespace(monkeypatch) -> None:
    from pycxx.native import Session

    def parse(header, **flags):
        source = header.read_text()
        entries = [Declaration("Reopened", "namespace", "", "invalid", 1)]
        if "twice" in source:
            entry = Declaration("Reopened::twice", "function_decl", "int (int)", "public", 2)
            entries.append(entry)
        if "TFile" in source:
            entries.append(Declaration("TFile", "struct_decl", "", "public", 3))
        digest = hashlib.sha256(header.read_bytes()).hexdigest()
        return Dictionary(header, None, tuple(entries), digest)

    monkeypatch.setattr(Dictionary, "generate", parse)
    session = Session()
    assert cppyy.cppdef("namespace Reopened {}", native=session)
    old = ROOT.Reopened
    assert cppyy.cppdef("namespace Reopened { int twice(int); }", native=session)
    assert "twice" in dir(old)
    assert ROOT.Reopened.twice.cpp_name == "Reopened::twice"
    with pytest.raises(ValueError, match="TFile"):
        cppyy.cppdef("struct TFile {};", native=session)
    assert not session.describe("TFile")
    with pytest.raises(ValueError, match="Reopened"):
        cppyy.cppdef("namespace Reopened {}", native=Session())


def test_a_namespace_exports_the_entire_overload_set_with_the_most_derived_type() -> None:
    cppyy.cppdef("""
        namespace OverloadedRecords {
            struct Base {};
            struct Derived : Base {};
            int score(const Base&) { return 1; }
            int score(const Derived&) { return 2; }
        }
    """)
    ns = ROOT.OverloadedRecords
    assert ns.score(ns.Base()) == 1
    assert ns.score(ns.Derived()) == 2
    assert ns.score.__overload__("const Base&")(ns.Derived()) == 1


def test_reopening_a_namespace_keeps_overloads_separate_from_unrelated_namespaces() -> None:
    cppyy.cppdef("namespace TypesA { int pick(int i) {return i + 3;} }")
    cppyy.cppdef("namespace TypesB { int pick(int i) {return i + 6;} }")
    cppyy.cppdef("namespace TypesA { bool pick(bool b) {return b;} }")
    assert ROOT.TypesA.pick(2) == 5 and ROOT.TypesB.pick(2) == 8
    assert ROOT.TypesA.pick(True) is True
    assert ROOT.TypesA.pick.__overload__("int")(True) == 4
