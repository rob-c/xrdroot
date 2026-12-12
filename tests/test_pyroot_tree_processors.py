"""``TTreeProcessorMT`` and ``TTreeProcessorMP``: a function handed a reader a piece at a time."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core.directories import current_directory
from xrdroot.pyroot.trees import processors


def _ntuple_file(name: str, values: list[float], tree: str = "nt") -> None:
    opened = ROOT.TFile(name, "RECREATE")
    ntuple = ROOT.TNtuple(tree, tree, "x")
    for value in values:
        ntuple.Fill(value)
    opened.Write()
    opened.Close()


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _ntuple_file("a.root", [1.0, 2.0, 3.0])
    _ntuple_file("b.root", [4.0, 5.0])
    _ntuple_file("empty.root", [])
    held = ROOT.TFile("histogram.root", "RECREATE")
    ROOT.TH1F("h", "h", 2, 0.0, 1.0).Write()
    held.Close()
    ROOT.gROOT.cd()
    return tmp_path


def _collect(seen: list[float]) -> object:
    def read(reader: ROOT.TTreeReader) -> None:
        value = ROOT.TTreeReaderValue["float"](reader, "x")
        while reader.Next():
            seen.append(value.__deref__())

    return read


def test_the_mt_processor_reads_each_file_in_turn_the_first_tree_when_none_is_named(dataset):
    seen: list[float] = []
    before = current_directory()
    ROOT.ROOT.TTreeProcessorMT(["a.root", "b.root"]).Process(_collect(seen))
    assert seen == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert current_directory() is before  # the files of the dataset are not left current
    named: list[float] = []
    ROOT.TTreeProcessorMT("b.root", "nt", 4).Process(_collect(named))
    assert named == [4.0, 5.0]
    assert "2 file(s)" in repr(ROOT.TTreeProcessorMT(["a.root", "b.root"]))


def test_the_mt_processors_range_counts_across_the_files_and_skips_those_it_misses(dataset):
    seen: list[float] = []
    ROOT.TTreeProcessorMT(["a.root", "empty.root", "b.root"], "nt", 0, (2, 4)).Process(
        _collect(seen))
    assert seen == [3.0, 4.0]


def test_the_mt_processor_of_a_tree_walks_its_range_or_its_entry_list(dataset):
    opened = ROOT.TFile("a.root")
    tree = opened.Get("nt")
    seen: list[float] = []
    ROOT.TTreeProcessorMT(tree).Process(_collect(seen))
    ROOT.TTreeProcessorMT(tree, 0, (1, 2)).Process(_collect(seen))
    chosen = ROOT.TEntryList("chosen", "chosen")
    chosen.Enter(0)
    chosen.Enter(2)
    ROOT.TTreeProcessorMT(tree, chosen).Process(_collect(seen))
    assert seen == [1.0, 2.0, 3.0, 2.0, 1.0, 3.0]
    assert repr(ROOT.TTreeProcessorMT(tree)) == "<TTreeProcessorMT over nt>"
    opened.Close()


def test_the_mt_processor_says_which_file_lacks_the_tree_or_cannot_be_opened(dataset, capfd):
    with pytest.raises(RuntimeError, match="cannot find a tree called 'missing'"):
        ROOT.TTreeProcessorMT("a.root", "missing").Process(_collect([]))
    with pytest.raises(RuntimeError, match=r"cannot find any tree in histogram\.root"):
        ROOT.TTreeProcessorMT("histogram.root").Process(_collect([]))
    with pytest.raises(OSError, match=r"cannot open nowhere\.root"):
        ROOT.TTreeProcessorMT("nowhere.root").Process(_collect([]))
    capfd.readouterr()


def test_the_tasks_per_worker_hint_is_roots_ten_until_it_is_set():
    assert ROOT.TTreeProcessorMT.GetTasksPerWorkerHint() == 10
    ROOT.TTreeProcessorMT.SetTasksPerWorkerHint(3)
    try:
        assert ROOT.TTreeProcessorMT.GetTasksPerWorkerHint() == 3
    finally:
        ROOT.TTreeProcessorMT.SetTasksPerWorkerHint(10)


def _histogram_of(reader: ROOT.TTreeReader) -> object:
    value = ROOT.TTreeReaderValue["float"](reader, "x")
    made = ROOT.TH1F("part", "part", 10, 0.0, 10.0)
    while reader.Next():
        made.Fill(value.__deref__())
    return made


def test_the_mp_processor_merges_every_files_result_into_the_first(dataset):
    chain = ROOT.TChain("nt")
    chain.Add("a.root")
    chain.Add("empty.root")
    chain.Add("b.root")
    workers = ROOT.ROOT.TTreeProcessorMP(3)
    merged = workers.Process(chain, _histogram_of, "nt")
    assert merged.GetEntries() == 5 and merged.GetName() == "part"
    assert merged.GetDirectory() is None  # ROOT's DetachRes
    again = workers.Process(["a.root", "b.root"], _histogram_of)
    assert again.GetEntries() == 5
    single = workers.Process("b.root", _histogram_of, ROOT.TEntryList(), "nt")
    assert single.GetEntries() == 2
    assert workers.Process("empty.root", _histogram_of) is None
    named = workers.Process("a.root", lambda reader: ROOT.TNamed("n", "t"))
    assert named.GetName() == "n"  # an object in no directory is returned as it is
    assert workers.GetNWorkers() == 3
    workers.SetNWorkers(0)
    assert workers.GetNWorkers() >= 1
    assert "worker(s)" in repr(workers)


def test_the_mp_processor_of_a_tree_hands_the_entry_list_to_the_reader(dataset):
    opened = ROOT.TFile("a.root")
    tree = opened.Get("nt")
    chosen = ROOT.TEntryList("chosen", "chosen")
    chosen.Enter(1)
    merged = ROOT.TTreeProcessorMP(2).Process(tree, _histogram_of, chosen)
    assert merged.GetEntries() == 1 and merged.GetMean() == 2.0
    assert ROOT.TTreeProcessorMP(2).Process(tree, _histogram_of).GetEntries() == 3
    opened.Close()


def test_the_mp_processor_warns_of_a_first_entry_and_ignores_it(dataset, capfd):
    merged = ROOT.TTreeProcessorMP(1).Process("a.root", _histogram_of, "nt", 0, 2)
    assert merged.GetEntries() == 3
    assert ("Warning in <TTreeProcessorMP::Process>: support for generic 'first entry' "
            "(jFirst > 0) not implemented yet - ignoring") in capfd.readouterr().err


def test_the_mp_processor_refuses_what_it_cannot_do_as_root_does(dataset):
    workers = ROOT.TTreeProcessorMP(2)
    with pytest.raises(UnsupportedFeatureError, match="nToProcess is not supported"):
        workers.Process("a.root", _histogram_of, "nt", 2)
    chosen = ROOT.TEntryList("chosen", "chosen")
    chosen.Enter(0)
    with pytest.raises(UnsupportedFeatureError, match="TEntryList over files"):
        workers.Process(["a.root"], _histogram_of, chosen, "nt")


class _Adding(ROOT.TSelector):
    """A selector that fills one histogram, and counts what it is handed."""

    def Version(self):
        return 2

    def SlaveBegin(self, tree=None):
        self.reader = ROOT.TTreeReader(tree) if tree else ROOT.TTreeReader()
        self.reader.SetTree(tree)  # none yet: a worker is given its tree by Init
        self.x = ROOT.TTreeReaderValue["float"](self.reader, "x")
        self.fOutput.Add(ROOT.TH1F("xs", "", 10, 0, 10))

    def Init(self, tree=None):
        self.reader.SetTree(tree)

    def Process(self, entry):
        self.reader.SetLocalEntry(entry)
        self.fOutput.FindObject("xs").Fill(self.x.Get()[0])
        self.fStatus += 1
        return True


def test_the_mp_processor_runs_a_selector_whose_workers_send_back_only_their_output(dataset):
    selector = _Adding()
    made = ROOT.TTreeProcessorMP(2).Process(["a.root", "b.root", "empty.root"], selector, "nt")
    assert made.ClassName() == "TSelectorList"
    assert made.FindObject("xs").GetEntries() == 5 and made.FindObject("xs").GetMean() == 3.0
    assert selector.GetStatus() == 0  # what a worker counts is lost with it, as ROOT's is


def test_the_mp_processor_runs_a_selector_over_the_entries_a_list_names(dataset):
    opened = ROOT.TFile("a.root")
    chosen = ROOT.TEntryList("chosen", "chosen")
    chosen.Enter(2)
    made = ROOT.TTreeProcessorMP(2).Process(opened.Get("nt"), _Adding(), chosen)
    assert made.FindObject("xs").GetMean() == 3.0 and made.FindObject("xs").GetEntries() == 1


def test_a_reader_with_no_tree_yet_has_no_entry_to_set(dataset):
    assert ROOT.TTreeReader().SetLocalEntry(0) != 0


def test_the_mp_processor_takes_a_collection_of_files_or_a_chain_with_no_tree_named(dataset):
    files, chain = ROOT.TFileCollection(), ROOT.TChain()
    for name in ("a.root", "b.root"):
        files.Add(ROOT.TFileInfo(name))
        chain.Add(name)
    for source in (files, chain):
        made = ROOT.TTreeProcessorMP(2).Process(source, _Adding())
        assert made.FindObject("xs").GetEntries() == 5
    assert processors._opened_by(ROOT.TUrl("root://h//a.root")) == "root://h//a.root"
