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
