"""``RNTupleInspector``: what an RNTuple costs on disk and in memory, a column type at a
time, a field tree at a time and for the whole file - ROOT's ntupleutil storage report."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _ints(path: str, entries: int = 5, compression: int = 0, name: str = "ntuple") -> None:
    """An RNTuple of one ``std::int32_t`` field, written with ROOT's own settings."""
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField["std::int32_t"]("int")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(compression)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), name, path, options)
    for entry in range(entries):
        held.assign(entry) if hasattr(held, "assign") else None
        writer.Fill()
    del writer


def test_the_size_in_memory_is_what_every_element_of_every_column_takes() -> None:
    _ints("u.root", entries=5, compression=0)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "u.root")
    assert inspector.GetUncompressedSize() == 4 * 5
    assert inspector.GetCompressedSize() == inspector.GetUncompressedSize()


def test_an_empty_rntuple_costs_nothing_and_has_no_compression_to_name() -> None:
    writer = ROOT.RNTupleWriter.Recreate(
        ROOT.std.move(ROOT.RNTupleModel.Create()), "ntuple", "e.root"
    )
    del writer
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "e.root")
    assert not inspector.GetCompressionSettings()
    assert inspector.GetCompressionSettingsAsString() == "unknown"
    assert inspector.GetCompressedSize() == 0
    assert inspector.GetUncompressedSize() == 0


def test_a_setting_is_named_as_root_names_its_algorithm_and_level() -> None:
    _ints("c.root", entries=1, compression=207)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "c.root")
    assert inspector.GetCompressionSettings() is not None
    assert inspector.GetCompressionSettingsAsString() == "LZMA (level 7)"


def test_an_inspector_is_made_from_an_ntuple_a_file_hands_out() -> None:
    _ints("p.root", entries=2)
    with ROOT.TFile.Open("p.root") as opened:
        ntuple = opened.Get["ROOT::RNTuple"]("ntuple")
        inspector = ROOT.Experimental.RNTupleInspector.Create(ntuple)
    assert inspector.GetDescriptor().GetName() == "ntuple"
    assert inspector.GetDescriptor().GetNEntries() == 2


def test_a_field_named_that_the_file_does_not_hold_is_refused() -> None:
    _ints("f.root", entries=1)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "f.root")
    with pytest.raises(ROOT.RException):
        inspector.GetFieldTreeInspector("no_such_field")


def test_the_column_table_names_a_type_and_counts_every_column_of_it() -> None:
    _ints("t.root", entries=3, compression=0)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "t.root")
    kind = ROOT.ENTupleColumnType.kInt32
    assert inspector.GetColumnCountByType(kind) == 1
    assert inspector.GetColumnCountByType(ROOT.ENTupleColumnType.kReal64) == 0
    assert [each.GetType() for each in
            (inspector.GetColumnInspector(i) for i in inspector.GetColumnsByType(kind))] == [kind]
    assert set(inspector.GetColumnTypes()) == {kind}
    assert len(inspector.GetAllColumnsOfField(0)) == 1


def test_the_histogram_of_a_type_grows_a_bin_for_each_new_type_it_is_given() -> None:
    _ints("h.root", entries=4, compression=0)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "h.root")
    counted = inspector.GetColumnTypeInfoAsHist(ROOT.Experimental.ENTupleInspectorHist.kCount)
    assert counted.GetName() == "colTypeCountHist"
    assert counted.GetTitle() == "Column count by type"
    # One bin for the only type, and ROOT doubles an axis that must take a second label.
    assert counted.GetNbinsX() == 1
    assert counted.Integral() == inspector.GetDescriptor().GetNPhysicalColumns()
    named = inspector.GetColumnTypeInfoAsHist(
        ROOT.Experimental.ENTupleInspectorHist.kNElems, "elems", "Elements by type"
    )
    assert (named.GetName(), named.GetTitle()) == ("elems", "Elements by type")
    assert named.Integral() == 4


def test_the_table_of_column_types_is_written_as_csv_and_as_a_table() -> None:
    _ints("s.root", entries=2, compression=0)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "s.root")
    import io

    out = io.StringIO()
    inspector.PrintColumnTypeInfo(ROOT.Experimental.ENTupleInspectorPrintFormat.kCSV, out)
    lines = out.getvalue().splitlines()
    assert lines[0] == (
        "columnType,count,nElements,compressedSize,uncompressedSize,compressionFactor,nPages"
    )
    assert lines[1].split(",")[:5] == ["Int32", "1", "2", "8", "8"]


def test_the_page_size_distribution_of_a_column_is_a_histogram_of_its_pages() -> None:
    _ints("d.root", entries=100, compression=0)
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "d.root")
    column = inspector.GetColumnsByType(ROOT.ENTupleColumnType.kInt32)[0]
    hist = inspector.GetPageSizeDistribution(column)
    assert hist.GetName() == "pageSizeHist"
    assert hist.GetTitle() == f"Page size distribution for column with ID {column}"
    assert hist.GetXaxis().GetTitle() == "Page size (B)"
    assert hist.GetYaxis().GetTitle() == "N_{pages}"
    assert hist.GetNbinsX() == 64
    assert hist.Integral() == inspector.GetColumnInspector(column).GetNPages()


def test_the_field_tree_is_drawn_as_dot_from_the_field_zero_down() -> None:
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("float1")
    model.MakeField["std::int32_t"]("int")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", "dot.root")
    del writer
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "dot.root")
    import io

    out = io.StringIO()
    inspector.PrintFieldTreeAsDot(out)
    assert out.getvalue() == (
        "digraph D {\nnode[shape=box]\n0[label=<<b>RFieldZero</b>>]\n0->1\n1[label=<<b>Name: "
        "</b>float1<br></br><b>Type: </b>float<br></br><b>ID: </b>0<br></br>>]\n0->2\n2[label=<<b"
        ">Name: </b>int<br></br><b>Type: </b>std::int32_t<br></br><b>ID: </b>1<br></br>>]\n}"
    )


def test_a_number_that_names_no_column_of_the_file_is_read_as_the_encoding_it_names():
    """With one Python integer for both, ``2`` is ``kIndex32`` and also a plausible column id.

    The reading ROOT's own test needs while the enumerators are bare integers is the
    encoding's: the distribution of a type the file has no column of is an empty histogram.
    """
    _ints("one.root", entries=2)  # one column, so the id overload has no column 2
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "one.root")
    assert inspector.GetDescriptor().GetNPhysicalColumns() == 1
    hist = inspector.GetPageSizeDistribution(ROOT.ENTupleColumnType.kIndex32)
    assert hist.Integral() == 0


def test_an_encoding_given_a_type_of_its_own_is_told_apart_from_a_column_id(monkeypatch):
    """Once ``model`` gives its members a type, the id overload gets its id back and refuses.

    C++ resolves the two overloads by the argument's static type. ``_ColumnType`` is that
    type - a plain ``int`` that only ``isinstance`` can tell from a column's id - and with it
    ``GetPageSizeDistribution(N + 1)`` is the id it says it is.
    """
    from xrdroot.pyroot.ntuple import model as ntuple_model

    class _ColumnType(int):
        pass

    for name, value in list(vars(ROOT.ENTupleColumnType).items()):
        if name.startswith("k") and isinstance(value, int):
            monkeypatch.setattr(ROOT.ENTupleColumnType, name, _ColumnType(value))
    monkeypatch.setattr(ntuple_model, "_ColumnType", _ColumnType, raising=False)
    _ints("typed.root", entries=2)  # one column, so an id of 2 is no column of the file
    inspector = ROOT.Experimental.RNTupleInspector.Create("ntuple", "typed.root")
    with pytest.raises(ROOT.RException):
        inspector.GetPageSizeDistribution(inspector.GetDescriptor().GetNPhysicalColumns() + 1)
    assert inspector.GetPageSizeDistribution(ROOT.ENTupleColumnType.kIndex32).Integral() == 0
