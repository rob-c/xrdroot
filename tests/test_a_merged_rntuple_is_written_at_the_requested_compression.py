"""A merged RNTuple is written at the compression the merger was told to write it at.

``TFileMerger::OutputFile(path, mode, compression)`` names the output's compression, and
``SetMergeOptions("DefaultCompression")`` - the word list ROOT's own configuration takes -
names ROOT's compiled-in default instead, which for this build is zstd at level 5. Either
way the pages of the merged file are written at that setting, and a page whose column
type is the split one or the plain one follows from it, which is what ROOT's own
``CorrectEncoding`` test verifies by reading the page's bytes back.
"""

from __future__ import annotations

import pytest

from xrdroot import pyroot as ROOT
from xrdroot.pyroot.core.merging import DEFAULT_COMPRESSION, TFileMerger

#: The column type of a plain integer and of the split one, as ROOT numbers them.
PLAIN_INT = 12
SPLIT_INT = 24


def _written(path, compression: int, first: int) -> None:
    """One RNTuple of one ``int`` field, a hundred entries, written at a compression."""
    model = ROOT.RNTupleModel.Create()
    field = model.MakeField['int']("int")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(compression)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", path, options)
    for i in range(100):
        field.value = first * 123 + i
        writer.Fill()
    writer.reset()


def _merged(tmp_path, compression, default: bool = False):
    """Two inputs merged into one output, and what the output's first column says."""
    out = f"{tmp_path}/merged.root"
    merger = TFileMerger(False, False)
    merger.OutputFile(out, "RECREATE")
    if compression is not None:
        merger.OutputFile(out, "RECREATE", compression)
    if default:
        merger.SetMergeOptions(ROOT.TString("DefaultCompression"))
    merger.AddFile(f"{tmp_path}/in1.root")
    merger.AddFile(f"{tmp_path}/in2.root")
    merger.Merge()
    reader = ROOT.RNTupleReader.Open("ntuple", out)
    return reader, out


@pytest.fixture
def inputs(tmp_path):
    """Two RNTuples that hold the same field at two compressions."""
    _written(f"{tmp_path}/in1.root", 0, 0)
    _written(f"{tmp_path}/in2.root", 101, 1)
    return tmp_path


@pytest.mark.parametrize("compression", [0, 101, 207, 404, 505])
def test_a_merge_writes_the_compression_its_output_named(inputs, compression) -> None:
    """The compression ``OutputFile`` names is the one the merged file's pages have."""
    reader, _out = _merged(inputs, compression)
    assert reader.GetNEntries() == 200
    held = reader.GetDescriptor().GetClusterDescriptor(0).GetColumnRange(0)
    assert held.GetCompressionSettings() == compression


def test_a_default_compression_merge_writes_roots_own_default(inputs) -> None:
    """``DefaultCompression`` writes the compiled-in default rather than the input's."""
    reader, _out = _merged(inputs, None, default=True)
    held = reader.GetDescriptor().GetClusterDescriptor(0).GetColumnRange(0)
    assert held.GetCompressionSettings() == DEFAULT_COMPRESSION
    assert DEFAULT_COMPRESSION == 505


@pytest.mark.parametrize(("compression", "split"), [(0, False), (101, True)])
def test_the_column_type_follows_from_the_compression(inputs, compression, split) -> None:
    """A compressed page's integer is the split one, an uncompressed one's the plain one.

    ROOT merges a compressed source into an uncompressed output by re-encoding the column,
    and the two column types are how a reader tells which encoding it is being given: 12
    is the plain integer and 24 the split one.
    """
    reader, _out = _merged(inputs, compression)
    held = reader.GetDescriptor().GetColumnDescriptor(0).GetType()
    assert held == (SPLIT_INT if split else PLAIN_INT)


def test_a_merge_option_that_names_no_mode_is_refused() -> None:
    """ROOT's modes are Filter, Strict and Union, and a word list naming another stops."""
    merger = TFileMerger(False, False)
    with pytest.raises(ValueError, match="not one ROOT has"):
        merger.SetMergeOptions(ROOT.TString("rntuple.MergingMode=Sloppy"))


def test_merge_options_naming_a_mode_are_kept(inputs) -> None:
    """A merging mode in ROOT's word list is read, and the numeric flags stay as they were."""
    merger = TFileMerger(False, False)
    merger.OutputFile(f"{inputs}/union.root", "RECREATE")
    merger.AddFile(f"{inputs}/in1.root")
    merger.AddFile(f"{inputs}/in2.root")
    merger.SetMergeOptions(ROOT.TString("rntuple.MergingMode=Union"))
    assert merger.Merge() is True
    assert merger.GetMergeOptions() == "rntuple.MergingMode=Union"
    assert merger._options == TFileMerger.kAll


def test_the_flags_a_merge_takes_are_read_as_a_number_or_as_words() -> None:
    """``SetMergeOptions`` takes ROOT's ``EPartialMergeType`` bits as well as its words.

    ``NoTrees`` is one of the words, and a word this library has no use for changes
    nothing rather than stopping the merge, as ROOT's configuration words do not.
    """
    merger = TFileMerger(False, False)
    merger.SetMergeOptions(TFileMerger.kAllIncremental)
    assert merger.GetMergeOptions() == TFileMerger.kAllIncremental
    merger.SetMergeOptions(ROOT.TString("NoTrees HistogramOneGo"))
    assert merger.GetNotrees() is True
    merger.SetMergeOptions(ROOT.TString("slow"))
    assert merger.GetFastMethod() is True
