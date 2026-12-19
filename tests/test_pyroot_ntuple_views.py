"""Views, processors and descriptors read as ROOT reads them: local indices, void views,
casts, an entry set spread over several RNTuples, and a descriptor searched by name."""

from __future__ import annotations

import pytest
from pycxx.runtime.cells import Cell
from pycxx.runtime.objects import held

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.model import RException
from xrdroot.pyroot.ntuple.views import RNTupleLocalIndex, RNTupleLocalRange


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _vectors(path: str = "v.root", name: str = "v") -> None:
    """Two clusters: entries 0 and 1 hold three and two items, entries 2 and 3 hold none
    and four - which is what says a range's numbers are the cluster's own."""
    with xrdroot.create(path) as f:
        ntuple = f.rntuple(name, {"v": "std::vector<std::int32_t>"})
        ntuple.extend([{"v": [1, 2, 3]}, {"v": [4, 5]}])
        ntuple.commit_cluster()
        ntuple.extend([{"v": []}, {"v": [6, 7, 8, 9]}])


def _scalars(path: str = "s.root", name: str = "ntpl") -> None:
    with xrdroot.create(path) as f:
        ntuple = f.rntuple(name, {"pt": "float", "n": "std::int32_t"})
        ntuple.extend([{"pt": 42.0, "n": 7}, {"pt": 137.0, "n": -8}])


# -- a collection's range, in its cluster's numbers --------------------------------------


def test_a_collections_range_names_its_items_by_cluster_and_place() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    collection = reader.GetCollectionView("v")
    assert [collection(entry) for entry in range(4)] == [3, 2, 0, 4]
    # Every entry but the two in the second cluster is at its own number; a local index
    # names an entry the same way, so both say the same size.
    assert collection(RNTupleLocalIndex(0, 1)) == 2
    assert collection(RNTupleLocalIndex(1, 1)) == 4
    first = collection.GetCollectionRange(1)
    assert first.size() == 2
    assert list(first) == [RNTupleLocalIndex(0, 3), RNTupleLocalIndex(0, 4)]
    second = collection.GetCollectionRange(3)
    assert [held(index) for index in (second.begin(), second.end())] == [
        RNTupleLocalIndex(1, 0), RNTupleLocalIndex(1, 4)]  # fmt: skip
    with pytest.raises(RException, match="is out of bounds for cluster 1"):
        collection(RNTupleLocalIndex(1, 9))


def test_a_views_local_index_reads_the_item_the_cluster_holds() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    items = reader.GetCollectionView("v").GetView["int"]("_0")
    second = reader.GetCollectionView("v").GetCollectionRange(3)
    assert [items(index) for index in second] == [6, 7, 8, 9]
    assert [items(index) for index in range(4)] == [1, 2, 3, 4]
    # A collection's view numbers its items the cluster's way, so its range does too.
    assert items.GetFieldRange().size() == 9
    assert list(items.GetFieldRange())[:5] == [RNTupleLocalIndex(0, at) for at in range(5)]
    with pytest.raises(RException, match="is out of bounds for cluster 1"):
        items(RNTupleLocalIndex(1, 9))


def test_a_collections_view_is_the_direct_access_view_of_its_items() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    direct = reader.GetCollectionView("v").GetDirectAccessView["int"]("_0")
    assert [direct(entry) for entry in range(4)] == [1, 2, 3, 4]


def test_a_collections_item_that_is_a_collection_is_a_collection_itself() -> None:
    with xrdroot.create("nn.root") as f:
        ntuple = f.rntuple("nn", {"nn": "std::vector<std::vector<std::int32_t>>"})
        ntuple.extend([{"nn": [[1, 2], [3]]}])
    reader = ROOT.RNTupleReader.Open("nn", "nn.root")
    outer = reader.GetCollectionView("nn")
    assert outer(0) == 2
    inner = outer.GetCollectionView("_0")
    assert [inner(index) for index in range(2)] == [2, 1]


def test_a_view_reads_a_range_of_values_into_a_buffer_of_its_own_or_the_programs() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    items = reader.GetCollectionView("v").GetView["int"]("_0")
    first = reader.GetCollectionView("v").GetCollectionRange(0)
    bulk = items.CreateBulk()
    assert list(bulk.ReadBulk(first)) == [1, 2, 3]
    lent = [0, 0, 0, 0]
    bulk.AdoptBuffer(lent, 4)
    second = reader.GetCollectionView("v").GetCollectionRange(3)
    bulk.ReadBulk(second)
    assert lent == [6, 7, 8, 9]


# -- void views, bound values and casts --------------------------------------------------


def test_a_void_view_reads_into_memory_the_program_lends_and_shows_what_it_read() -> None:
    _scalars()
    reader = ROOT.RNTupleReader.Open("ntpl", "s.root")
    view = reader.GetView["void"]("pt")
    assert view(0) is None
    assert view.GetValue().GetRef["float"]() == 42.0
    assert view.GetField().GetFieldName() == "pt"
    assert view.GetField().GetTypeName() == "float"
    cell = Cell(0.0, "float")
    bound = reader.GetView["void"]("pt", cell)
    assert bound(1) is None and cell.value == 137.0
    # A view of its own value: what it reads is not the memory bound before.
    bound.EmplaceNew()
    bound(0)
    assert bound.GetValue().GetRef["float"]() == 42.0 and cell.value == 137.0


def test_a_typed_view_binds_memory_and_hands_out_the_value_it_read() -> None:
    _scalars()
    reader = ROOT.RNTupleReader.Open("ntpl", "s.root")
    view = reader.GetView["float"]("pt", None)
    first, second = Cell(0.0, "float"), Cell(0.0, "float")
    view.Bind(first)
    assert view(0) == 42.0 and first.value == 42.0
    view.BindRawPtr(second)
    assert view(1) == 137.0 and second.value == 137.0


def test_a_view_casts_between_number_families_and_refuses_what_does_not_fit() -> None:
    with xrdroot.create("c.root") as f:
        kinds = {"f": "float", "big": "std::uint64_t", "v": "std::vector<float>"}
        ntuple = f.rntuple("ntpl", kinds)
        ntuple.extend([{"f": 1.5, "big": 2**64 - 1, "v": [1.0, 2.0]}])
    reader = ROOT.RNTupleReader.Open("ntpl", "c.root")
    assert reader.GetView["double"]("f")(0) == 1.5
    assert reader.GetView["float"]("f")(0) == 1.5
    whole = Cell(0, "int")
    narrow = reader.GetView("big", whole, "std::int64_t")
    with pytest.raises(RException, match="value out of range: 18446744073709551615 for type L"):
        narrow(0)
    vector = ROOT.std.vector["double"]()
    as_double = reader.GetView("v", vector, "std::vector<double>")
    as_double(0)
    assert list(vector) == [1.0, 2.0]
    expected = ROOT.std.vector["double"]([1.0, 2.0])
    assert as_double.GetValue().GetRef["std::vector<double>"]() == expected
    assert as_double.GetField().GetTypeName() == "std::vector<double>"
    # A real number is not read as an integer, at a call of the view - as ROOT's own
    # field mapping refuses one when the values are read.
    with pytest.raises(RException, match="unexpected on-disk type"):
        reader.GetView("v", vector, "std::vector<int>")(0)
    with pytest.raises(RException, match="a real number is not read as an integer"):
        reader.GetView["int"]("f")(0)


def test_a_view_of_a_field_the_rntuple_has_not_says_so_in_roots_words() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    with pytest.raises(RException, match="no field named 'nope' in RNTuple 'v'"):
        reader.GetView["int"]("nope")
    with pytest.raises(RException, match="no field named 'nope' in RNTuple 'v'"):
        reader.GetCollectionView("nope")
    collection = reader.GetCollectionView("v")
    with pytest.raises(RException, match="no field named 'nope' in collection 'v'"):
        collection.GetView["int"]("nope")
    with pytest.raises(RException, match="no field named 'nope' in collection 'v'"):
        collection.GetCollectionView("nope")


def test_a_view_asked_for_a_number_past_its_column_says_it_is_out_of_bounds() -> None:
    _scalars()
    reader = ROOT.RNTupleReader.Open("ntpl", "s.root")
    with pytest.raises(RException, match="out of bounds"):
        reader.GetView["float"]("pt")(2)


def test_a_field_range_of_an_rntuple_with_no_entries_is_refused() -> None:
    with xrdroot.create("e.root") as f:
        f.rntuple("ntpl", {"pt": "float"})
    reader = ROOT.RNTupleReader.Open("ntpl", "e.root")
    with pytest.raises(RException, match="field iteration over empty fields is unsupported"):
        reader.GetView["void"]("pt").GetFieldRange()


# -- the descriptor ---------------------------------------------------------------------


def test_a_descriptor_finds_its_fields_columns_and_clusters_by_name_and_by_number() -> None:
    _scalars()
    reader = ROOT.RNTupleReader.Open("ntpl", "s.root")
    descriptor = reader.GetDescriptor()
    pt = descriptor.FindFieldId("pt")
    field = descriptor.GetFieldDescriptor(pt)
    assert field.GetFieldName() == "pt" and field.GetTypeName() == "float"
    assert field.GetLogicalId() == pt and field.GetParentId() == 0
    assert not field.IsProjectedField()
    assert descriptor.GetFieldDescriptor("n").GetFieldName() == "n"
    assert descriptor.FindFieldId("nope") == ROOT.kInvalidDescriptorId
    column = descriptor.FindPhysicalColumnId(pt, 0, 0)
    assert column != ROOT.kInvalidDescriptorId
    assert descriptor.FindPhysicalColumnId(pt, 0, 5) == ROOT.kInvalidDescriptorId
    assert descriptor.FindClusterId(column, 0) == 0
    assert descriptor.FindClusterId(column, 9) == ROOT.kInvalidDescriptorId
    cluster = descriptor.GetClusterDescriptor(0)
    assert cluster.GetNEntries() == 2 and cluster.GetPageRange(column).GetNPages() == 1
    with pytest.raises(KeyError):
        descriptor.GetFieldDescriptor(999)


# -- a chain and a join of RNTuples -----------------------------------------------------


def _chain(name: str, path: str, start: int, count: int, x: str = "double") -> None:
    with xrdroot.create(path) as f:
        ntuple = f.rntuple(name, {"x": x, "ok": bool})
        ntuple.extend([{"x": [start + at][0] * 1.0, "ok": True} for at in range(count)])


def test_a_chain_names_itself_and_counts_the_entries_it_has_read() -> None:
    _chain("a", "a.root", 0, 2)
    _chain("b", "b.root", 2, 1)
    processor = ROOT.RNTupleProcessor.CreateChain([["a", "a.root"], ["b", "b.root"]])
    assert processor.GetProcessorName() == "a"
    named = ROOT.RNTupleProcessor.CreateChain([["a", "a.root"]], "mine")
    assert named.GetProcessorName() == "mine"
    x = processor.RequestField["double"]("x")
    seen = []
    for entry in processor:
        seen.append((entry, processor.GetCurrentEntryNumber(),
                     processor.GetCurrentProcessorNumber(),
                     processor.GetNEntriesProcessed(), x.value))  # fmt: skip
    assert seen == [(0, 0, 0, 1, 0.0), (1, 1, 0, 2, 1.0), (2, 2, 1, 3, 2.0)]
    assert x.HasValue()


def test_a_chain_says_which_entries_a_field_is_missing_from() -> None:
    _chain("a", "a.root", 0, 2)
    with xrdroot.create("c.root") as f:
        f.rntuple("c", {"x": "double"}).extend([{"x": 5.0}])
    processor = ROOT.RNTupleProcessor.CreateChain([["a", "a.root"], ["c", "c.root"]])
    ok = processor.RequestField["bool"]("ok")
    assert [ok.HasValue() for _ in processor] == [True, True, False]
    assert ok.value is True  # the last value read stays, as ROOT leaves it


def test_a_chain_refuses_to_be_made_of_no_rntuple() -> None:
    with pytest.raises(RException, match="at least one RNTuple must be provided"):
        ROOT.RNTupleProcessor.CreateChain([])


def test_a_join_pairs_entries_by_their_join_fields_and_says_when_none_matches() -> None:
    with xrdroot.create("main.root") as f:
        f.rntuple("main", {"i": "std::int32_t", "px": "float"}).extend(
            [{"i": [0, 1, 2][_at], "px": [1.0, 2.0, 3.0][_at]} for _at in range(3)]
        )  # fmt: skip
    with xrdroot.create("aux.root") as f:
        f.rntuple("aux", {"i": "std::int32_t", "py": "float"}).extend(
            [{"i": [1, 0][_at], "py": [10.0, 20.0][_at]} for _at in range(2)]
        )  # fmt: skip
    processor = ROOT.RNTupleProcessor.CreateJoin(["main", "main.root"], ["aux", "aux.root"], ["i"])
    py = processor.RequestField["float"]("aux.py")
    px = processor.RequestField["float"]("px")
    seen = [(px.value, py.value, py.HasValue()) for _ in processor]
    assert seen == [(1.0, 20.0, True), (2.0, 10.0, True), (3.0, 10.0, False)]


def test_a_join_refuses_what_root_refuses_before_it_reads_anything() -> None:
    _chain("a", "a.root", 0, 2)
    _chain("b", "b.root", 0, 2)
    with pytest.raises(RException, match="a maximum of four join fields is allowed"):
        ROOT.RNTupleProcessor.CreateJoin(
            ["a", "a.root"], ["b", "b.root"], ["x", "y", "z", "w", "v"])  # fmt: skip
    with pytest.raises(RException, match="join fields must be unique"):
        ROOT.RNTupleProcessor.CreateJoin(["a", "a.root"], ["b", "b.root"], ["x", "x"])
    processor = ROOT.RNTupleProcessor.CreateJoin(["a", "a.root"], ["b", "b.root"], ["nope"])
    missing = 'could not find join field "nope" in primary processor "a"'
    with pytest.raises(RException, match=missing):
        processor.RequestField["double"]("x")  # fmt: skip


def test_a_processor_prints_its_composition_as_boxes() -> None:
    _chain("a", "a.root", 0, 2)
    chain = ROOT.RNTupleProcessor.CreateChain([["a", "a.root"], ["a", "a.root"]])
    stream = ROOT.std.ostringstream()
    chain.PrintStructure(stream)
    edge = "+-----------------------------+\n"
    row = "| a                           |\n"
    where = "| a.root                      |\n"
    assert stream.str() == (edge + row + where + edge) * 2


def test_a_processor_loads_an_entry_by_its_number_and_says_which_it_could_not() -> None:
    _chain("a", "a.root", 0, 2)
    _chain("b", "b.root", 2, 1)
    processor = ROOT.RNTupleProcessor.CreateChain([["a", "a.root"], ["b", "b.root"]])
    assert processor.LoadEntry(2) == 2 and processor.GetCurrentProcessorNumber() == 1
    assert processor.LoadEntry(0) == 0 and processor.GetCurrentProcessorNumber() == 0
    assert processor.LoadEntry(3) == ROOT.kInvalidNTupleIndex
    walked = processor.begin()
    assert held(walked) == 0
    walked += 1
    assert held(walked) == 1
    assert walked != processor.end()


def test_a_chain_reads_back_an_rntuple_written_into_memory() -> None:
    memfile = ROOT.TMemFile("mem.root", "RECREATE")
    model = ROOT.RNTupleModel.Create()
    x = model.MakeField["float"]("x")
    writer = ROOT.RNTupleWriter.Append(model, "ntpl", memfile)
    for at in range(3):
        x.value = float(at)
        writer.Fill()
    writer.reset()
    processor = ROOT.RNTupleProcessor.CreateChain([["ntpl", memfile]])
    x = processor.RequestField["float"]("x")
    seen = []
    for _ in processor:
        seen.append(x.value)
    assert seen == [0.0, 1.0, 2.0]
    reader = ROOT.RNTupleReader.Open("ntpl", memfile)
    assert reader.GetNEntries() == 3


def test_a_local_range_is_walked_by_its_begin_and_end() -> None:
    span = RNTupleLocalRange(3, 1, 3, 10)
    assert span.size() == 2 and len(span) == 2
    assert [int(_held) for _held in (span.begin(), span.end())] == [1, 3]
    assert not span.begin() == span.end()
    assert span.begin() != RNTupleLocalIndex(3, 1)


def test_a_local_index_compares_hashes_and_prints_as_its_cluster_and_place() -> None:
    first, second = RNTupleLocalIndex(0, 1), RNTupleLocalIndex(1, 1)
    assert first != second and first < second and first != (0, 1)
    assert first == RNTupleLocalIndex(0, 1) and hash(first) == hash(RNTupleLocalIndex(0, 1))
    assert repr(first) == "<RNTupleLocalIndex cluster 0 index 1>"
    assert first.GetClusterId() == 0 and first.GetIndexInCluster() == 1
    loose = RNTupleLocalRange.RIterator(4)
    assert held(loose) == RNTupleLocalIndex(ROOT.kInvalidDescriptorId, 4)
    assert repr(RNTupleCollectionView_ish()) == "<RNTupleCollectionView of 'v'>"


def RNTupleCollectionView_ish() -> object:
    """A collection view with no reader behind it, which only its name is asked of."""
    from xrdroot.pyroot.ntuple.views import RNTupleCollectionView

    return RNTupleCollectionView(None, "v")


def test_a_local_index_of_a_cluster_the_rntuple_has_not_is_refused() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    collection = reader.GetCollectionView("v")
    with pytest.raises(RException, match="there is no cluster 7 in RNTuple 'v'"):
        collection(RNTupleLocalIndex(7, 0))


def test_a_collection_of_a_field_that_is_no_collection_has_no_items() -> None:
    _scalars()
    reader = ROOT.RNTupleReader.Open("ntpl", "s.root")
    with pytest.raises(RException, match="no field named '_0' in collection 'pt'"):
        reader.GetCollectionView("pt").GetView["int"]("_0")


def test_a_bulk_read_of_a_range_hands_out_the_values_of_that_range() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    bulk = reader.GetCollectionView("v").GetView["int"]("_0").CreateBulk()
    assert list(bulk.ReadBulk(reader.GetCollectionView("v").GetCollectionRange(3))) == [6, 7, 8, 9]


def test_a_collection_range_of_an_entry_no_cluster_holds_is_refused() -> None:
    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    with pytest.raises(RException, match="this RNTuple has no entry 99"):
        reader.GetCollectionView("v").GetCollectionRange(99)


def test_a_field_the_reader_does_not_hold_is_no_collection_of_items() -> None:
    from xrdroot.pyroot.ntuple.views import RNTupleCollectionView

    _vectors()
    reader = ROOT.RNTupleReader.Open("v", "v.root")
    assert RNTupleCollectionView(reader, "nope")._is_collection() is False
