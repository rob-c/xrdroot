"""A merger's output and its inputs changed between one merge and the next, as
``parallelMergeServer.C`` changes them: trees merged once and for all, histograms every time.

What ROOT 6.40 printed for the same calls is what is asserted here.
"""

from __future__ import annotations

import io

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core.directories import current_directory


@pytest.fixture(autouse=True)
def here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _sent(entries):
    """A file in memory with a histogram and a tree of so many entries, as a client sends."""
    made = ROOT.TMemFile("in.root", "RECREATE")
    made.mkdir("below")
    histogram = ROOT.TH1F("h", "h", 4, 0, 4)
    value = np.zeros(1, dtype=np.int32)
    tree = ROOT.TTree("T", "T")
    tree.Branch("x", value, "x/I")
    for value[0] in range(entries):
        histogram.Fill(value[0])
        tree.Fill()
    made.Write()
    data = made._memory.getvalue()
    made.Close()
    return ROOT.TMemFile("in.root", data, len(data), "UPDATE")


def _keys(directory):
    return [(key.GetName(), key.GetCycle()) for key in directory.GetListOfKeys()
            if key.GetName() != "below"]  # fmt: skip


@pytest.mark.parametrize("what, left, entries", [
    ("kResetable", [("T", 1)], (None, 5)),
    ("kNonResetable", [("h", 1)], (5.0, None)),
    ("kAll", [("h", 1), ("T", 1)], (5.0, 5)),
])  # fmt: skip
def test_only_what_is_asked_for_is_merged(what, left, entries):
    merger = ROOT.TFileMerger(False, True)
    merger.OutputFile("out.root", "RECREATE")
    for count in (3, 2):
        merger.AddFile(_sent(count))
        assert merger.PartialMerge(getattr(merger, what) | merger.kIncremental) is True
    output = merger.GetOutputFile()
    assert sorted(_keys(output)) == sorted(left)
    found = [output.Get(name) for name in ("h", "T")]
    assert tuple(one.GetEntries() if one else None for one in found) == entries
    output.Close()


def test_the_output_is_a_file_of_its_own_and_not_the_current_directory():
    before = current_directory()
    merger = ROOT.TFileMerger(False)
    merger.OutputFile("out.root")
    output = merger.GetOutputFile()
    assert current_directory() is before
    assert (output.ClassName(), output.IsWritable(), _keys(output)) == ("TFile", True, [])
    output.Close()


def test_the_output_stays_open_from_one_merge_to_the_next():
    merger = ROOT.TFileMerger(False)
    merger.OutputFile("out.root")
    output = merger.GetOutputFile()
    for count in (3, 2):
        if output.GetKey("h"):
            output.GetKey("h").Delete()
        merger.AddFile(_sent(count))
        assert merger.PartialMerge(merger.kAllIncremental)
        assert merger.GetOutputFile() is output and output.IsOpen()
        assert output in list(ROOT.gROOT.GetListOfFiles())
    assert merger.OutputFile("other.root") and not output.IsOpen()
    with xrdroot.open_root("out.root") as merged:  # the first histogram had been taken out
        assert merged["h"].values().sum() == 2.0
        assert merged["T"]["x"].array().tolist() == [0, 1, 2, 0, 1]


def test_an_output_there_already_is_begun_again_or_added_to_or_refused(here, capfd):
    (here / "e.root").write_text("junk")
    merger = ROOT.TFileMerger(False)
    assert merger.OutputFile("e.root", "CREATE") is False
    assert merger.OutputFile("e.root", False) is False
    assert merger.GetOutputFile() is None
    assert capfd.readouterr().err.count("cannot open the MERGER output file") == 2
    assert merger.OutputFile("e.root") and not (here / "e.root").exists()
    assert merger.OutputFile("new.root", "CREATE")
    with xrdroot.create("there.root") as made:
        made["n"] = "text"
    assert merger.OutputFile("there.root", "UPDATE")
    assert _keys(merger.GetOutputFile()) == [("n", 1)]
    merger.GetOutputFile().Close()


def test_a_key_deleted_from_a_file_in_memory_is_not_merged():
    sent = _sent(3)
    assert sent.IsWritable() and sent.GetOption() == "UPDATE"
    assert sent.Get("h").GetEntries() == 3
    sent.GetKey("T").Delete()
    assert _keys(sent) == [("h", 1)]
    merger = ROOT.TFileMerger(False)
    merger.OutputFile("out.root")
    merger.AddFile(sent)
    merger.Merge()
    with xrdroot.open_root("out.root") as merged:
        assert sorted(merged.keys()) == ["below", "h"]


def test_a_deleted_cycle_leaves_the_one_before_it():
    with xrdroot.create("a.root") as made:
        made["n"], made["n"] = "first", "second"
    held = ROOT.TFile("a.root", "UPDATE")
    held.GetKey("n").Delete()
    assert _keys(held) == [("n", 1)]
    held.Close()
    with xrdroot.open_root("a.root") as read:
        assert read["n"] == "first"


def test_a_key_of_a_file_only_read_is_not_deleted(capfd):
    with xrdroot.create("a.root") as made:
        made["n"] = "text"
    held = ROOT.TFile("a.root")
    held.GetKey("n").Delete()
    ROOT.TKey("loose").Delete()
    assert _keys(held) == [("n", 1)]
    assert capfd.readouterr().err.count("Error in <TKey::Delete>") == 2


def test_a_record_is_copied_into_another_file_by_a_key_of_it():
    """``R__MigrateKey``: the histogram a client sent before, replaced by its newest."""
    older, newer = _sent(2), _sent(4)
    for count in (1, 2):
        key = ROOT.TKey(older, newer.GetKey("h"), 0)
        older.SumBuffer(key.GetObjlen())
        assert (key.GetName(), key.GetCycle(), key.GetClassName()) == ("h", count + 1, "TH1F")
        assert key.WriteFile(0) == key.GetNbytes() > 0
    assert not older.TestBit(ROOT.TFile.kWriteError) and ROOT.TFile.kWriteError == 16384
    older.SaveSelf()
    assert older.Get("h;3").GetEntries() == 4  # the file is open still
    assert older.Get("h;1").GetEntries() == 2
    with xrdroot.open_root(io.BytesIO(older._snapshot())) as whole:
        assert whole["h"].values().sum() == 4


def test_a_record_copied_into_a_file_that_described_nothing_is_described_there():
    """A client's first upload is an empty file, and the server adds its next one to it."""
    data = b""
    older = ROOT.TMemFile("in.root", data, len(data), "UPDATE")
    older._snapshot()
    ROOT.TKey(older, _sent(4).GetKey("h"), 0)
    with xrdroot.open_root(io.BytesIO(older._snapshot())) as whole:
        assert whole["h"].values().sum() == 4


def test_a_key_is_not_copied_where_there_is_no_record_or_no_file_to_write():
    sent = _sent(1)
    with xrdroot.create("a.root") as made:
        made["n"] = "text"
    reading = ROOT.TFile("a.root")
    with pytest.raises(UnsupportedFeatureError, match="open to be written"):
        ROOT.TKey(reading, sent.GetKey("h"), 0)
    sent.WriteTObject(ROOT.TNamed("new", ""))
    with pytest.raises(UnsupportedFeatureError, match="WriteTObject"):
        ROOT.TKey(sent, sent.GetKey("new"), 0)


def test_the_classes_emptied_after_a_merge_are_trees_and_directories():
    names = ("TTree", "TNtuple", "TDirectoryFile", "TFile", "TMemFile")
    assert all(ROOT.TClass.GetClass(name).GetResetAfterMerge() for name in names)
    for name in ("TH1F", "TGraph", "TList", "TNamed", "TKey"):
        assert ROOT.TClass.GetClass(name).GetResetAfterMerge() is None


def test_what_empties_them_does():
    reset = ROOT.TClass.GetClass("TTree").GetResetAfterMerge()
    held = ROOT.TMemFile("m.root", "RECREATE")
    below = held.mkdir("below")
    value = np.zeros(1, dtype=np.int32)
    trees = []
    for directory in (held, below):
        directory.cd()
        trees.append(ROOT.TTree("T", "T"))
        trees[-1].Branch("x", value, "x/I")
        trees[-1].Fill()
    reset(below, None)
    assert [tree.GetEntries() for tree in trees] == [1, 0]
    trees[1].Fill()
    reset(trees[1], None)
    assert trees[1].GetEntries() == 0
    reset(held, None)
    assert trees[0].GetEntries() == 0
    held.Close()


def test_a_table_is_looked_in_by_the_name_a_tstring_holds():
    table = ROOT.THashTable()
    table.Add(ROOT.TNamed("abc.root", ""))
    assert table.FindObject(ROOT.TString("abc.root")).GetName() == "abc.root"
    assert table.FindObject(ROOT.TString("other")) is None
