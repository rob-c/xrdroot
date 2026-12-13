"""A saved dictionary can be read in a process without Clang or a native library."""

from __future__ import annotations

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
