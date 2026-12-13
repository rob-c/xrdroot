"""``TFileMerger``: ROOT's ``hadd``, from the API the merging tutorial uses."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT


@pytest.fixture
def two_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for index in range(2):
        histogram = ROOT.TH1F(f"h{index}", f"h{index}", 10, 0.0, 1.0)
        for _ in range(3 + index):
            histogram.Fill(0.5)
        written = ROOT.TFile(f"tomerge{index}.root", "RECREATE")
        histogram.Write()
        written.Close()
    return tmp_path


def test_the_merging_tutorials_flag_combination_merges_every_key(two_files):
    with ROOT.TFileMerger(False) as merger:
        assert merger.OutputFile("merged.root") is True
        assert merger.GetOutputFile().GetTitle() == "merged.root"
        for index in range(2):
            assert merger.AddFile(f"tomerge{index}.root") is True
        mode = ROOT.TFileMerger.kAll | ROOT.TFileMerger.kIncremental
        assert merger.PartialMerge(mode) is True
        merger.Reset()

    merged = xrdroot.open_root("merged.root")
    assert sorted(merged.keys()) == ["h0", "h1"]
    assert merged["h0"].values().sum() == 3.0
    assert merged["h1"].values().sum() == 4.0


def test_an_open_file_can_be_added_by_its_own_object(two_files):
    merger = ROOT.TFileMerger()
    merger.OutputFile("merged.root")
    opened = ROOT.TFile("tomerge0.root")
    assert merger.AddFile(opened) is True
    opened.Close()
    assert merger.Merge() is True
    assert xrdroot.open_root("merged.root").keys() == ["h0"]


def test_a_merger_without_an_output_or_without_inputs_merges_nothing():
    merger = ROOT.TFileMerger()
    assert merger.GetOutputFile() is None
    assert merger.PartialMerge() is False
    assert merger.Merge() is False
    merger.OutputFile("nowhere.root")
    assert merger.Merge() is False
    assert "0 input(s)" in repr(merger)
    # the output object answers with its name as ROOT's TFile does, and says so in repr
    named = ROOT.TFileMergerOutput("out.root")
    assert named.GetName() == "out.root"
    assert "out.root" in repr(named)


def test_the_flags_are_kept_and_a_merge_without_trees_leaves_them_out(two_files):
    merger = ROOT.TFileMerger()
    merger.OutputFile("merged.root")
    merger.SetMergeOptions(ROOT.TFileMerger.kNoTrees)
    assert merger.GetMergeOptions() == ROOT.TFileMerger.kNoTrees
    merger.SetFastMethod(True)
    merger.SetCompressionAlgorithm(0)
    merger.SetMsgLevel(0)
    merger.SetPrintLevel(-1)
    merger.SetMsgPrefix("testKeyOrder")
    merger.AddFileImpl("tomerge0.root")
    assert merger.PartialMerge(ROOT.TFileMerger.kNoTrees) is True
    # a merger that is left without merging merges on the way out of the with
    other = ROOT.TFileMerger(False)
    other.OutputFile("other.root")
    other.AddFile("tomerge1.root")
    with other:
        pass
    assert xrdroot.open_root("other.root").keys() == ["h1"]


def test_root_s_merger_takes_its_two_flags_and_merges_the_same_either_way(two_files):
    # `new TFileMerger(kFALSE, kFALSE)` - roottest/root/io/filemerger/execKeyOrder.C -
    # names ROOT's isLocal and histoOneGo, neither of which changes what is written.
    merger = ROOT.TFileMerger(False, False)
    assert merger.OutputFile("merged.root") is True
    assert merger.AddFile("tomerge0.root") is True
    assert merger.Merge() is True
    assert xrdroot.open_root("merged.root").keys() == ["h0"]


def test_an_object_without_a_name_is_added_as_it_is(two_files):
    class Opened:
        pass

    merger = ROOT.TFileMerger()
    merger.OutputFile("merged.root")
    assert merger.AddFile(Opened()) is True
    assert "1 input(s)" in repr(merger)


def test_a_merge_takes_only_the_listed_names_and_a_listed_directory_whole(
    tmp_path, monkeypatch
):
    """``kOnlyListed``: ``hprof`` and the folder it names, nothing else - as mergeSelective
    makes its ``exclusive.root``; ``ClearObjectNames`` forgets the list."""
    monkeypatch.chdir(tmp_path)
    for index in range(2):
        with ROOT.TFile(f"tomerge{index}.root", "RECREATE") as written:
            ROOT.TH1F("hpx", "x", 10, 0.0, 1.0).Write()
            ROOT.TProfile("hprof", "p", 10, 0.0, 1.0).Write()
            folder = written.mkdir("folder")
            folder.cd()
            ROOT.TH1F("hpx1", "x1", 10, 0.0, 1.0).Write()
    merger = ROOT.TFileMerger(False)
    merger.OutputFile("exclusive.root")
    merger.AddObjectNames("hprof folder")
    for index in range(2):
        merger.AddFile(f"tomerge{index}.root")
    mode = ROOT.TFileMerger.kAll | ROOT.TFileMerger.kIncremental | ROOT.TFileMerger.kOnlyListed
    assert merger.PartialMerge(mode) is True
    assert merger.ClearObjectNames() is None
    merged = xrdroot.open_root("exclusive.root")
    assert sorted(merged.keys()) == ["folder", "hprof"]
    assert sorted(merged["folder"].keys()) == ["hpx1"]


def test_a_merge_skips_the_listed_names_and_a_listed_directory_whole(tmp_path, monkeypatch):
    """``kSkipListed``: everything but ``hprof`` and the folder, as mergeSelective's
    ``skipped.root`` has it - the trees and the other histograms still in."""
    monkeypatch.chdir(tmp_path)
    for index in range(2):
        with ROOT.TFile(f"tomerge{index}.root", "RECREATE") as written:
            ROOT.TH1F("hpx", "x", 10, 0.0, 1.0).Write()
            ROOT.TProfile("hprof", "p", 10, 0.0, 1.0).Write()
            folder = written.mkdir("folder")
            folder.cd()
            ROOT.TH1F("hpx1", "x1", 10, 0.0, 1.0).Write()
    merger = ROOT.TFileMerger(False)
    merger.OutputFile("skipped.root")
    merger.AddObjectNames("hprof")
    merger.AddObjectNames("folder")
    for index in range(2):
        merger.AddFile(f"tomerge{index}.root")
    mode = ROOT.TFileMerger.kAll | ROOT.TFileMerger.kIncremental | ROOT.TFileMerger.kSkipListed
    assert merger.PartialMerge(mode) is True
    assert sorted(xrdroot.open_root("skipped.root").keys()) == ["hpx"]


def test_a_partial_merge_forgets_what_it_merged_and_keeps_one_cycle_of_each_name(two_files):
    """``fastMergeServer.C``'s loop: the same output, one more file in memory at a time."""
    merger = ROOT.TFileMerger(False, False)
    memory = ROOT.TMemFile("part.root", "RECREATE")
    histogram = ROOT.TH1F("h", "h", 10, 0.0, 1.0)
    histogram.Fill(0.5)
    value = np.zeros(1, dtype=np.float32)
    tree = ROOT.TTree("t", "t")
    tree.Branch("x", value, "x/F")
    for round_ in range(3):
        value[0] = round_
        tree.Fill()
        memory.Write()
        merger.OutputFile("merged.root", "UPDATE")
        assert merger.AddAdoptFile(memory) is True
        assert merger.PartialMerge(ROOT.TFileMerger.kAllIncremental) is True
        assert merger.PartialMerge(ROOT.TFileMerger.kAllIncremental) is False  # nothing is left
        memory.ResetAfterMerge(None)
        histogram.Reset()
        histogram.Fill(0.5)
        assert (tree.GetEntries(), memory.GetListOfKeys().GetSize()) == (0, 0)
    memory.Close()
    with xrdroot.open_root("merged.root") as merged:
        assert [(key.name, key.cycle) for key in merged._keys] == [("h", 1), ("t", 1)]
        assert merged["h"].values().sum() == 3.0
        assert merged["t"]["x"].array().tolist() == [0.0, 1.0, 2.0]
