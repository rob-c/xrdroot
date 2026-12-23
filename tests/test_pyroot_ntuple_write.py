"""Writing RNTuples by ROOT's names: a writer's fills, its options, and filling from threads."""

from __future__ import annotations

import threading

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple import writing


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _model() -> tuple[object, object, object, object]:
    model = ROOT.RNTupleModel.Create()
    n = model.MakeField["unsigned int"]("n")
    pt = model.MakeField["std::vector<float>"]("pt")
    name = model.MakeField["std::string"]("name")
    return model, n, pt, name


def _read(path: str, name: str = "events") -> dict[str, object]:
    with xrdroot.open_root(path) as f:
        found = f[name].arrays()
        return {key: getattr(value, "tolist", lambda v=value: v)() for key, value in found.items()}


def test_a_record_field_is_written_as_the_members_its_dictionary_lists() -> None:
    """``write.cxx`` of roottest's atlas-datavector makes a field of a class type and
    fills a default entry; the file keeps it as ROOT does, a record of its members."""
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RFieldBase.Create("evt", "TLorentzVector").Unwrap())
    entry = model.GetDefaultEntry()
    entry["evt"] = {"fP": {"fX": 1.0, "fY": 2.0, "fZ": 3.0}, "fE": 4.0}
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    assert _read("w.root")["evt"] == [{"fP": {"fX": 1.0, "fY": 2.0, "fZ": 3.0}, "fE": 4.0}]


def test_an_entry_that_was_never_given_a_record_is_written_as_its_default() -> None:
    """A record's holder starts as its members' defaults, which is the object a class's
    default constructor makes - what ``writer->Fill()`` with no values writes."""
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RFieldBase.Create("evt", "TLorentzVector").Unwrap())
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    assert _read("w.root")["evt"] == [{"fP": {"fX": 0.0, "fY": 0.0, "fZ": 0.0}, "fE": 0.0}]


def test_a_bitset_field_of_a_model_is_written_its_bits_lowest_first() -> None:
    """The holder of a ``std::bitset<16>`` is a bitset, and a fill writes its bits."""
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RFieldBase.Create("foo", "std::bitset<16>").Unwrap())
    model.GetDefaultEntry()["foo"] = 0xFA2
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    assert _read("w.root")["foo"] == [[bool(0xFA2 >> bit & 1) for bit in range(16)]]


def test_a_float_field_told_to_be_kept_in_fewer_bits_is_written_that_way() -> None:
    """``ntpl018_low_precision_floats`` sets a field's column type - ``SetHalfPrecision()``,
    ``SetTruncated(bits)``, ``SetQuantized(low, high, bits)`` - before the model takes it,
    and ROOT reads the float back as a float whatever column holds it."""
    model = ROOT.RNTupleModel.Create()
    for name, store in (
        ("half", lambda field: field.SetHalfPrecision()),
        ("trunc", lambda field: field.SetTruncated(20)),
        ("quant", lambda field: field.SetQuantized(-1.0, 1.0, 24)),
    ):
        field = ROOT.RField["float"](name)
        store(field)
        model.AddField(field)
    for name in ("half", "trunc", "quant"):
        model.GetDefaultEntry()[name] = 0.1
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    read = _read("w.root")
    # The values ROOT keeps at each precision, which are what it reads back.
    assert read["half"] == [0.0999755859375]
    assert read["trunc"] == [0.0999755859375]
    assert read["quant"] == [0.09999997168779373]
    with xrdroot.open_root("w.root") as f:
        assert [column.type for column in f["events"]._store.schema.columns] == [0x0B, 0x1C, 0x1D]


def test_a_field_that_is_no_float_has_no_precision_to_give_up() -> None:
    """Only a float or a double can be stored in fewer bits; a vector's items are a field
    of their own, one lower, and a string has no bits of its own to lose."""
    for cxx in ("std::vector<float>", "std::string"):
        field = ROOT.RFieldBase.Create("v", cxx).Unwrap()
        with pytest.raises(xrdroot.UnsupportedFeatureError, match="one float or one double"):
            field.SetTruncated(16)


def test_a_quantized_field_is_set_by_the_range_and_the_bits_in_either_order() -> None:
    """ROOT 6.40 takes ``SetQuantized(min, max, nBits)`` and the ``(nBits, {min, max})``
    that replaces it; a call naming neither is refused with both spellings."""
    field = ROOT.RField["float"]("q")
    field.SetQuantized(24, (-1.0, 1.0))
    assert repr(field.kind().spec) == "<LowPrecisionSpec quantized keeping 24 of a float32>"
    with pytest.raises(TypeError, match="takes the range and the bits"):
        field.SetQuantized(-1.0)


def test_walking_a_field_visits_every_subfield_depth_first_each_an_rfield_of_its_type() -> None:
    """``for (auto &field : *fieldEvents)`` walks a class's whole hierarchy, depth first,
    and ``dynamic_cast<RField<double> *>(&field)`` asks what type each field holds."""
    event = ROOT.RFieldBase.Create("evt", "TLorentzVector").Unwrap()
    walked = [field.GetQualifiedFieldName() for field in event]
    assert walked == ["evt.fP", "evt.fP.fX", "evt.fP.fY", "evt.fP.fZ", "evt.fE"]
    assert repr(event[1]) == "<RField 'evt.fP.fX' of double>"
    assert event[1].GetFieldName() == "fX"
    event[1].SetTruncated(16)
    assert repr(event.kind().spec.members[0][1].members[0][1]).startswith("<LowPrecisionSpec")
    tags = ROOT.RField["std::set<int>"]("tags")
    assert [field.GetQualifiedFieldName() for field in tags] == ["tags._0"]
    assert len(ROOT.RField["float"]("x")) == 0


def test_a_field_is_an_rfield_of_the_type_it_holds_as_a_dynamic_cast_asks() -> None:
    event = ROOT.RFieldBase.Create("evt", "TLorentzVector").Unwrap()
    kinds = (ROOT.RField["double"], ROOT.RField, ROOT.RField["float"], ROOT.RField["flaot"])
    assert [isinstance(event[1], kind) for kind in kinds] == [True, True, False, False]
    assert [isinstance(event[0], kind) for kind in kinds] == [False, True, False, False]
    assert not isinstance(3, ROOT.RField["int"])


def test_a_vectors_items_found_by_a_walk_and_told_to_keep_fewer_bits_are_written_so() -> None:
    """``ntpl018_low_precision_floats`` truncates the float under each vector member a walk
    finds; the vector is then written with its leaves in a ``Real32Trunc`` column."""
    pt = ROOT.RField["std::vector<float>"]("pt")
    (items,) = list(pt)
    assert items.GetQualifiedFieldName() == "pt._0"
    assert items is pt[0]
    items.SetTruncated(16)
    assert pt.Clone("again")[0].kind() is items.kind()  # the items' type is the vector's own
    model = ROOT.RNTupleModel.Create()
    model.AddField(pt)
    model.GetDefaultEntry()["pt"] = [1.2345, 2.5]
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    assert _read("w.root")["pt"] == [[1.234375, 2.5]]  # the top 16 bits of each float
    with xrdroot.open_root("w.root") as f:
        assert [column.bits for column in f["events"]._store.schema.columns] == [64, 16]


def test_a_set_and_a_map_field_are_written_from_the_items_they_hold() -> None:
    """The three unordered collections of roottest's makeproject header: each is written
    as ROOT writes a collection - the index column over the items, then the items."""
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RFieldBase.Create("spam", "std::unordered_set<double>").Unwrap())
    model.AddField(ROOT.RFieldBase.Create("eggs", "std::unordered_map<int,std::string>").Unwrap())
    entry = model.GetDefaultEntry()
    entry["spam"] = [1.0, 3.0, 5.0]
    entry["eggs"] = [(2, "two"), (4, "four")]
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    assert _read("w.root") == {"spam": [[1.0, 3.0, 5.0]], "eggs": [{2: "two", 4: "four"}]}


def test_a_map_of_vectors_is_written_with_the_items_of_its_vectors() -> None:
    """A multimap's value is a vector, which nests in the file as a collection under the
    pair's record - the last of roottest's makeproject header's members."""
    model = ROOT.RNTupleModel.Create()
    kind = "std::unordered_multimap<std::string,std::vector<float>>"
    model.AddField(ROOT.RFieldBase.Create("strange", kind).Unwrap())
    model.GetDefaultEntry()["strange"].insert(("one", ROOT.std.vector["float"]([1.0, 2.0])))
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    writer.Fill()
    del writer
    assert [(key, list(items)) for key, items in _read("w.root")["strange"][0]] == [
        ("one", [1.0, 2.0])
    ]


def test_a_multimap_field_takes_every_pair_it_is_given_for_a_key() -> None:
    """``entry[name] = [...]`` inserts a pair each time, as ``std::unordered_multimap``'s
    ``insert`` does, where a map keeps one value under a key."""
    model = ROOT.RNTupleModel.Create()
    kind = "std::unordered_multimap<std::string,std::vector<float>>"
    model.AddField(ROOT.RFieldBase.Create("strange", kind).Unwrap())
    entry = model.GetDefaultEntry()
    entry["strange"] = [("one", [1.0]), ("one", [2.0])]
    assert [(pair.first, list(pair.second)) for pair in entry["strange"]] == [
        ("one", [1.0]),
        ("one", [2.0]),
    ]


def test_a_writer_fills_the_default_entry_and_finishes_when_let_go() -> None:
    model, n, pt, name = _model()
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    for i in range(3):
        n[0] = i
        pt.clear()
        for k in range(i):
            pt.push_back(k + 0.5)
        name.value = f"e{i}"
        assert writer.Fill() > 0
    assert writer.GetNEntries() == 3 and writer.get() is writer
    # ROOT's Python writer keeps a clone of the model it was given, so the
    # caller's stays open to another MakeField; the clone keeps its default
    # entry, which is what Fill() with no argument read.
    assert writer.GetModel() is not model and writer.GetModel().IsFrozen()
    assert not model.IsFrozen()
    assert writer.CreateEntry().GetPtr("n").value == 0
    writer.FlushColumns()
    del writer
    assert _read("w.root") == {"n": [0, 1, 2], "pt": [[], [0.5], [0.5, 1.5]],
                               "name": ["e0", "e1", "e2"]}  # fmt: skip


def test_a_writer_fills_an_entry_of_its_own_in_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(writing, "BATCH", 2)
    model, *_ = _model()
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "b.root", ROOT.RNTupleWriteOptions())
    entry = writer.CreateEntry()
    for i in range(5):
        entry.GetPtr("n").value = i
        writer.Fill(entry)
    assert len(writer._sink.ntuple) == 4
    writer.CommitCluster()
    writer.reset()
    writer.reset()
    assert _read("b.root")["n"] == [0, 1, 2, 3, 4]


def test_a_writer_adds_its_rntuple_to_a_file_open_for_writing() -> None:
    f = ROOT.TFile("a.root", "RECREATE")
    model = ROOT.RNTupleModel.Create()
    x = model.MakeField["double"]("x")
    writer = ROOT.RNTupleWriter.Append(model, "events", f)
    x.value = 2.5
    writer.Fill()
    writer.reset()
    f.Close()
    assert _read("a.root") == {"x": [2.5]}
    with xrdroot.create("direct.root") as out:
        other = ROOT.RNTupleModel.Create()
        other.MakeField["int"]("k")
        ROOT.RNTupleWriter.Append(other, "events", out).reset()
    assert _read("direct.root") == {"k": []}


def test_a_file_open_for_reading_takes_no_rntuple() -> None:
    ROOT.TFile("r.root", "RECREATE").Close()
    reading = ROOT.TFile("r.root")
    with pytest.raises(ValueError, match="not open for writing"):
        ROOT.RNTupleWriter.Append(ROOT.RNTupleModel.Create(), "events", reading)


def test_the_options_say_how_the_file_is_compressed(monkeypatch: pytest.MonkeyPatch) -> None:
    """ROOT's default, 505, is zstd at level 5 - zlib where nothing here writes zstd - and
    a setting of 0 stores the pages as they are."""
    options = ROOT.RNTupleWriteOptions()
    monkeypatch.setattr(writing, "_packs_zstd", lambda: True)
    assert options.file_options() == {"compression": "zstd", "level": 5}
    monkeypatch.setattr(writing, "_packs_zstd", lambda: False)
    assert options.file_options() == {"compression": "zlib", "level": 5}
    options.SetCompression(0)
    assert options.GetCompression() == 0 and options.file_options()["compression"] is None
    options.SetCompression(1, 3)
    assert options.GetCompression() == 103
    assert options.file_options() == {"compression": "zlib", "level": 3}
    options.SetApproxZippedClusterSize(1000)
    # ROOT refuses a page larger than the cluster it is in and smaller than the page it
    # grows from, so the initial page size is brought down before the largest one is.
    options.SetInitialUnzippedPageSize(64)
    options.SetMaxUnzippedPageSize(64)
    options.SetUseBufferedWrite(False)
    options.SetEnablePageChecksums(True)
    assert (options.GetApproxZippedClusterSize(), options.GetMaxUnzippedPageSize()) == (1000, 64)


def test_whether_zstd_can_be_written_is_whether_compressing_with_it_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(data: bytes, algorithm: str) -> bytes:
        raise xrdroot.UnsupportedFeatureError("writing zstd needs the zstandard package")

    monkeypatch.setattr(writing, "compress", lambda data, algorithm: b"")
    assert writing._packs_zstd()
    monkeypatch.setattr(writing, "compress", refused)
    assert not writing._packs_zstd()


def test_writers_still_open_when_the_program_ends_are_finished() -> None:
    model, n, *_ = _model()
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "end.root")
    n[0] = 7
    writer.Fill()
    writing._finish_all()
    assert _read("end.root")["n"] == [7]
    blank = object.__new__(ROOT.RNTupleWriter)
    blank.__del__()
    ROOT.RNTupleParallelWriter.__del__(object.__new__(ROOT.RNTupleParallelWriter))


def _bare() -> object:
    model = ROOT.RNTupleModel.CreateBare()
    model.MakeField["int"]("thread")
    model.MakeField["int"]("i")
    return model


def test_threads_fill_a_parallel_writer_each_through_a_context_of_its_own() -> None:
    writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "p.root")
    assert writer.get() is writer and writer.GetModel().GetFieldNames() == ["thread", "i"]

    def fill(thread: int) -> None:
        context = writer.CreateFillContext()
        entry = context.CreateEntry()
        for i in range(10):
            entry.GetPtr("thread").value, entry.GetPtr("i").value = thread, i
            context.Fill(entry)

    threads = [threading.Thread(target=fill, args=(k,)) for k in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    writer.reset()
    writer.reset()
    found = _read("p.root")
    assert sorted(zip(found["thread"], found["i"], strict=True)) == [
        (k, i) for k in range(3) for i in range(10)]  # fmt: skip


def test_a_context_that_stages_its_clusters_adds_them_when_it_commits() -> None:
    f = ROOT.TFile("s.root", "RECREATE")
    writer = ROOT.RNTupleParallelWriter.Append(_bare(), "events", f)
    first, second = writer.CreateFillContext(), writer.CreateFillContext()
    first.EnableStagedClusterCommitting()
    assert first.IsStagedClusterCommittingEnabled()
    for context, thread in ((first, 1), (second, 2)):
        entry = context.CreateEntry()
        entry.GetPtr("thread").value = thread
        context.Fill(entry)
    first.FlushCluster()
    first.FlushCluster()  # nothing new to stage
    second.FlushCluster()
    assert len(writer._sink.ntuple) == 1
    first.CommitStagedClusters()
    writer.reset()
    f.Close()
    assert _read("s.root")["thread"] == [2, 1]


def test_a_fill_context_counts_the_entries_it_filled_and_the_clusters_that_took_them() -> None:
    """``ntuple_parallel_writer`` asks each context how much it has filled and how much a
    cluster has taken so far, and expects two contexts to answer independently."""
    writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "c.root")
    first, second = writer.CreateFillContext(), writer.CreateFillContext()
    one, two = first.CreateEntry(), second.CreateEntry()
    assert first.GetNEntries() == 0 and first.GetLastFlushed() == 0
    first.Fill(one)
    first.FlushCluster()
    assert (first.GetNEntries(), first.GetLastFlushed()) == (1, 1)
    first.Fill(one)
    assert (first.GetNEntries(), first.GetLastFlushed()) == (2, 1)
    second.Fill(two)
    second.CommitCluster()
    assert (second.GetNEntries(), second.GetLastFlushed()) == (1, 1)
    writer.reset()


def test_a_fill_context_counts_parallel_zipping_only_when_it_was_asked_for() -> None:
    """The one counter ``ntuple_parallel_writer`` reads off a context's metrics says whether
    its pages are compressed by several threads, which only an explicit setting turns on."""
    zip_counter = "RNTupleFillContext.RPageSinkBuf.ParallelZip"
    imt = ROOT.RNTupleWriteOptions.EImplicitMT
    for setting, expected in ((imt.kOff, 0), (imt.kDefault, 0), (imt.kOn, 1)):
        options = ROOT.RNTupleWriteOptions()
        options.SetUseImplicitMT(setting)
        writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "z.root", options)
        context = writer.CreateFillContext()
        context.EnableMetrics()
        found = context.GetMetrics().GetCounter(zip_counter)
        assert found is not None
        assert found.GetValueAsInt() == expected
        writer.reset()


def test_a_fill_context_counts_nothing_until_it_is_told_to() -> None:
    """``GetMetrics`` before ``EnableMetrics`` is a set with no counter in it, so the name
    a macro asks about is not there - as ROOT's disabled set answers ``nullptr``."""
    writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "n.root")
    context = writer.CreateFillContext()
    assert context.GetMetrics().GetCounter("RNTupleFillContext.RPageSinkBuf.ParallelZip") is None
    writer.reset()


def test_a_parallel_writer_commits_its_dataset_only_once_the_contexts_are_let_go() -> None:
    """Committing under a context that still holds entries would lose them, so it is refused
    - and a second commit of a dataset already written does nothing."""
    writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "d.root")
    context = writer.CreateFillContext()
    with pytest.raises(ROOT.RException, match="fill contexts must be destroyed"):
        writer.CommitDataset()
    context.reset()
    writer.CommitDataset()
    writer.CommitDataset()


def test_a_parallel_writer_needs_the_write_options_to_buffer() -> None:
    """A fill context hands whole clusters to the writer's one page sink, so an unbuffered
    write cannot serve it - neither into a new file nor into an open one."""
    options = ROOT.RNTupleWriteOptions()
    options.SetUseBufferedWrite(False)
    with pytest.raises(ROOT.RException, match="parallel writing requires buffering"):
        ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "u.root", options)

    f = ROOT.TFile("u.root", "RECREATE")
    with pytest.raises(ROOT.RException, match="parallel writing requires buffering"):
        ROOT.RNTupleParallelWriter.Append(_bare(), "events", f, options)
    f.Close()


def test_a_parallel_writer_says_its_own_name_when_a_model_has_subfields() -> None:
    """The refusal names the writer the macro asked for, as ROOT's message does."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["TLorentzVector"]("evt")
    model.RegisterSubfield("evt.fP")
    with pytest.raises(ROOT.RException, match="an RNTupleParallelWriter from a model"):
        ROOT.RNTupleParallelWriter.Recreate(model, "events", "f.root")


def test_staged_committing_cannot_be_turned_off_with_clusters_still_pending() -> None:
    """They would never be appended, so ROOT refuses, and so does this."""
    writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "g.root")
    context = writer.CreateFillContext()
    context.EnableStagedClusterCommitting()
    context.Fill(context.CreateEntry())
    context.FlushCluster()
    with pytest.raises(ROOT.RException, match="cannot disable staged committing"):
        context.EnableStagedClusterCommitting(False)
    context.CommitStagedClusters()
    writer.reset()


def test_a_fill_context_let_go_writes_what_it_gathered() -> None:
    """``reset()`` is the context's last pointer going, which flushes what it still holds -
    that is the entry order a reader of a parallel-written RNTuple sees."""
    writer = ROOT.RNTupleParallelWriter.Recreate(_bare(), "events", "r.root")
    first, second = writer.CreateFillContext(), writer.CreateFillContext()
    for context, thread in ((first, 1), (second, 2)):
        entry = context.CreateEntry()
        entry.GetPtr("thread").value = thread
        context.Fill(entry)
    second.reset()
    first.reset()
    writer.reset()
    assert _read("r.root")["thread"] == [2, 1]


def test_a_writer_remembers_whether_it_was_asked_for_direct_io() -> None:
    """Python's own file objects have no such switch, so the setting is only kept and
    reported back; the bytes written are the same either way."""
    options = ROOT.RNTupleWriteOptions()
    assert not options.GetUseDirectIO()
    options.SetUseDirectIO(True)
    assert options.GetUseDirectIO()


#: A macro whose class field is filled through the object ``MakeField<T>`` hands out, as
#: ``ntpl017_shared_reader`` sets ``ptrPoint->fX`` and ``ntpl005_introspection`` calls
#: ``fldVector3->SetXYZ``: every kind of member a record can hold, one class inside another.
RECORD_MACRO = """
#include <bitset>
#include <string>
#include <vector>
struct Inner {
   int fN = 7;
};
class Hit {
public:
   float fX = 0;
   std::string fName;
   std::vector<int> fIds;
   std::bitset<4> fBits;
   Inner fIn;
   void Set(float x) { fX = x; fIds.push_back(int(x)); }
};
void record_fill() {
   auto model = ROOT::RNTupleModel::Create();
   auto hit = model->MakeField<Hit>("hit");
   auto writer = ROOT::RNTupleWriter::Recreate(std::move(model), "events", "hits.root");
   for (int i = 1; i < 3; ++i) {
      hit->Set(i + 0.5);
      hit->fName = "h";
      hit->fBits = std::bitset<4>(i);
      hit->fIn.fN = 10 * i;
      writer->Fill();
   }
}
"""


def test_a_class_field_is_filled_through_the_object_make_field_hands_out() -> None:
    """``MakeField<T>`` hands out an object of the class - not its members' holders - so a
    macro sets its members and calls its methods, and each fill writes what it holds then."""
    from xrdroot.pycint.execute import run_source

    run_source(RECORD_MACRO, "record_fill.C")
    hits = _read("hits.root")["hit"]
    assert [hit["fX"] for hit in hits] == [1.5, 2.5]
    assert [list(hit["fIds"]) for hit in hits] == [[1], [1, 2]]
    assert [hit["fIn"]["fN"] for hit in hits] == [10, 20]
    assert [hit["fName"] for hit in hits] == ["h", "h"]
    assert [list(hit["fBits"]) for hit in hits] == [
        [True, False, False, False], [False, True, False, False]
    ]


def test_a_class_field_is_read_back_into_the_object_a_model_holds() -> None:
    """``LoadEntry`` sets each member of the object the reader's ``MakeField<T>`` handed out,
    - a reader's own model of the file holds the class a macro declared too - and ``Show``
    writes a record's members over a line each, as ROOT's JSON does."""
    from xrdroot.pycint.execute import run_source

    run_source(RECORD_MACRO, "record_fill.C")
    model = ROOT.RNTupleModel.Create()
    hit = model.MakeField["Hit"]("hit")
    reader = ROOT.RNTupleReader.Open(ROOT.std.move(model), "events", "hits.root")
    reader.LoadEntry(1)
    assert (hit.fX, list(hit.fIds), hit.fIn.fN) == (2.5, [1, 2], 20)
    whole = ROOT.RNTupleReader.Open("events", "hits.root")
    assert whole.GetModel().GetFieldNames() == ["hit"]
    whole.LoadEntry(0)
    assert whole.GetModel().GetDefaultEntry()["hit"].fName == "h"
    stream = ROOT.std.ostringstream()
    reader.Show(0, stream)
    assert stream.str().startswith('{\n  "hit": {\n    "fX": 1.5,\n    "fName": "h",')
    assert stream.str().endswith('    "fIn": {\n      "fN": 10\n    }\n  }\n}\n')


def test_a_class_field_is_given_its_members_by_name_from_the_python_layer() -> None:
    """``entry[name] = {...}`` sets the object's members, a class member's member by member."""
    from xrdroot.pycint.execute import run_source

    run_source(RECORD_MACRO, "record_fill.C")
    model = ROOT.RNTupleModel.Create()
    hit = model.MakeField["Hit"]("hit")
    model.GetDefaultEntry()["hit"] = {"fX": 4.0, "fIn": {"fN": 3}}
    assert (hit.fX, hit.fIn.fN, model.GetDefaultEntry()["hit"] is hit) == (4.0, 3, True)


def test_a_committed_cluster_is_a_cluster_of_the_file() -> None:
    """``CommitCluster`` every so many entries makes that many clusters, as ROOT's writer
    does; filling on past a batch's worth hands entries on without ending one."""
    model = ROOT.RNTupleModel.Create()
    n = model.MakeField["int"]("n")
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "c.root")
    for i in range(300):
        if i % 100 == 0:
            writer.CommitCluster()
        n.value = i
        writer.Fill()
    writer.reset()
    with xrdroot.open_root("c.root") as f:
        assert f["events"].num_clusters == 3


def test_a_snapshot_copies_a_vector_so_refilling_it_leaves_the_entry_be() -> None:
    vector = ROOT.std.vector["float"]([1.0])
    copied = writing._snapshot(vector)
    vector.clear()
    assert np.array_equal(copied, [1.0])


def test_a_writer_is_a_context_manager_that_finishes_the_file_it_opened() -> None:
    """ROOT's Python layer wraps a writer too: the block's end writes the rest and closes.

    Entering twice at once, or again after the block, is refused in ROOT's words.
    """
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("n")
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "with.root")
    with writer as held:
        assert held is writer
        entry = held.CreateEntry()
        entry["n"] = 3
        held.Fill(entry)
        with pytest.raises(RuntimeError, match="cannot nest `with` statements using the same"):
            with writer:
                pass
    assert _read("with.root") == {"n": [3]}
    with pytest.raises(RuntimeError, match="cannot access RNTupleWriter after the `with`"):
        writer.Fill(entry)
    with pytest.raises(RuntimeError, match="cannot reuse RNTupleWriter in multiple"):
        with writer:
            pass
    # The model ROOT's Python layer clones from stays open, as ROOT's does.
    assert not model.IsFrozen()


def test_a_writer_whose_model_was_bare_fills_only_entries_of_its_own() -> None:
    """A bare model has no default entry, so the clone a writer holds has none either."""
    model = ROOT.RNTupleModel.CreateBare()
    model.MakeField["int"]("n")
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "bare.root")
    with pytest.raises(RuntimeError, match="default entry of bare model"):
        writer.GetModel().GetDefaultEntry()
    entry = writer.CreateEntry()
    entry["n"] = 1
    writer.Fill(entry)
    writer.reset()
    assert _read("bare.root") == {"n": [1]}


def test_a_writer_recreates_a_model_from_a_list_of_make_pair_fields() -> None:
    """``RNTupleWriter::Recreate({make_pair("int", "f")}, ...)``: ROOT's Python layer takes the
    fields on the fly, each pair a field's type and its name."""
    fields = [ROOT.std.make_pair("int", "f"), ROOT.std.make_pair("std::string", "s")]
    writer = ROOT.RNTupleWriter.Recreate(fields, "events", "pairs.root")
    with writer as held:
        entry = held.CreateEntry()
        entry["f"], entry["s"] = 42, "answer"
        held.Fill(entry)
    assert _read("pairs.root") == {"f": [42], "s": ["answer"]}


#: A framework's filling, as ``ntpl014_framework`` does it: a bare model whose fields are the
#: members' types, ``decltype(Event::member)``; tokens for them; values bound by address to an
#: entry of raw pointers; and fills that say when the cluster is full, flushed by the caller.
FRAMEWORK_MACRO = """
#include <cstdint>
#include <vector>
struct Track {
   float eta;
   float pt;
};
struct ChargedTrack : public Track {
   std::int8_t charge;
};
struct Event {
   std::uint32_t id;
   std::vector<ChargedTrack> muons;
   std::vector<Track> photons;
};
void framework() {
   auto model = ROOT::RNTupleModel::CreateBare();
   model->MakeField<decltype(Event::id)>("id");
   model->MakeField<decltype(Event::muons)>("muons");
   model->MakeField<decltype(Event::photons)>("photons");
   std::vector<ROOT::RFieldToken> tokens{model->GetToken("id"), model->GetToken("muons"),
                                         model->GetToken("photons")};
   auto file = TFile::Open("framework.root", "RECREATE");
   ROOT::RNTupleWriteOptions options;
   options.SetApproxZippedClusterSize(60);
   auto writer = ROOT::RNTupleWriter::Append(std::move(model), "events", *file, options);
   auto entry = writer->GetModel().CreateRawPtrWriteEntry();
   Event event;
   entry->BindRawPtr(tokens[0], &event.id);
   entry->BindRawPtr(tokens[1], &event.muons);
   entry->BindRawPtr(tokens[2], &event.photons);
   int flushed = 0;
   for (std::uint32_t i = 0; i < 4; ++i) {
      event.id = i;
      event.muons.resize(i);
      for (auto &muon : event.muons) {
         muon.eta = 0.5f * i;
         muon.pt = 2.0f;
         muon.charge = -1;
      }
      event.photons.resize(1);
      event.photons[0].pt = 10.0f + i;
      ROOT::RNTupleFillStatus status;
      writer->FillNoFlush(*entry, status);
      printf("%llu %zu %zu %d\\n", (unsigned long long)status.GetNEntries(),
             status.GetUnzippedClusterSize(), status.GetLastEntrySize(),
             (int)status.ShouldFlushCluster());
      if (status.ShouldFlushCluster()) {
         writer->FlushColumns();
         writer->FlushCluster();
         ++flushed;
      }
   }
   writer.reset();
   file->Close();
   printf("%d\\n", flushed);
}
"""


def test_a_framework_binds_values_by_token_and_flushes_when_the_fill_says_so(capsys) -> None:
    """Each fill reads what the bound addresses hold then - a number a member holds, a
    vector of a class with a base, whose base ROOT writes as a record of its own - and
    says how large the cluster has grown, which the caller flushes when it is full."""
    from xrdroot.pycint.execute import run_source

    run_source(FRAMEWORK_MACRO, "framework.C")
    # 4 (id) + 8 (muons' index) + 9 a muon + 8 (photons' index) + 8 a photon
    assert capsys.readouterr().out == "1 28 28 0\n2 65 37 1\n1 46 46 0\n2 101 55 1\n2\n"
    found = _read("framework.root")
    assert found["id"] == [0, 1, 2, 3]
    assert found["muons"][2] == [{"Track": {"eta": 1.0, "pt": 2.0}, "charge": -1}] * 2
    assert [row[0]["pt"] for row in found["photons"]] == [10.0, 11.0, 12.0, 13.0]
    model = ROOT.RNTupleModel.Create()
    muons = model.MakeField["std::vector<ChargedTrack>"]("muons")
    reader = ROOT.RNTupleReader.Open(ROOT.std.move(model), "events", "framework.root")
    reader.LoadEntry(3)
    assert [(muon.eta, muon.pt, muon.charge) for muon in muons] == [(1.5, 2.0, -1)] * 3
    whole = ROOT.RNTupleReader.Open("events", "framework.root")
    assert whole.GetModel().GetFieldNames() == ["id", "muons", "photons"]
    whole.LoadEntry(1)
    assert whole.GetModel().GetDefaultEntry()["photons"][0].pt == 11.0
    model = ROOT.RNTupleModel.Create()
    track = model.MakeField["ChargedTrack"]("track")
    model.GetDefaultEntry()["track"] = {":_0": {"eta": 1.0, "pt": 2.0}, "charge": 1}
    assert (track.eta, track.pt, track.charge) == (1.0, 2.0, 1)


def test_a_fill_counts_the_bytes_each_kind_of_value_adds_to_its_columns() -> None:
    """A string is its index and its characters, a vector its index and its items, a set
    of strings its index and each item measured, a map's items each a key and a value, and
    a record holding any of those its members' sum."""
    from xrdroot.pyroot.ntuple.fields import field_type

    assert writing._bytes("abc", field_type("std::string")) == 11
    assert writing._bytes([1.0, 2.0], field_type("std::vector<float>")) == 16
    assert writing._bytes(["ab", "c"], field_type("std::set<std::string>")) == 8 + 10 + 9
    assert writing._bytes([("ab", 1)], field_type("std::map<std::string,int>")) == 8 + 10 + 4
    assert writing._bytes({"fX": 1.0}, field_type("std::bitset<3>")) == 3
    assert field_type("std::bitset<3>").width == 3


def test_a_class_field_carries_the_classs_version_and_checksum_as_roots_does() -> None:
    """ROOT 6.40.04 wrote these versions and ``TClass`` checksums on the fields of the same
    three classes: 1 for a class without ``ClassDef``, the ``ClassDef``'s for one with it,
    and none on a ``std::vector``, which is no class of the dictionary's."""
    ROOT.gInterpreter.Declare(
        "class StampedV3 { double fX = 0; double fY = 0; double fZ = 0; };"
        "struct StampedDef { double a = 0; ClassDef(StampedDef, 7) };"
        "struct StampedItem { int i = 0; };"
    )
    model = ROOT.RNTupleModel.Create()
    model.MakeField["StampedV3"]("v3")
    model.MakeField["StampedDef"]("wd")
    model.MakeField["std::vector<StampedItem>"]("vh")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "nt", "stamped.root")
    writer.Fill()
    del writer
    with xrdroot.open_root("stamped.root") as f:
        fields = f["nt"]._store.schema.fields
    stamped = {field.name: (field.type_version, field.flags, field.checksum) for field in fields}
    assert stamped["v3"] == (1, 0x04, 0x6FAEF77F)
    assert stamped["wd"] == (7, 0x04, 0x634989A3)
    assert stamped["_0"] == (1, 0x04, 0x277A4B3F)
    assert stamped["vh"] == (0, 0, 0) and stamped["fX"] == (0, 0, 0)


def test_a_class_whose_layout_is_unknown_carries_no_checksum(monkeypatch) -> None:
    from xrdroot.pyroot.core.reflection import TClass
    from xrdroot.pyroot.ntuple import fields

    assert fields._stamp("NoSuchClassAnywhere") is None

    def unreadable(name):
        raise RuntimeError("a dictionary xrdroot cannot read")

    monkeypatch.setattr(TClass, "GetClass", staticmethod(unreadable))
    assert fields._stamp("Anything") is None


def test_an_rntuple_in_an_open_tfile_is_on_disk_when_its_writer_is_let_go() -> None:
    """``ntuple_parallel_writer``'s ``Basics`` reads its file back while the ``TFile`` it
    wrote into is still open: ROOT's ``RNTupleFileWriter::Commit`` ends with
    ``TFile::Write``, so what the RNTuple put in the file is a file on disk already."""
    f = ROOT.TFile("held.root", "RECREATE")
    model = ROOT.RNTupleModel.Create()
    x = model.MakeField["double"]("x")
    writer = ROOT.RNTupleWriter.Append(model, "events", f)
    x.value = 1.5
    writer.Fill()
    writer.reset()
    reader = ROOT.RNTupleReader.Open("events", "held.root")
    assert reader.GetNEntries() == 1
    held = reader.GetModel().GetDefaultEntry().GetPtr["double"]("x")
    reader.LoadEntry(0)
    assert held.value == 1.5
    f.Close()
    assert _read("held.root") == {"x": [1.5]}


def test_a_vector_of_bitsets_is_written_the_bits_each_item_holds() -> None:
    """``rfield_vector``'s ``VectorOfBitset``: a ``std::vector<std::bitset<3>>`` is a
    collection over a bitset column, so each item is written as its own bits - a bitset
    that a snapshot made into an array would lose, since an array of one has no shape."""
    model = ROOT.RNTupleModel.Create()
    vector = model.MakeField["std::vector<std::bitset<3>>"]("f")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntpl", "bitsets.root")
    vector.emplace_back("101")
    vector.emplace_back("010")
    writer.Fill()
    writer.CommitCluster()
    vector.clear()
    vector.emplace_back("111")
    writer.Fill()
    writer.reset()

    with xrdroot.open_root("bitsets.root") as f:
        written = f["ntpl"].arrays()["f"]
    # The collection's sizes first, then each item's three bits, the lowest first.
    assert [len(entry) for entry in written] == [2, 1]
    assert [[int(bit) for bit in item] for entry in written for item in entry] == [
        [1, 0, 1],
        [0, 1, 0],
        [1, 1, 1],
    ]


def test_a_fill_of_the_writers_own_entry_is_not_checked_against_the_model() -> None:
    """The entry a fill reads is the model's own, so the check that refuses another model's
    entry - and an entry with an unbound field - is not made for it.

    A fill is a written model of a million entries, and that check is three calls and a
    walk of every value for each of them, to answer what the model's own entry cannot
    get wrong: an entry a program brings is still checked, and refused as ROOT refuses it.
    """
    model, n, _pt, _name = _model()
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "w.root")
    held = writer.GetModel()
    checked: list[object] = []
    refuses = held._check_entry
    held._check_entry = lambda entry: checked.append(entry) or refuses(entry)
    n[0] = 1
    writer.Fill()
    assert checked == []
    own = writer.CreateEntry()
    own.GetPtr("n").value = 2
    writer.Fill(own)
    assert checked == [own]
    other = ROOT.RNTupleModel.Create()
    other.MakeField["int"]("n")
    with pytest.raises(ROOT.RException, match="mismatch between entry and model"):
        writer.Fill(other.CreateEntry())
    writer.FlushColumns()
    del writer
    assert _read("w.root")["n"] == [1, 2]


def test_a_batch_gathers_each_field_into_the_column_its_plan_names() -> None:
    """A fill appends each field to the column its batch planned for it, so that the plan
    is the batch's own columns again once those have gone to the file - and never a list
    the file already holds, which a second batch would otherwise fill as well."""
    model, n, _pt, _name = _model()
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "p.root")
    batch = writer._batch
    first = {name: held for held, name, _kind, _width in batch._plan}
    n[0] = 7
    writer.Fill()
    assert batch._plan and all(column is first[name] for column, name, _k, _w in batch._plan)
    assert batch.columns["n"] == [7]
    writer.FlushColumns()
    handed = batch.take()
    assert batch.columns["n"] == [] and handed[0]["n"] == []
    second = {name: held for held, name, _kind, _width in batch._plan}
    assert all(second[name] is batch.columns[name] for name in second)
    assert all(second[name] is not first[name] for name in second)
    del writer


def _two_ways(path: str = "two.root") -> tuple[object, object]:
    """A ``float`` written three times, its live representation moved on: 1 and 3 as a
    ``kReal32`` and 2 as a ``kReal16``, each its own cluster - what
    ``ntuple_parallel_writer``'s ``StagedMultiColumn`` and ``ntuple_multi_column``'s
    ``MultiColumnRepresentationSimple`` do. The writer, and ``px`` the field's pointer.
    """
    model = ROOT.RNTupleModel.Create()
    field = ROOT.RFieldBase.Create("px", "float").Unwrap()
    field.SetColumnRepresentatives(
        [[ROOT.ENTupleColumnType.kReal32], [ROOT.ENTupleColumnType.kReal16]]
    )
    model.AddField(field)
    px = model.GetDefaultEntry().GetPtr["float"]("px")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", path)
    for value, live in ((1.0, 0), (2.0, 1), (3.0, 0)):
        ROOT.Internal.RFieldRepresentationModifier.SetPrimaryColumnRepresentation(
            writer.GetModel().GetConstField("px"), live
        )
        px._value = value
        writer.Fill()
        writer.CommitCluster()
    del writer
    return px, ROOT.RNTupleReader.Open("ntpl", path)


def test_a_field_stored_two_ways_is_a_column_for_each_representation_of_it() -> None:
    """ROOT's ``SetColumnRepresentatives`` makes a field one column per representation, each
    by its own representation index, and its logical columns are all of them."""
    _px, reader = _two_ways()
    desc = reader.GetDescriptor()
    found = desc.GetFieldDescriptor(desc.FindFieldId("px"))
    assert found.GetColumnCardinality() == 1
    rep32, rep16 = found.GetLogicalColumnIds()
    assert found.GetColumnRepresentatives() == [
        [ROOT.ENTupleColumnType.kReal32], [ROOT.ENTupleColumnType.kReal16]]
    assert desc.GetColumnDescriptor(rep32).GetRepresentationIndex() == 0
    assert desc.GetColumnDescriptor(rep16).GetRepresentationIndex() == 1


def test_a_cluster_suppresses_every_representation_of_a_field_but_the_live_one() -> None:
    """The clusters that took the other representation hold a suppressed range for this
    column: no compression setting, and the first element and count of the live one's."""
    _px, reader = _two_ways()
    desc = reader.GetDescriptor()
    rep32, rep16 = desc.GetFieldDescriptor(desc.FindFieldId("px")).GetLogicalColumnIds()
    live32 = [desc.GetClusterDescriptor(i).GetColumnRange(rep32).IsSuppressed() for i in range(3)]
    live16 = [desc.GetClusterDescriptor(i).GetColumnRange(rep16).IsSuppressed() for i in range(3)]
    assert (live32, live16) == ([False, True, False], [True, False, True])
    suppressed = desc.GetClusterDescriptor(1).GetColumnRange(rep32)
    assert suppressed.GetCompressionSettings() is None
    assert (suppressed.GetFirstElementIndex(), suppressed.GetNElements()) == (1, 1)
    assert [reader.GetView["float"]("px")(i) for i in range(3)] == [1.0, 2.0, 3.0]


def _merged_page_algorithm(path: str, column: int = 0) -> tuple[int, bytes]:
    """One column's advertised compression, and the algorithm the page's bytes spell.

    ROOT's block header begins with the two letters of whatever compressed the block -
    ``ZL`` for zlib, ``ZS`` for zstd - so the page itself says whether a merge rezipped it.
    """
    from xrdroot.pyroot.ntuple.views import RNTupleLocalIndex

    source = ROOT.Internal.RPageSource.Create("t", path)
    source.Attach()
    descriptor = source.GetSharedDescriptorGuard()
    advertised = descriptor.GetClusterDescriptor(0).GetColumnRange(column).GetCompressionSettings()
    import numpy as np

    sealed = ROOT.Internal.RSealedPage()
    source.LoadSealedPage(column, RNTupleLocalIndex(0, 0), sealed)
    sealed.SetBuffer(np.zeros(sealed.GetBufferSize(), np.uint8))
    source.LoadSealedPage(column, RNTupleLocalIndex(0, 0), sealed)
    page = bytes(bytes(sealed.GetBuffer())[: int(sealed.GetDataSize())])
    return int(advertised), page[:2]


def test_a_merge_into_another_compression_rezips_every_page(tmp_path):
    """ROOT's merger has two levels above copying a page as it lies: a page whose encoding
    matches but whose compression does not is unzipped and zipped again at the
    destination's - which is what makes a merge into an uncompressed file an uncompressed
    file, page and footer alike."""
    compressor = ROOT.RNTupleWriteOptions()
    compressor.SetCompression(505)
    model = ROOT.RNTupleModel.Create()
    field = model.MakeField["int"]("x")
    writer = ROOT.RNTupleWriter.Recreate(model, "t", "rezip_in.root", compressor)
    for _at in range(1000):
        field.value = 1  # one repeated value compresses, as a page of random ones would not
        writer.Fill()
    writer.CommitDataset()

    plain = ROOT.RNTupleWriteOptions()
    plain.SetCompression(101)
    sink = ROOT.RPageSinkFile("t", "rezip_out.root", plain)
    source = ROOT.Internal.RPageSource.Create("t", "rezip_in.root")
    from xrdroot.pyroot.ntuple.importer import RNTupleMerger

    RNTupleMerger(sink).Merge([source])
    assert _merged_page_algorithm("rezip_in.root") == (505, b"ZS")
    assert _merged_page_algorithm("rezip_out.root") == (101, b"ZL")


def test_a_sealed_page_is_asked_for_by_a_braced_pair_as_well_as_by_the_class(tmp_path):
    """``LoadSealedPage(column, {0, 0}, page)`` is ``RNTupleLocalIndex{0, 0}`` to C++, which
    converts a braced pair into that class and which arrives here as two numbers in a list:
    the page a reader is told to find is the same one either way."""
    from xrdroot.pyroot.ntuple.views import RNTupleLocalIndex

    model = ROOT.RNTupleModel.Create()
    field = model.MakeField["int"]("x")
    field.value = 7
    writer = ROOT.RNTupleWriter.Recreate(model, "t", "braced.root")
    writer.Fill()
    writer.CommitDataset()

    source = ROOT.Internal.RPageSource.Create("t", "braced.root")
    source.Attach()
    for index in (RNTupleLocalIndex(0, 0), [0, 0], (0, 0)):
        sealed = ROOT.Internal.RSealedPage()
        source.LoadSealedPage(0, index, sealed)
        assert sealed.GetNElements() == 1


def test_a_pair_of_numbers_that_is_no_local_index_is_left_as_it_was_given() -> None:
    """Only a braced pair becomes an ``RNTupleLocalIndex``: a list of three numbers is no
    place in a cluster, so it is handed on unchanged and refuses what it cannot answer."""
    from xrdroot.pyroot.ntuple.reading import _local_index
    from xrdroot.pyroot.ntuple.views import RNTupleLocalIndex

    made = _local_index([2, 5])
    assert isinstance(made, RNTupleLocalIndex)
    assert (made.GetClusterId(), made.GetIndexInCluster()) == (2, 5)
    assert _local_index([0, 0, 0]) == [0, 0, 0]


def test_a_sink_keeps_the_options_it_was_made_with_though_the_program_changes_them(tmp_path):
    """ROOT's page sink holds its write options by value, so ``ntuple_merger``'s
    ``ChangeCompression`` - four sinks out of one options object, each given a different
    compression - leaves each sink writing what it was made with."""
    from xrdroot.pyroot.ntuple import RPageSinkFile

    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(404)
    sink = RPageSinkFile("t", "kept.root", options)
    options.SetCompression(0)
    assert sink.GetWriteOptions().GetCompression() == 404
    plain = RPageSinkFile("t", "plain.root")
    assert plain.GetWriteOptions().GetCompression() == 505  # ROOT's own default


def _compressed_input(path: str, setting: int = 505) -> None:
    """A one-column RNTuple of 1000 identical numbers, written at ``setting``."""
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(setting)
    model = ROOT.RNTupleModel.Create()
    field = model.MakeField["int"]("x")
    writer = ROOT.RNTupleWriter.Recreate(model, "t", path, options)
    for _ in range(1000):
        field.value = 1
        writer.Fill()
    writer.CommitDataset()


def test_a_merge_asked_for_another_compression_than_the_sink_writes_is_refused(tmp_path):
    """ROOT's ``Merge`` answers ``RResult<void>``, and its one refusal before a page is
    read is a compression ``RNTupleMergeOptions`` names that the destination sink does not
    write: the pages it copies are written at the sink's setting, so a merge told another
    would have to lie about the file's footer."""
    from xrdroot.pyroot.ntuple import RPageSinkFile
    from xrdroot.pyroot.ntuple.importer import RNTupleMergeOptions, RNTupleMerger

    _compressed_input("opt_in.root")
    write = ROOT.RNTupleWriteOptions()
    write.SetCompression(101)
    sink = RPageSinkFile("t", "opt_out.root", write)
    options = RNTupleMergeOptions()
    options.fCompressionSettings = 404
    source = ROOT.Internal.RPageSource.Create("t", "opt_in.root")
    result = RNTupleMerger(sink).Merge([source], options)
    assert bool(result) is False
    assert "different from that of the sink" in result.GetError().GetReport()
    options.fCompressionSettings = 101  # the sink's own is no refusal
    result = RNTupleMerger(sink).Merge([ROOT.Internal.RPageSource.Create("t", "opt_in.root")],
                                      options)  # fmt: skip
    assert bool(result) is True


def test_a_merge_into_a_sink_with_no_write_options_copies_pages_as_they_lie(tmp_path):
    """A sink that says nothing of its compression is left to take the pages it is given:
    nothing is unzipped for a setting that was never asked for."""
    from xrdroot.pyroot.ntuple.importer import RNTupleMerger

    class Sink:
        """A page sink as ROOT's is used: pages in, clusters and the dataset ended."""

        def __init__(self) -> None:
            self.pages: list[bytes] = []

        def Init(self, model: object) -> None:
            self.model = model

        def CommitSealedPage(self, column: object, sealed: object) -> None:
            self.pages.append(bytes(bytes(sealed.GetBuffer())))  # type: ignore[call-overload]

        def CommitCluster(self, entries: object) -> None:
            pass

        def CommitDataset(self) -> None:
            pass

    _compressed_input("copy_in.root")
    sink = Sink()
    RNTupleMerger(sink).Merge([ROOT.Internal.RPageSource.Create("t", "copy_in.root")])
    assert sink.pages and all(page[:2] == b"ZS" for page in sink.pages)


def test_a_merge_with_no_sources_is_refused_before_the_destination_is_touched() -> None:
    """``RNTupleMerger::Merge`` of no sources has nothing to merge, as ROOT's says: the
    destination's file is not made."""
    from xrdroot.pyroot.ntuple import RException, RPageSinkFile
    from xrdroot.pyroot.ntuple.importer import RNTupleMerger

    sink = RPageSinkFile("t", "nothing.root", ROOT.RNTupleWriteOptions())
    with pytest.raises(RException, match="at least one source"):
        RNTupleMerger(sink).Merge([])


def test_a_merges_mode_is_named_as_root_s_own_header_names_it():
    """``ROOT::Experimental::Internal::ENTupleMergingMode``: the three ways a merge
    reconciles two models, and the names ``ToString`` gives them."""
    from xrdroot.pyroot.ntuple.importer import ENTupleMergingMode as mode
    from xrdroot.pyroot.ntuple.importer import RNTupleMergeOptions
    assert (mode.kFilter, mode.kStrict, mode.kUnion) == (0, 1, 2)
    assert [mode.ToString(each) for each in (mode.kFilter, mode.kStrict, mode.kUnion)] == [
        "Filter",
        "Strict",
        "Union",
    ]
    assert RNTupleMergeOptions().fMergingMode == mode.kFilter
