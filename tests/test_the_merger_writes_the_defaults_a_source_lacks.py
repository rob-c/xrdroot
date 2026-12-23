"""A merge writes a field's default value for the entries a source holds none of.

A union merge takes a source's own fields into the destination as it goes, so the entries a
source contributed *before* a field existed read as that field's default value - zero. The
same is true of a field a source has no column of at all, and of a deferred column, whose
values begin partway through a cluster. ROOT generates pages of zeros for those entries; so
does this merger, and the entries of every source read in the order the merge wrote them.

Two further rules are ROOT's own: a schema of no fields contributes no entry, since the
walk of a source's clusters begins at the first cluster its first column holds an element
of, and a merge that wrote no entry says so in ROOT's words.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.ntuple import ENTupleColumnType, ENTupleMergingMode
from xrdroot.pyroot.ntuple.importer import (
    ZERO_PAGE_LIMIT,
    RNTupleMergeOptions,
    RNTupleMerger,
    _default_pages,
    _DefaultPage,
    _destination_schema,
    _per_entry,
    _root_column_type,
    _Written,
)
from xrdroot.pyroot.ntuple.pages import RPageSink


def _entries(reader, name: str, kind: str) -> list:
    """One field's value in every entry of a reader's RNTuple, by the field's C++ type."""
    view = reader.GetView[kind](name)
    return [view(at) for at in range(int(reader.GetNEntries()))]


def _merged(tmp_path, paths: list[str], mode: int):
    """The sources at ``paths`` merged into one output in ``mode``, and the result."""
    sink = ROOT.RPageSinkFile("ntuple", f"{tmp_path}/out.root", ROOT.RNTupleWriteOptions())
    sources = [ROOT.Internal.RPageSource.Create("ntuple", path) for path in paths]
    options = RNTupleMergeOptions()
    options.fMergingMode = mode
    return RNTupleMerger(sink).Merge(sources, options)


def _late_field(written: str, extended: str, before: int, total: int) -> None:
    """Two sources of a late model extension, laid out as ROOT's merger test lays them out.

    ``written`` holds ``int`` only for ``before`` entries and then both fields, and
    ``extended`` holds ``flt`` alone, so a union merge of the two must write the second
    source's entries with ``int``'s default and the first source's with nothing missing.
    """
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField['int']("int")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", written)
    for i in range(before):
        held.value = i
        writer.Fill()
    updater = writer.CreateModelUpdater()
    updater.BeginUpdate()
    updater.AddField(ROOT.RFieldBase.Create("flt", "float").Unwrap())
    updater.CommitUpdate()
    other = writer.GetModel().GetDefaultEntry().GetPtr("flt")
    for i in range(before, total):
        held.value = i
        other.value = float(i)
        writer.Fill()
    writer.CommitDataset()

    plain = ROOT.RNTupleModel.Create()
    floats = plain.MakeField['float']("flt")
    second = ROOT.RNTupleWriter.Recreate(plain, "ntuple", extended)
    for i in range(total):
        floats.value = float(total + i)
        second.Fill()
    second.CommitDataset()


def test_a_union_merge_gives_the_entries_before_a_late_field_its_default(tmp_path) -> None:
    """A field only one source has reads as zero for the entries of the others."""
    _late_field(f"{tmp_path}/one.root", f"{tmp_path}/two.root", 5, 6)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kUnion)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert _entries(reader, "flt", "float") == pytest.approx(
        [0.0] * 5 + [5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0]
    )  # fmt: skip
    assert _entries(reader, "int", "int") == [0, 1, 2, 3, 4, 5, 0, 0, 0, 0, 0, 0]


def test_a_deferred_column_reads_its_entries_before_it_as_zeros(tmp_path) -> None:
    """The first source's own deferred column keeps the entries it never held."""
    _late_field(f"{tmp_path}/one.root", f"{tmp_path}/two.root", 5, 6)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/one.root"],
                     ENTupleMergingMode.kUnion)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert _entries(reader, "flt", "float") == pytest.approx([0.0] * 5 + [5.0] + [0.0] * 5 + [5.0])


def test_a_cluster_boundary_between_the_deferred_entries_reads_the_same(tmp_path) -> None:
    """A deferred column's values in a cluster of their own still begin where they begin."""
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField['int']("int")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", f"{tmp_path}/one.root")
    for i in range(5):
        held.value = i
        writer.Fill()
    writer.CommitCluster()
    updater = writer.CreateModelUpdater()
    updater.BeginUpdate()
    updater.AddField(ROOT.RFieldBase.Create("flt", "float").Unwrap())
    updater.CommitUpdate()
    other = writer.GetModel().GetDefaultEntry().GetPtr("flt")
    for i in range(5, 10):
        held.value = i
        other.value = float(i)
        writer.Fill()
    writer.CommitDataset()
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/one.root"],
                     ENTupleMergingMode.kUnion)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert _entries(reader, "flt", "float") == pytest.approx(
        ([0.0] * 5 + [5.0, 6.0, 7.0, 8.0, 9.0]) * 2
    )  # fmt: skip


def test_an_empty_schema_contributes_no_entry(tmp_path) -> None:
    """A source of no fields holds no cluster ROOT's walk of a column begins at."""
    for name in ("one.root", "two.root"):
        model = ROOT.RNTupleModel.Create()
        writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", f"{tmp_path}/{name}")
        for _ in range(10):
            writer.Fill()
        writer.CommitDataset()
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kFilter)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert reader.GetNEntries() == 0


def test_a_merge_that_writes_no_entry_says_so_in_roots_words(tmp_path, capsys) -> None:
    """ROOT warns that an output RNTuple has no entries, and the warning says the name."""
    for name in ("one.root", "two.root"):
        model = ROOT.RNTupleModel.Create()
        writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", f"{tmp_path}/{name}")
        for _ in range(3):
            writer.Fill()
        writer.CommitDataset()
    assert bool(_merged(tmp_path, [f"{tmp_path}/one.root"], ENTupleMergingMode.kFilter))
    assert "Warning in <ROOT.NTuple.Merge>: Output RNTuple 'ntuple' has no entries." in (
        capsys.readouterr().err)


def test_a_default_page_is_the_column_types_own_width_of_zeros() -> None:
    """A page of defaults is as wide as its element, and says how many elements it holds."""
    page = _DefaultPage(12, 3)
    assert page.GetNBytes() == 12
    assert page.GetNElements() == 3
    assert list(page.GetBuffer()) == [0] * 12


def test_a_run_of_defaults_is_written_in_pages_of_root_s_size() -> None:
    """ROOT's merger seals a run of defaults in pages of at most 256 KiB of elements."""
    sealer = RPageSink("", ROOT.RNTupleWriteOptions())
    sealed = _default_pages(sealer, 8, ZERO_PAGE_LIMIT // 4 + 1)
    assert [page.GetNElements() for page in sealed] == [ZERO_PAGE_LIMIT // 4, 1]
    assert int(sealed[0].GetBufferSize()) < ZERO_PAGE_LIMIT


def test_the_elements_an_entry_adds_are_the_fields_first_column_s_alone() -> None:
    """A field's auxiliary columns hold one element per item, so no default is written in them."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField['std::vector<float>']("pt")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", "/dev/null")
    schema = writer._sink.ntuple._schema
    offsets = int(schema.fields[0].columns[0][0])
    items = int(schema.fields[1].columns[0][0])
    assert _per_entry(schema, 0, offsets) == 1
    assert _per_entry(schema, 1, items) is None


def test_a_column_type_is_root_s_number_and_not_the_writer_s() -> None:
    """The writer numbers its encodings from zero; a file holds ROOT's numbers."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField['std::int32_t']("n")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", "/dev/null")
    schema = writer._sink.ntuple._schema
    # The writer declares an integer split unless its file is written uncompressed, which is
    # ROOT's own choice: a split column's halves compress, a plain one's zigzag does not.
    assert _root_column_type(schema, 0) == ENTupleColumnType.kSplitInt32
    plain = ROOT.RNTupleModel.Create()
    plain.MakeField['std::int32_t']("n")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(0)
    uncompressed = ROOT.RNTupleWriter.Recreate(plain, "ntuple", "/dev/null", options)
    assert _root_column_type(uncompressed._sink.ntuple._schema, 0) == (
        ENTupleColumnType.kInt32)
    assert np.dtype(np.int32).itemsize == 4


def test_the_destination_schema_is_the_writer_s_and_not_a_source_s() -> None:
    """Where the columns of the file being written are asked of, and what a merger needs it for."""
    sink = ROOT.RPageSinkFile("ntuple", "/dev/null", ROOT.RNTupleWriteOptions())
    with pytest.raises(UnsupportedFeatureError, match="merge into an RPageSinkFile"):
        _destination_schema(sink)
    model = ROOT.RNTupleModel.Create()
    model.MakeField['int']("n")
    sink.Init(model)
    assert [int(column.id) for column in _destination_schema(sink).columns] == [0]


def test_a_column_the_source_has_not_is_default_filled_in_every_entry(tmp_path) -> None:
    """A union merge's widened field is zero for the entries of a source that has it not."""
    _late_field(f"{tmp_path}/one.root", f"{tmp_path}/two.root", 5, 6)
    result = _merged(tmp_path, [f"{tmp_path}/two.root", f"{tmp_path}/one.root"],
                     ENTupleMergingMode.kUnion)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert _entries(reader, "int", "int") == [0] * 6 + [0, 1, 2, 3, 4, 5]


def test_a_written_column_says_its_number_and_how_much_an_entry_adds() -> None:
    """``_Written`` is where a destination column lies and what one entry puts in it."""
    written = _Written(3, 2, 12)
    assert (written.column, written.per_entry, written.type) == (3, 2, 12)
