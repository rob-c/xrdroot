"""What ``Snapshot`` writes and says: a branch's name, the count it needs, and a lazy result.

Each sentence here is ROOT 6.40.04's own: ``ReplaceDotWithUnderscore``'s ``Info`` line and
its refusal (``RDFUtils.cxx``), ``AddSizeBranches``'s extra column (``RDFInterfaceUtils.cxx``),
``CheckSnapshotOptionsFormatCompatibility``'s warning, and the ``Warning`` an
``UntypedSnapshotTTreeHelper`` makes as it is destroyed without ever having run.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.objects import Pair
from xrdroot.pyroot.rdf import snapshot


def _counted(tmp_path):
    """A file whose ``v`` is a variable-size array of ``n`` rows, and the rows it holds."""
    name = str(tmp_path / "counted.root")
    f = ROOT.TFile(name, "RECREATE")
    t = ROOT.TTree("t", "counted")
    n, v = np.zeros(1, np.int32), np.zeros(8, np.float32)
    t.Branch("n", n, "n/I")
    t.Branch("v", v, "v[n]/F")
    rows = []
    for size in (1, 3, 6):
        n[0], v[:] = size, np.arange(8, dtype=np.float32)
        t.Fill()
        rows.append(np.arange(size, dtype=np.float32))
    t.Write()
    f.Close()
    return name, rows


def _split(tmp_path):
    """A file whose one split branch ``v`` is the two leaves a frame calls ``v.a``/``v.b``."""
    name = str(tmp_path / "split.root")
    f = ROOT.TFile(name, "RECREATE")
    t = ROOT.TTree("t", "split")
    t.Branch("v", Pair(42, 84), "a/I:b/I")
    t.Fill()
    t.Write()
    f.Close()
    return name


def test_a_variable_size_arrays_count_is_written_before_the_rows_it_counts(tmp_path) -> None:
    """``Snapshot`` of ``vec`` alone still writes ``n``, as ROOT's ``AddSizeBranches`` does."""
    source, rows = _counted(tmp_path)
    written = ROOT.RDataFrame("t", source).Snapshot("t", str(tmp_path / "out.root"), ["v"])
    assert written.GetColumnNames() == ["n", "v"]
    assert list(written.Take["int"]("n").GetValue()) == [1, 3, 6]
    taken = written.Take["ROOT::VecOps::RVecF"]("v").GetValue()
    assert [list(row) for row in taken] == [list(row) for row in rows]


def test_a_count_that_was_asked_for_anyway_is_written_once(tmp_path) -> None:
    source, rows = _counted(tmp_path)
    written = ROOT.RDataFrame("t", source).Snapshot("t", str(tmp_path / "out.root"), ["n", "v"])
    assert written.GetColumnNames() == ["n", "v"]
    assert [list(row) for row in written.Take["ROOT::VecOps::RVecF"]("v").GetValue()] == [
        list(row) for row in rows
    ]


def test_a_split_branch_or_a_define_has_no_count_of_its_own(tmp_path) -> None:
    """Only a plain branch of one leaf counted by another leaf adds a column; nothing else."""
    source = _split(tmp_path)
    frame = ROOT.RDataFrame("t", source).Define("sum", "v.a + v.b")
    written = frame.Snapshot("t", str(tmp_path / "out.root"))
    assert set(written.GetColumnNames()) == {"v_a", "v_b", "sum"}


def test_a_name_the_frame_has_no_column_for_is_left_to_the_booking_to_refuse(tmp_path) -> None:
    source, _rows = _counted(tmp_path)
    with pytest.raises(RuntimeError, match='Unknown column: "nope"'):
        ROOT.RDataFrame("t", source).Snapshot("t", str(tmp_path / "out.root"), ["nope"])


def test_a_dotted_column_is_written_with_an_underscore_in_roots_words(tmp_path, capsys) -> None:
    """``v.a`` is a leaf of a split branch, so the tree it is written to has the branch ``v_a``."""
    source = _split(tmp_path)
    written = ROOT.RDataFrame("t", source).Snapshot("t", str(tmp_path / "out.root"), ["v.a", "v.b"])
    said = capsys.readouterr().err
    assert "Info in <Snapshot>: Column v.a will be saved as v_a" in said
    assert "Info in <Snapshot>: Column v.b will be saved as v_b" in said
    assert written.GetColumnNames() == ["v_a", "v_b"]
    rows = written.AsNumpy(["v_a", "v_b"])
    assert (rows["v_a"][0], rows["v_b"][0]) == (42, 84)


def test_a_dotted_column_whose_underscore_is_asked_for_too_is_refused(tmp_path) -> None:
    source = _split(tmp_path)
    frame = ROOT.RDataFrame("t", source).Define("v_a", lambda: 0)
    with pytest.raises(RuntimeError) as refused:
        frame.Snapshot("t", str(tmp_path / "out.root"), ["v.a", "v_a"])
    assert str(refused.value) == (
        "Column v.a would be written as v_a but this column already exists. Please use Alias "
        "to select a new name for v.a"
    )


def test_a_column_list_in_braces_is_the_names_it_holds(tmp_path) -> None:
    """``{{"ans"}}`` is one name in C++: the braces elide into a ``std::vector<std::string>``."""
    frame = ROOT.RDF.FromNumpy({"ans": np.arange(3)})
    written = frame.Snapshot("t", str(tmp_path / "out.root"), [["ans"]])
    assert written.GetColumnNames() == ["ans"]
    assert list(written.Take["int"]("ans").GetValue()) == [0, 1, 2]
    assert snapshot.flat_braces("an.*") == "an.*"


def test_a_lazy_snapshot_nobody_asked_for_says_the_tree_was_not_created(tmp_path, capsys) -> None:
    name = str(tmp_path / "notcreated.root")
    options = ROOT.RDF.RSnapshotOptions()
    options.fLazy = True
    ROOT.RDataFrame(3).Snapshot("t", name, ["rdfentry_"], options)
    assert capsys.readouterr().err == (
        "Warning in <Snapshot>: A lazy Snapshot action was booked but never triggered. The "
        f"tree 't' in output file '{name}' was not created. In case it was desired instead, "
        "remember to trigger the Snapshot operation, by storing its result in a variable and "
        "for example calling the GetValue() method on it.\n"
    )


def test_a_lazy_snapshot_that_was_asked_for_says_nothing_of_the_file_it_wrote(
    tmp_path, capsys
) -> None:
    options = ROOT.RDF.RSnapshotOptions()
    options.fLazy = True
    frame = ROOT.RDataFrame(3).Define("x", lambda: 1)
    result = frame.Snapshot("t", str(tmp_path / "written.root"), ["x"], options)
    assert result.GetValue().GetColumnNames() == ["x"]
    assert "lazy Snapshot" not in capsys.readouterr().err


def test_a_lazy_snapshot_into_an_rntuple_says_only_that_it_was_not_triggered(
    tmp_path, capsys
) -> None:
    """ROOT's ``UntypedSnapshotRNTupleHelper`` names no tree and no file, where the tree's
    helper names both: measured on the 6.40.04 oracle, and what
    ``dataframe_snapshot_ntuple.cxx``'s ``LazyNotTriggered`` expects of it."""
    options = ROOT.RDF.RSnapshotOptions()
    options.fLazy = True
    options.fOutputFormat = ROOT.RDF.ESnapshotOutputFormat.kRNTuple
    ROOT.RDataFrame(3).Define("x", lambda: 1).Snapshot(
        "t", str(tmp_path / "nottriggered.root"), ["x"], options
    )
    assert capsys.readouterr().err == (
        "Warning in <Snapshot>: A lazy Snapshot action was booked but never triggered.\n"
    )


def test_a_lazy_snapshot_of_an_update_says_the_tree_was_not_updated(tmp_path, capsys) -> None:
    options = ROOT.RDF.RSnapshotOptions("UPDATE")
    options.fLazy = True
    ROOT.RDataFrame(3).Snapshot("t", str(tmp_path / "update.root"), ["rdfentry_"], options)
    assert "was not updated" in capsys.readouterr().err


def test_an_rntuple_option_on_a_tree_output_says_it_has_no_effect(tmp_path, capsys) -> None:
    options = ROOT.RDF.RSnapshotOptions()
    options.fApproxZippedClusterSize = 64
    ROOT.RDataFrame(2).Snapshot("t", str(tmp_path / "tree.root"), ["rdfentry_"], options)
    assert capsys.readouterr().err == (
        "Warning in <Snapshot>: The RNTuple-specific fApproxZippedClusterSize option in "
        "RSnapshotOptions has been set, but the output format is set to TTree, so this option "
        "won't have any effect. Use the other options available in RSnapshotOptions to "
        "configure the output TTree. Alternatively, change fOutputFormat to snapshot to RNTuple "
        "instead.\n"
    )


def test_a_tree_option_on_an_rntuple_output_says_it_has_no_effect(tmp_path, capsys) -> None:
    options = ROOT.RDF.RSnapshotOptions()
    options.fOutputFormat = ROOT.RDF.ESnapshotOutputFormat.kRNTuple
    options.fBasketSize = 4096
    ROOT.RDataFrame(2).Define("x", lambda: 1).Snapshot(
        "t", str(tmp_path / "ntuple.root"), ["x"], options
    )
    assert capsys.readouterr().err == (
        "Warning in <Snapshot>: The TTree-specific fBasketSize option in RSnapshotOptions has "
        "been set, but the output format is set to RNTuple, so this option won't have any "
        "effect. Use the fNTupleWriteOptions option available in RSnapshotOptions to configure "
        "the output RNTuple. Alternatively, change fOutputFormat to snapshot to TTree instead.\n"
    )



def test_a_file_that_cannot_be_created_is_a_sys_error_and_a_runtime_error(capsys) -> None:
    """ROOT opens the output ``TFile`` before it runs the loop, so a path with no directory in
    it is the ``SysError`` ``TFile::TFile`` prints and the ``std::runtime_error`` the snapshot
    helper throws - which is what ``dataframe_snapshot.cxx``'s
    ``ForbiddenOutputFilename`` expects, rather than the ``FileNotFoundError`` of the write.
    """
    frame = ROOT.RDataFrame(2).Define("x", lambda: 1)
    with pytest.raises(RuntimeError) as refused:
        frame.Snapshot("t", "/definitely/not/a/valid/path/f.root", ["x"])
    assert str(refused.value) == (
        "Snapshot: could not create output file /definitely/not/a/valid/path/f.root"
    )
    assert capsys.readouterr().err == (
        "SysError in <TFile::TFile>: file /definitely/not/a/valid/path/f.root can not be "
        "opened No such file or directory\n"
    )


def _ntuple(tmp_path) -> str:
    """A file holding an RNTuple ``ntuple`` of one float field, which a frame can read."""
    name = str(tmp_path / "ntuple.root")
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("pt")
    model.Freeze()
    with ROOT.RNTupleWriter.Recreate(model, "ntuple", name) as writer:
        writer.Fill()
    return name


def test_an_ntuple_read_into_the_default_ttree_output_says_so(tmp_path, capsys) -> None:
    """ROOT's ``Snapshot`` warns when the data it reads are RNTuples and the output format is
    the default one, which is a ``TTree``: the reader of ``dataframe_snapshot_ntuple.cxx``'s
    ``DefaultFormatWarning`` asks for exactly this sentence."""
    frame = ROOT.RDataFrame("ntuple", _ntuple(tmp_path))
    frame.Snapshot("t", str(tmp_path / "written.root"), ["pt"])
    assert capsys.readouterr().err == f"Warning in <Snapshot>: {snapshot.DEFAULT_FORMAT}\n"


def test_an_ntuple_read_into_an_rntuple_output_says_nothing(tmp_path, capsys) -> None:
    options = ROOT.RDF.RSnapshotOptions()
    options.fOutputFormat = ROOT.RDF.ESnapshotOutputFormat.kRNTuple
    frame = ROOT.RDataFrame("ntuple", _ntuple(tmp_path))
    frame.Snapshot("t", str(tmp_path / "written.root"), ["pt"], options)
    assert snapshot.DEFAULT_FORMAT not in capsys.readouterr().err
