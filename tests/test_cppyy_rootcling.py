"""The fixture comes from ROOT 6.40.04, regenerated in tests/data/rootcling with
'rootcling -f Data.cxx -s libData.dylib Data.hpp DataLinkDef.h'.
Only the headers and persisted metadata are required by xrdroot.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from xrdroot import cppyy
from xrdroot import pyroot as ROOT
from xrdroot.buffer import Buffer
from xrdroot.errors import FormatError, UnsupportedFeatureError
from xrdroot.pycint.library import pcm


def _reading():
    path = Path(__file__).parent / "data" / "rootcling" / "libData_rdict.pcm"
    assert cppyy.load_reflection_info(str(path))
    return ROOT.TClass.GetClass("experiment::Reading")


def test_a_compiled_root_dictionary_describes_layout_without_loading_the_library() -> None:
    cls = _reading()
    assert cls.HasDictionary()
    assert ROOT.TClass.GetDict("experiment::Reading").GetName() == "experiment::Reading"
    assert cls.Size() == cppyy.sizeof("experiment::Reading") == 40
    assert cls.InheritsFrom("experiment::Data")
    assert ROOT.TClass.GetClass("experiment::Data").Size() == 4
    with pytest.raises(UnsupportedFeatureError, match="header"):
        cls.New()


def test_a_rootcling_dictionary_preserves_field_offsets_and_array_bounds() -> None:
    cls = _reading()
    assert cls.GetDataMember("pt").GetOffset() == 8
    bins = cls.GetDataMember("bins")
    assert bins.GetOffset() == 16 and bins.GetTypeName() == "int"
    assert bins.GetArrayDim() == 2
    assert [bins.GetMaxIndex(i) for i in range(2)] == [2, 3]


def test_an_unknown_dictionary_layout_or_invalid_dimension_is_refused(monkeypatch) -> None:
    with pytest.raises(UnsupportedFeatureError, match="TProtoClass version 3"):
        pcm._record(Buffer(struct.pack(">IH", 0x40000002, 3)))
    monkeypatch.setattr(pcm, "_named", lambda buf: ("broken", ""))
    with pytest.raises(FormatError, match="negative"):
        pcm._field(Buffer(struct.pack(">IHqiqi", 0x4000001a, 2, 0, 0, 0, -1)))


@pytest.fixture
def catalogue(monkeypatch):
    """The executable layout takes precedence only for this test."""
    from xrdroot.pycint.library import native
    from xrdroot.pyroot.core import reflection

    records = {}
    monkeypatch.setattr(native, "NATIVE_CLASSES", records)
    monkeypatch.setattr(reflection, "NATIVE_CLASSES", records)
    monkeypatch.setattr(reflection, "LOADED_CLASSES", {})
    yield records


def _data_dictionary(path: Path, bins: str = "int[2][3]"):
    from pycxx.native import Declaration, Dictionary

    entries = (
        Declaration("experiment", "namespace", "", "invalid", 1),
        Declaration("experiment::Data", "struct_decl", "", "public", 1, size=4),
        Declaration("experiment::Data::id", "field_decl", "int", "public", 1, offset_bits=0),
        Declaration("experiment::Reading", "struct_decl", "", "public", 1, size=40),
        Declaration("experiment::Reading::Data", "cxx_base_specifier", "experiment::Data",
                    "public", 1),
        Declaration("experiment::Reading::pt", "field_decl", "double", "public", 1,
                    offset_bits=64),
        Declaration("experiment::Reading::bins", "field_decl", bins, "public", 1,
                    offset_bits=128),
    )
    return Dictionary(path, None, entries, "unused")


def test_a_rootmap_selects_only_the_header_from_the_matching_library(tmp_path: Path) -> None:
    path = tmp_path / "libData_rdict.pcm"
    rootmap = tmp_path / "libData.rootmap"
    first = "[ libOther.so ]\nheader Other.h\n[ libData.dylib libExtra.so ]\nheader Data.hpp\n"
    rootmap.write_text(first)
    expected = tmp_path / "Data.hpp"
    expected.touch()
    assert pcm.companion(path) == expected.resolve()
    rootmap.write_text(first + "header More.hpp\n")
    with pytest.raises(ValueError, match="unique header"):
        pcm.companion(path)


def test_only_a_matching_abi_can_publish_executable_rootcling_classes(
    tmp_path: Path, monkeypatch, catalogue,
) -> None:
    from dataclasses import replace

    from pycxx.native import Dictionary

    path = Path(__file__).parent / "data" / "rootcling" / "libData_rdict.pcm"
    binary = tmp_path / "native.so"
    item = _data_dictionary(tmp_path / "unneeded.hpp")
    with pytest.raises(ValueError, match="compiled dictionary"):
        cppyy.load_rootcling_dictionary(path, compiled=binary, header="extra.hpp")
    monkeypatch.setattr(Dictionary, "from_library", lambda path: replace(item, declarations=()))
    with pytest.raises(ValueError, match="missing"):
        cppyy.load_rootcling_dictionary(path, compiled=binary)
    broken = _data_dictionary(item.header, "int[3][2]")
    monkeypatch.setattr(Dictionary, "from_library", lambda path: broken)
    with pytest.raises(ValueError, match="experiment::Reading"):
        cppyy.load_rootcling_dictionary(path, compiled=binary)
    assert not catalogue and not hasattr(ROOT, "experiment")
    monkeypatch.setattr(Dictionary, "from_library", lambda path: item)
    session = cppyy.load_rootcling_dictionary(path, compiled=binary)
    assert session.dictionaries == (item,)
    assert ROOT.TClass.GetClass("experiment::Reading").GetDataMember("bins").GetArrayDim() == 2


def test_executable_pcm_loading_distinguishes_clang_modules_from_rootcling_layouts(
    monkeypatch, catalogue,
) -> None:
    from pycxx.native import Dictionary

    directory = Path(__file__).parent / "data" / "rootcling"
    header = directory / "Data.hpp"
    item = _data_dictionary(header)
    monkeypatch.setattr(Dictionary, "generate", lambda h, lib: item)
    assert cppyy.load_reflection_info(str(directory / "libData_rdict.pcm"), header=header)
    assert "experiment::Reading" in catalogue
    monkeypatch.setattr(Dictionary, "from_module", lambda h, lib: Dictionary(h, lib, (), ""))
    assert cppyy.load_reflection_info("Module.pcm")


def test_a_saved_layout_and_header_can_construct_and_call_a_real_cpp_object(
    tmp_path: Path, catalogue,
) -> None:
    import shutil

    from pycxx.native import Dictionary, Session

    pytest.importorskip("clang.cindex")
    if not shutil.which("clang++"):
        pytest.skip("Generating a native call requires clang++.")
    directory = Path(__file__).parent / "data" / "rootcling"
    session = cppyy.load_rootcling_dictionary(
        directory / "libData_rdict.pcm", header=directory / "Data.hpp"
    )
    cls = ROOT.TClass.GetClass("experiment::Reading")
    obj = cls.New()
    obj.id = 6
    assert obj.times(7) == 42
    assert cls.GetDataMember("bins").GetMaxIndex(1) == 3
    assert cls.GetMethodWithPrototype("times", "int").GetReturnTypeName() == "int"
    binary = session.compile_dictionary(session.dictionaries[0], tmp_path / "reusable.so")
    other = Session(compiler="missing-compiler")
    other.register(Dictionary.from_library(binary))
    reading = other.gbl.experiment.Reading()
    reading.id = 9
    assert reading.times(8) == 72
