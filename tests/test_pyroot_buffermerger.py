"""``ROOT::TBufferMerger``: threads writing files in memory, merged into one on disk."""

from __future__ import annotations

import threading

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import files
from xrdroot.pyroot.core.directories import current_directory


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    yield tmp_path
    ROOT.gROOT.cd()


def _entries(path: str, name: str = "t") -> list[float]:
    return [float(x) for x in xrdroot.open_root(path)[name]["x"].array()]


def test_a_write_merges_the_file_and_empties_its_trees_but_not_its_histograms(here):
    merger = ROOT.ROOT.TBufferMerger("merged.root")
    first = merger.GetFile()
    assert not ROOT.gROOT.GetListOfFiles().FindObject(first)
    assert current_directory() is first
    histogram = ROOT.TH1F("h", "h", 10, 0.0, 10.0)
    histogram.SetDirectory(first)
    tree = ROOT.TNtuple("t", "t", "x")
    tree.SetDirectory(first)
    tree.Fill(1.0)
    tree.Fill(2.0)
    histogram.Fill(1.0)
    assert first.Write() == 0
    assert tree.GetEntries() == 0 and histogram.GetEntries() == 1
    assert first.GetListOfKeys().GetSize() == 0
    histogram.Fill(2.0)
    tree.Fill(3.0)
    first.Write()
    second = merger.GetFile()
    other = ROOT.TNtuple("t", "t", "x")
    other.SetDirectory(second)
    other.Fill(9.0)
    second.Write()
    _check_merged(merger)


def _check_merged(merger: object) -> None:
    merged = xrdroot.open_root("merged.root")
    assert merged.keys() == ["h", "t"]
    assert merged["h"].values().sum() == 3.0  # the histogram, not emptied, is added again
    assert _entries("merged.root") == [1.0, 2.0, 3.0, 9.0]
    opened = ROOT.TFile("merged.root")
    assert opened.GetTitle() == "merged.root"  # TFile::Open(name, option, name, compress)
    opened.Close()
    assert "3 file(s) merged" in repr(merger)


def test_threads_each_writing_their_own_file_are_all_merged(here):
    from xrdroot.pyroot.core import directories

    merger = ROOT.TBufferMerger("threads.root")
    ROOT.EnableThreadSafety()

    def work(seed: int) -> None:
        mine = merger.GetFile()
        tree = ROOT.TNtuple("t", "t", "x")
        for value in range(100):
            tree.Fill(seed * 1000.0 + value)
        mine.Write()

    try:
        workers = [threading.Thread(target=work, args=(seed,)) for seed in range(1, 5)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
    finally:
        directories._THREADED.clear()
    values = _entries("threads.root")
    assert len(values) == 400
    assert sorted(values) == sorted(s * 1000.0 + v for s in range(1, 5) for v in range(100))


def test_a_directory_in_the_file_is_made_again_after_each_merge(here):
    merger = ROOT.TBufferMerger("nested.root")
    mine = merger.GetFile()
    below = mine.mkdir("d")
    tree = ROOT.TNtuple("t", "t", "x")
    tree.SetDirectory(below)
    tree.Fill(1.0)
    mine.Write()
    tree.Fill(2.0)
    mine.Write()
    assert [float(x) for x in xrdroot.open_root("nested.root")["d"]["t"]["x"].array()] == [1, 2]


def test_an_output_that_cannot_be_written_is_roots_error_and_hands_out_no_file(here, capfd):
    (here / "there.root").write_bytes(b"")
    refused = ROOT.TBufferMerger("there.root", "CREATE")
    err = capfd.readouterr().err
    assert "Error in <TFile::TFile>: file there.root already exists" in err
    assert "Error in <TBufferMerger>: cannot write to output file" in err
    with pytest.raises(RuntimeError, match="could not be opened for writing"):
        refused.GetFile()
    ROOT.TBufferMerger("there.root", "READ")
    assert "cannot write to output file" in capfd.readouterr().err


def test_an_output_updated_keeps_what_it_held_ahead_of_what_is_merged(here):
    written = ROOT.TFile("kept.root", "RECREATE")
    kept = ROOT.TNtuple("t", "t", "x")
    kept.Fill(5.0)
    written.Write()
    written.Close()
    merger = ROOT.TBufferMerger("kept.root", "UPDATE")
    mine = merger.GetFile()
    tree = ROOT.TNtuple("t", "t", "x")
    tree.Fill(6.0)
    mine.Write()
    assert _entries("kept.root") == [5.0, 6.0]


def test_without_trees_only_the_other_objects_are_merged(here):
    merger = ROOT.TBufferMerger("notrees.root")
    merger.SetNotrees(True)
    assert merger.GetNotrees() is True
    mine = merger.GetFile()
    ROOT.TNtuple("t", "t", "x").Fill(1.0)
    ROOT.TH1F("h", "h", 4, 0.0, 4.0).Fill(1.0)
    mine.Write()
    assert xrdroot.open_root("notrees.root").keys() == ["h"]


def test_the_settings_root_632_removed_answer_as_it_does(here):
    merger = ROOT.TBufferMerger("settings.root")
    assert merger.GetMergeOptions() == ""
    merger.SetMergeOptions("fast")
    assert merger.GetMergeOptions() == "fast"
    merger.SetAutoSave(1024)
    merger.SetCompressTemporaryKeys(True)
    assert (merger.GetQueueSize(), merger.GetBuffered(), merger.GetAutoSave()) == (0, 0, 0)
    assert merger.GetCompressTemporaryKeys() is False


def test_a_threads_write_checkpoints_however_deep_another_threads_write_is():
    """The nesting that keeps a directory's inner ``Write`` from checkpointing is per thread:
    one thread inside a ``Write`` does not stop another's file from being finished."""
    seen: list[int] = []

    def inside() -> None:
        files._WRITE_DEPTH.value = 5
        seen.append(files._WRITE_DEPTH.value)

    worker = threading.Thread(target=inside)
    worker.start()
    worker.join()
    assert seen == [5] and files._WRITE_DEPTH.value == 0
