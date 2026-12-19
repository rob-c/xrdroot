"""The slot readers of a data source, and the types a data source's columns have.

A program's own ``RDataSource`` hands the event loop a reader per slot, and what the reader
gives back is the C++ object of the column's type - a ``std::vector<unsigned char>`` whose
``size()`` is a call - not the Python list a reader of the engine's own columns happens to
hold. ROOT's ``RSqliteDS`` also names the type of a column it can only guess from the first
row ``void *``, which is not how the engine spells it.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.pyroot.rdf import datasources
from xrdroot.pyroot.rdf.datasources import RSqliteDS
from xrdroot.pyroot.rdf.readers import RColumnReaderBase, RDataSource, _canonical
from xrdroot.rdf.tabular import Columns


def _source() -> RDataSource:
    """A data source of one row of each kind a reader hands back."""
    columns = {
        "n": np.array([7], dtype=np.int64),
        "bytes": np.empty(1, dtype=object),
        "nested": np.empty(1, dtype=object),
    }
    columns["bytes"][0] = np.array([49, 50], dtype=np.uint8)
    columns["nested"][0] = np.array([1, 2, 3], dtype=np.int32)
    kinds = {"n": "Long64_t", "bytes": "std::vector<unsigned char>",
             "nested": "std::vector<int>"}  # fmt: skip
    return RDataSource(Columns(columns, kinds, "TestDS"))


def test_a_reader_gives_a_column_as_the_cpp_type_it_has() -> None:
    """``(*reader->TryGet<std::vector<unsigned char>>(0))[0]`` is a byte of a vector."""
    source = _source()
    source.Initialize()
    source.SetEntry(0, 0)
    reader = source.GetColumnReaders(0, "bytes", "std::vector<unsigned char>")
    value = reader.TryGet["std::vector<unsigned char>"](0)
    # A NumPy row of bytes is no std::vector: its size is a number and not a call.
    expect((value.size(), 2), (value[0], 49), (list(value), [49, 50]))


def test_a_reader_of_a_number_gives_a_python_number() -> None:
    source = _source()
    reader = source.GetColumnReaders(0, "n", "Long64_t")
    assert reader.TryGet["long long"](0) == 7


def test_a_reader_of_a_collection_gives_the_vector_of_its_elements() -> None:
    source = _source()
    reader = source.GetColumnReaders(0, "nested", "std::vector<int>")
    assert list(reader.TryGet["std::vector<int>"](0)) == [1, 2, 3]


def test_a_copy_of_a_reader_reads_the_slot_of_the_source_it_came_from() -> None:
    """A ``std::vector<std::unique_ptr<RColumnReaderBase>>`` holds the reader, not a copy of
    the data source behind it, so what ``SetEntry`` puts in reaches the reader."""
    columns = Columns({"n": np.array([1, 2], dtype=np.int64)}, {"n": "Long64_t"}, "TestDS")
    source = RDataSource(columns)
    source.SetNSlots(2)
    readers = [source.GetColumnReaders(slot, "n", "Long64_t") for slot in range(2)]
    kept = ROOT.std.vector["std::unique_ptr<ROOT::Detail::RDF::RColumnReaderBase>"]()
    for reader in readers:
        kept.push_back(reader)
    expect((kept[0] is readers[0], True), (kept[1] is readers[1], True))
    source.Initialize()
    source.GetEntryRanges()
    for slot in range(2):
        assert source.SetEntry(slot, 0)
        assert readers[slot].TryGet["long long"](slot) == 1
        assert kept[slot].TryGet["long long"](slot) == 1


def test_a_reader_base_of_a_programs_own_reads_through_its_GetImpl() -> None:
    class Fixed(RColumnReaderBase):
        def GetImpl(self, entry: int) -> Any:
            return 42

    reader = Fixed()
    expect((reader.TryGet["long long"](0), 42), (reader.__copy__() is reader, True),
           (reader.__deepcopy__({}) is reader, True))  # fmt: skip


def test_a_reader_base_with_no_GetImpl_is_refused() -> None:
    with pytest.raises(NotImplementedError, match="from GetImpl"):
        RColumnReaderBase().GetImpl(0)


def test_a_pointer_type_is_one_type_however_it_is_spelled() -> None:
    """``GetTypeName`` says ``void *`` and a ``typeid`` says ``void*``: one type."""
    expect((_canonical("void *"), "void*"), (_canonical("void*"), "void*"),
           (_canonical("std::string"), "string"))  # fmt: skip


def test_an_sqlite_column_with_no_declared_type_is_a_void_pointer(
    monkeypatch: Any,
) -> None:
    """SQLite keeps no declaration for a column of type ``NULL``, so ROOT types it by its
    first value - ``void *``, spelled with the space ROOT's own name for it has."""
    monkeypatch.setattr(
        datasources, "sqlite_source",
        lambda fileName, query: Columns({"fnull": np.array([None], dtype=object)},
                                        {"fnull": "void*"}, "RSqliteDS"))  # fmt: skip
    rds = RSqliteDS("a.sqlite", "SELECT * FROM t")
    assert str(rds.GetTypeName("fnull")) == "void *"
    assert rds.GetColumnReaders(0, "fnull", "void*").TryGet["void*"](0) is None


def test_an_sqlite_query_sqlite_refuses_is_a_runtime_error(tmp_path: Any) -> None:
    """ROOT's ``RSqliteDS`` throws ``std::runtime_error``, so a C++ test's
    ``EXPECT_THROW(..., std::runtime_error)`` takes it."""
    import sqlite3

    path = tmp_path / "empty.sqlite"
    with sqlite3.connect(str(path)):
        pass
    with pytest.raises(RuntimeError, match="incomplete input"):
        RSqliteDS(str(path), "").GetColumnNames()
    with pytest.raises(RuntimeError, match="no such table"):
        RSqliteDS("", "SELECT * FROM t").GetColumnNames()
