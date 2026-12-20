"""A bulk read: one field's values a range at a time, and the reader's caches behind them."""

from __future__ import annotations

import numpy
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.fields import field_type
from xrdroot.pyroot.ntuple.metrics import _read_pages
from xrdroot.pyroot.ntuple.model import (
    RException,
    RFieldBase,
    _bulk_all_set,
    _bulk_index,
    _bulk_mappable,
)
from xrdroot.pyroot.ntuple.reading import RActiveEntryToken
from xrdroot.pyroot.ntuple.views import RNTupleLocalIndex
from xrdroot.pyroot.stl import std


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _written(name: str = "ntpl", clusters: int = 1) -> str:
    """An RNTuple of ten entries, one cluster per ``clusters`` of them, written from a model."""
    path = "bulk.root"
    model = ROOT.RNTupleModel.Create()
    number = model.MakeField["int"]("n")
    words = model.MakeField["std::vector<std::string>"]("w")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), name, path)
    for at in range(10):
        number[0] = at
        words.clear()
        for _ in range(at % 3):
            words.push_back(str(at))
        writer.Fill()
        if at % clusters == clusters - 1:
            writer.CommitCluster()
    writer._destruct()
    return path


def test_a_bulk_read_hands_out_the_range_it_read() -> None:
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    bulk = reader.GetModel().CreateBulk("n")
    mask = numpy.zeros(10, dtype=bool)
    first = bulk.ReadBulk(RNTupleLocalIndex(0, 0), mask, 5)
    assert [first[at] for at in range(5)] == [0, 1, 2, 3, 4]
    # A simple field reads its whole range whatever the mask says, and a subrange of it
    # is the same array, one value along: that address is what a macro's pointer is.
    again = bulk.ReadBulk(RNTupleLocalIndex(0, 1), mask, 1)
    assert again == first + 1 and first[1:] == again
    assert (again - first, again - 1) == (1, first)
    assert again.Get() == 1 and again.at(0) == 1 and again.size() == 4
    assert repr(again).startswith("<bulk of 4 values at 1>")
    wider = bulk.ReadBulk(RNTupleLocalIndex(0, 0), mask, 10)
    assert [wider[at] for at in range(10)] == list(range(10))
    assert [wider[at] for at in range(3)] == [0, 1, 2] and again == first + 1


def test_a_bulk_read_of_a_collection_reads_only_what_the_mask_asks_for() -> None:
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    bulk = reader.GetModel().CreateBulk("w")
    mask = numpy.array([at % 2 == 0 for at in range(10)])
    first = bulk.ReadBulk(RNTupleLocalIndex(0, 0), mask, 5)
    assert [len(word) for word in first] == [0, 0, 2, 0, 1]
    # An unmasked value stays as the array's default, and a later read of it fills it.
    later = bulk.ReadBulk(RNTupleLocalIndex(0, 1), numpy.zeros(1, dtype=bool), 1)
    assert len(later[0]) == 0
    later = bulk.ReadBulk(RNTupleLocalIndex(0, 1), numpy.ones(1, dtype=bool), 1)
    assert [str(one) for one in later[0]] == ["1"]


def test_a_bulk_read_into_adopted_memory_fills_it_and_refuses_a_range_past_it() -> None:
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    bulk = reader.GetModel().CreateBulk("w")
    buffer = [std.vector["string"]() for _ in range(4)]
    bulk.AdoptBuffer(buffer, len(buffer))
    own = bulk.ReadBulk(RNTupleLocalIndex(0, 0), None, 4)
    assert [len(word) for word in buffer] == [0, 1, 2, 0]
    assert own[2].size() == 2
    with pytest.raises(RException, match="beyond the adopted buffer"):
        bulk.ReadBulk(RNTupleLocalIndex(0, 0), None, 5)


def test_a_bulk_read_set_aside_is_the_same_array_under_another_name() -> None:
    """``RBulkValues b(std::move(a))``: ROOT's move gives the same array, and the address a
    read hands back is the one it handed back before."""
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    bulk = reader.GetModel().CreateBulk("n")
    address = bulk.ReadBulk(RNTupleLocalIndex(0, 0), None, 10)
    moved = RFieldBase.RBulkValues(ROOT.std.move(bulk))
    assert moved.ReadBulk(RNTupleLocalIndex(0, 0), None, 10) == address
    assert "10 values" in repr(moved)
    with pytest.raises(RException, match="made by RNTupleModel::CreateBulk"):
        RFieldBase.RBulkValues()


def test_a_model_no_reader_holds_has_no_pages_to_read_a_bulk_from() -> None:
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("n")
    with pytest.raises(Exception, match="invalid field name: other"):
        model.CreateBulk("other")
    with pytest.raises(Exception, match="this model has no reader"):
        model.CreateBulk("n")


@pytest.mark.parametrize(
    ("cxx", "whole"),
    [
        ("int", True),
        ("ROOT::RNTupleCardinality<std::uint64_t>", True),
        ("std::vector<int>", True),
        ("std::array<int,2>", True),
        ("std::array<std::array<int,2>,2>", True),
        ("std::vector<std::array<int,2>>", True),
        ("std::vector<std::vector<int>>", False),
        ("std::vector<std::string>", False),
        ("std::string", False),
        ("std::optional<int>", False),
        ("std::variant<int,float>", False),
        ("std::bitset<8>", False),
        ("TLorentzVector", False),
    ],
)
def test_a_bulk_reads_a_whole_range_only_where_the_type_is_laid_out_as_the_file_keeps_it(
    cxx, whole
) -> None:
    found = field_type(cxx)
    assert _bulk_all_set(found) is whole


def test_a_mapped_type_is_one_the_file_keeps_as_memory() -> None:
    assert _bulk_mappable(field_type("std::array<std::array<int,2>,2>"))
    assert not _bulk_mappable(field_type("std::array<std::vector<int>,2>"))
    assert not _bulk_mappable(field_type("std::optional<int>"))
    # A class whose members are all mapped is laid out as memory too, as ROOT's traits say.
    assert _bulk_mappable(field_type("TLorentzVector"))


def test_a_bulk_index_is_a_cluster_and_an_index_in_it() -> None:
    assert _bulk_index(RNTupleLocalIndex(2, 7)) == (2, 7)
    assert _bulk_index(3) == (0, 3)


def test_a_pointer_of_a_bulk_writes_through_and_refuses_a_place_past_the_array() -> None:
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    bulk = reader.GetModel().CreateBulk("n")
    address = bulk.ReadBulk(RNTupleLocalIndex(0, 0), None, 3)
    address[0] = 42
    assert address.Get() == 42
    with pytest.raises(IndexError, match="past the 3 values"):
        address.at(3)


def test_a_reader_counts_the_clusters_and_pages_its_caches_hold() -> None:
    """ROOT's reader holds the cluster it read and the one after it, and drops the one it
    moved past; a page an unpinned cluster no longer holds is gone from the page pool."""
    path = _written(clusters=1)
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    reader.EnableMetrics()
    counters = reader.GetMetrics()

    def count(name: str) -> int:
        return counters.GetCounter(f"RNTupleReader.RPageSourceFile.{name}").GetValueAsInt()

    reader.LoadEntry(0)
    reader.LoadEntry(1)
    assert count("RClusterPool.nCluster") == 1
    loaded = count("nClusterLoaded")
    reader.LoadEntry(0)
    assert count("nClusterLoaded") > loaded

    token = reader.CreateActiveEntryToken()
    assert token.GetEntryNumber() == 2**64 - 1
    with pytest.raises(RException, match="entry number 10 out of range"):
        token.SetEntryNumber(10)
    token.SetEntryNumber(0)
    before = count("RPagePool.nPage")
    reader.LoadEntry(0)
    assert count("RPagePool.nPage") >= before
    token.SetEntryNumber(0)  # the same number again pins nothing more
    token.SetEntryNumber(2)  # replacing the entry pins the new one before letting the old go
    assert token.GetEntryNumber() == 2
    token.Reset()
    assert token.GetEntryNumber() == 2**64 - 1
    token.Reset()  # a token with no entry has nothing to let go


def test_a_token_outlives_the_reader_it_was_made_from() -> None:
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    token = reader.CreateActiveEntryToken()
    reader.reset()
    token.SetEntryNumber(0)
    assert token.GetEntryNumber() == 0
    token.Reset()
    assert token.GetEntryNumber() == 2**64 - 1


def test_a_token_copies_the_entry_it_names_and_pins_it_again() -> None:
    path = _written()
    reader = ROOT.RNTupleReader.Open("ntpl", path)
    first = reader.CreateActiveEntryToken()
    assert RActiveEntryToken().GetEntryNumber() == 2**64 - 1
    first.SetEntryNumber(0)
    copy = first.__copy__()
    assert copy.GetEntryNumber() == 0
    assert first.__deepcopy__({}).GetEntryNumber() == 0
    first.Reset()
    assert copy.GetEntryNumber() == 0


def test_the_pages_of_a_cluster_are_accounted_for_as_they_are_read() -> None:
    written = _written(clusters=5)
    with xrdroot.open_root(written) as opened:
        store = opened["ntpl"]._store
        cluster = next(iter(store.clusters(0)))
        counters = {"szReadPayload": 0, "szUnzip": 0, "nReadV": 0, "nRead": 0, "nPageRead": 0}
        _read_pages(counters, [
            (int(column.offsets[0]), int(column.sizes[0]), bool(column.checked[0]),
             store.schema.columns[column_id], int(column.counts[0]), column_id)
            for column_id, column in enumerate(cluster.columns) if not column.suppressed
        ])  # fmt: skip
    assert counters["nReadV"] == 1 and counters["nPageRead"] == len(
        [one for one in cluster.columns if not one.suppressed]
    )
    assert counters["szReadPayload"] > 0 and counters["szUnzip"] > 0
