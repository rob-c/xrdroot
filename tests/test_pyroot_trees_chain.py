"""``TChain`` and ``TTreeReader``: files read as one tree, and a tree walked by a reader.

The files are written here, three of ten entries each, so that entry
numbers across the chain and within each file can both be checked.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pycxx.runtime.objects import NullPointer
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import (
    TChain,
    TTree,
    TTreeReader,
    TTreeReaderArray,
    TTreeReaderValue,
    wrap,
)
from xrdroot.pyroot.trees.entrylist import file_name

PER_FILE = 10


@pytest.fixture
def files(tmp_path):
    made = []
    for number in range(3):
        x, v = np.zeros(1), std.vector["float"]()
        t = TTree("events", "")
        t.Branch("x", x, "x/D")
        t.Branch("v", v)
        for i in range(PER_FILE):
            x[0] = number * PER_FILE + i
            v.assign([x[0]] * (i % 3))
            t.Fill()
        path = tmp_path / f"run{number}.root"
        with xrdroot.create(str(path)) as f:
            t.SetDirectory(f)
            t.Write()
        made.append(str(path))
    return made


def test_a_chain_adds_files_by_name_by_wildcard_and_by_another_chain(files, tmp_path):
    chain = TChain("events")
    assert (chain.GetEntries(), chain.GetNtrees()) == (0, 0)
    added = (chain.Add(files[0]), chain.Add(str(tmp_path / "run[12].root")))
    assert (added, chain.GetNtrees(), chain.GetEntries()) == ((1, 2), 3, 30)
    assert [element.GetTitle() for element in chain.GetListOfFiles()] == files
    assert chain.GetListOfFiles()[0].GetName() == "events"
    assert chain.Project("projected", "x", "", "goff") == 30
    assert ROOT.gROOT.FindObject("projected").GetEntries() == 30
    other = TChain("events")
    added = (other.Add(chain), other.AddFile(files[0], -1, "events"))
    assert (added, other.GetEntries(), other.GetEntries("x < 5")) == ((3, 1), 40, 10)
    named = TChain("ignored")
    named.Add(f"{files[1]}/events")
    assert (named.GetEntries(), other.ClassName()) == (PER_FILE, "TChain")
    for each in (chain, other, named):
        each._xrd.close()


def test_a_chain_with_no_files_draws_scans_and_projects_nothing_and_says_nothing(tmp_path, capsys):
    """ROOT's ``TChain`` draws through the tree its first element holds, and a chain that a pattern
    matched nothing for holds none - so ``testFriend3.cc``'s ``ch->Draw`` returns quietly, and its
    ``ch->AddFriend("ntp2")`` finds the in-memory chain of that name and takes it as a friend,
    leaving nothing for the macro to fail on."""
    chain, friend = TChain("ntp1"), TChain("ntp2")
    assert chain.Add(str(tmp_path / "MC2*.root")) == 0
    assert (chain.Draw("ntp2.runNumber"), chain.Scan("x"), chain.Project("h", "x")) == (-1, -1, -1)
    chain.AddFriend("ntp2")
    assert chain.Draw("ntp2.runNumber") == -1
    assert capsys.readouterr().out == ""
    assert (friend.GetEntries(), chain.GetNtrees()) == (0, 0)


def _chained(files):
    chain = TChain("events")
    for path in files:
        chain.Add(path)
    return chain


def test_a_chain_reads_entries_across_its_files_in_order(files):
    chain = _chained(files)
    x = np.zeros(1)
    chain.SetBranchAddress("x", x)
    total = 0.0
    for i in range(chain.GetEntries()):
        chain.GetEntry(i)
        total += x[0]
    assert (total, chain.GetTreeNumber()) == (sum(range(30)), 2)
    assert chain.Draw("x", "x > 14", "goff") == 15
    assert [branch.GetName() for branch in chain.GetListOfBranches()] == ["x", "v"]
    wrapped = wrap(chain._xrd)
    assert (wrapped.GetEntries(), wrapped.GetNtrees()) == (30, 3)
    chain._xrd.close()


def test_a_chain_knows_which_file_each_entry_is_in(files):
    chain = _chained(files)
    assert chain.GetTreeNumber() == -1
    assert (chain.LoadTree(25), chain.GetTreeNumber(), chain.LoadTree(99)) == (5, 2, -2)
    assert chain.GetTreeOffset() == [0, 10, 20, 30]
    tree = chain.GetTree()
    assert (tree.GetEntries(), tree.ClassName()) == (PER_FILE, "TTree")
    chain._xrd.close()


def test_a_chain_reads_trees_of_different_names_across_files(tmp_path):
    p1, p2 = tmp_path / "a.root", tmp_path / "b.root"
    for path, tname, vals in ((p1, "T1", [1.0, 2.0]), (p2, "T2", [3.0, 4.0, 5.0])):
        with xrdroot.create(str(path)) as out:
            out[tname] = {"x": np.asarray(vals, dtype=np.float64)}
    chain = TChain("T")
    chain.Add(f"{p1}/T1")
    chain.Add(f"{p2}/T2")
    assert chain.GetEntries() == 5
    assert chain.LoadTree(0) == 0 and chain.GetTree().GetName() == "T1"
    assert chain.LoadTree(2) == 0 and chain.GetTree().GetName() == "T2"
    chain._xrd.close()


def test_a_reader_walks_every_entry_and_its_values_read_as_cplusplus_reads_them(files):
    with xrdroot.open_root(files[0]) as f:
        reader = TTreeReader("events", f)
        x = TTreeReaderValue["double"](reader, "x")
        v = TTreeReaderArray["float"](reader, "v")
        with pytest.raises(ValueError, match="call Next first"):
            x.Get()
        seen = []
        while reader.Next():
            seen.append((x.Get()[0], x.__deref__(), float(x), int(x), list(v), len(v)))
        assert (len(seen), seen[2]) == (PER_FILE, (2.0, 2.0, 2.0, 2, [2.0, 2.0], 2))
        assert (reader.GetCurrentEntry(), x.IsValid(), x.GetBranchName()) == (PER_FILE, True, "x")
        with pytest.raises(KeyError, match="no branch called 'nope'"):
            TTreeReaderValue(reader, "nope")


def test_a_reader_walks_a_range_and_is_set_to_any_entry(files):
    with xrdroot.open_root(files[0]) as f:
        reader = TTreeReader("events", f)
        x = TTreeReaderValue["double"](reader, "x")
        v = TTreeReaderArray["float"](reader, "v")
        reader.Restart()
        reader.SetEntriesRange(4, 7)
        assert list(reader) == [4, 5, 6]
        assert (reader.SetEntry(8), reader.SetEntry(3), x.__deref__()) == (7, 0, 3.0)
        reader.SetEntry(5)
        assert (v.GetSize(), v.size(), v[1], v.At(0), v.IsEmpty()) == (2, 2, 5.0, 5.0, False)
        assert list(iter(v)) == [5.0, 5.0]
        assert (reader.GetEntries(), reader.IsChain()) == (PER_FILE, False)


def test_a_reader_is_made_from_a_tree_a_chain_a_path_or_nothing(files):
    chain = TChain("events")
    chain.Add(files[0])
    chain.Add(files[1])
    reader = TTreeReader(chain)
    assert (reader.IsChain(), reader.GetEntries(), reader.GetTree()) == (True, 20, chain)
    chain._xrd.close()
    by_path = TTreeReader("events", files[2])
    x = TTreeReaderValue(by_path, "x")
    by_path.Next()
    assert x.__deref__() == 20.0
    by_path.GetTree()._xrd._source.close()
    # ROOT looks a bare name up in gDirectory, and a reader given one it does not find there
    # is a reader with no tree: kEntryNoTree, after ROOT's error about the name.
    nowhere = TTreeReader("events")
    assert (nowhere.GetTree(), nowhere.GetEntryStatus()) == (None, TTreeReader.kEntryNoTree)
    empty = TTreeReader()
    assert not empty.Next() and empty.GetEntries() == 0 and not empty.IsChain()
    assert not TTreeReaderValue(empty, "anything").IsValid()
    with xrdroot.open_root(files[0]) as f:
        empty.SetTree(f["events"])
        assert empty.Next() and empty.GetTree().GetEntries() == PER_FILE
        from_xrd = TTreeReader(f["events"])
        assert from_xrd.GetEntries() == PER_FILE


def test_a_reader_told_a_null_tree_has_no_tree():
    """A cast null pointer is no tree: the reader stays on ``kEntryNoTree`` and ``GetTree``
    answers nothing, as it does for a name ROOT could not find."""
    for null in (ROOT.MakeNullPointer("TTree"), NullPointer("TTree*")):
        reader = TTreeReader()
        reader.SetTree(null)
        assert reader.GetTree() is None
        assert (reader.GetEntryStatus(), reader.IsInvalid()) == (
            TTreeReader.kEntryNoTree,
            True,
        )


def test_a_reader_given_an_entry_list_walks_only_its_entries(files):
    from xrdroot.pyroot.trees import TEntryList

    with xrdroot.open_root(files[0]) as f:
        tree = wrap(f["events"])
        chosen = TEntryList("chosen")
        for entry in (1, 3, 8):
            chosen.Enter(entry)
        reader = TTreeReader(tree, None, chosen)
        x = TTreeReaderValue["double"](reader, "x")
        values = []
        while reader.Next():
            values.append(x.__deref__())
        assert values == [1.0, 3.0, 8.0] and reader.GetEntries() == 3
        vector = TTreeReaderValue(TTreeReader(_vectors()), "v")
        vector._reader.Next()
        vector._reader.Next()
        assert list(vector.Get()) == [1.0] and isinstance(vector.Get(), std.vector["float"])


def _vectors():
    v = std.vector["float"]()
    t = TTree("t", "")
    t.Branch("v", v)
    for i in range(3):
        v.assign([1.0] * i)
        t.Fill()
    return t


def test_a_chain_syncs_an_entry_list_of_one_sub_list_per_file_or_says_why_not(files):
    from xrdroot.pyroot.trees import TEntryList

    chain = TChain("events")
    chain.Add(files[0])
    chain.Add(files[1])
    flat = TEntryList()
    flat.Enter(1)
    with pytest.raises(RuntimeError, match="doesn't have sub entry lists") as refused:
        chain.SetEntryList(flat, "sync")
    assert refused.value.what().startswith("In 'TChain::SetEntryList': ")
    synced = TEntryList()
    for path in files[:2]:
        sub = TEntryList("", "", "events", path)
        sub.EnterRange(0, PER_FILE)
        synced.AddSubList(sub)
    chain.SetEntryList(synced, "sync")
    import ctypes

    number = ctypes.c_int(-1)
    assert synced.GetEntryAndTree(PER_FILE + 4, number) == 4 and number.value == 1
    found = synced.GetEntryAndTree(PER_FILE + 3)
    assert found == (3, 1) and synced.GetLists().At(1).GetTreeNumber() == 1
    synced.AddSubList(TEntryList("", "", "events", files[2]))
    with pytest.raises(RuntimeError, match=r"sub entry lists in the input TEntryList \(3\)"):
        chain.SetEntryList(synced, "sync")
    wrong = TEntryList()
    wrong.AddSubList(TEntryList("", "", "events", files[0]))
    wrong.AddSubList(TEntryList("", "", "other", files[1]))
    with pytest.raises(RuntimeError, match="at index 1 doesn't correspond to treename 'events'"):
        chain.SetEntryList(wrong, "sync")
    chain.SetEntryList(None, "sync")
    from xrdroot.pyroot.core.files import TFile

    tree = TFile(files[0]).Get("events")
    named = TEntryList("", "", tree)
    assert named.GetTreeName() == "events" and named.GetFileName().endswith("run0.root")
    empty = TEntryList()
    assert empty.EnterRange(3, 3) == 0 and empty.GetEntry(0) == -1
    from xrdroot.cppstd.objects import CppInvalidArgument, CppRuntimeError

    assert CppRuntimeError().what() == "" and CppInvalidArgument("bad").what() == "bad"
    assert CppInvalidArgument().what() == ""


def test_a_reader_reads_one_leaf_of_a_branch_that_holds_several():
    """``TTreeReaderValue<double> b(reader, "b")`` of a branch declared ``a/I:b/D``: the name
    is a leaf's and not a branch's, so nothing is put back together - it reads as any number."""
    record = np.zeros(1, dtype=[("a", "i4"), ("b", "f8")])
    tree = TTree("t", "")
    tree.Branch("rec", record, "a/I:b/D")
    for i in range(2):
        record["a"], record["b"] = i, i / 2
        tree.Fill()
    reader = TTreeReader(tree)
    b = TTreeReaderValue["double"](reader, "b")
    seen = []
    while reader.Next():
        seen.append((b.Get()[0], b.__deref__()))
    assert seen == [(0.0, 0.0), (0.5, 0.5)]


def test_a_chain_merged_into_a_file_kept_open_or_closed_holds_every_entry(files, tmp_path):
    """``TChain::Merge(file, 0, "keep")`` writes the tree and leaves the file open, as
    ``hadd.C`` merges a tree; ``Merge(name, option)`` makes the file and closes it."""
    from xrdroot.pyroot.core.files import TFile

    kept = TFile(str(tmp_path / "kept.root"), "RECREATE")
    chains = _chained(files), _chained(files)
    assert chains[0].Merge(kept, 0, "keep") == 1
    assert kept.IsOpen()
    kept.Close()
    assert chains[1].Merge(str(tmp_path / "closed.root"), "") == 1
    for chain in chains:
        chain._xrd.close()
    for name in ("kept.root", "closed.root"):
        with xrdroot.open_root(str(tmp_path / name)) as merged:
            assert (merged.classnames()["events"], len(merged["events"])) == ("TTree", 30)


def test_a_chain_of_ntuples_copies_as_an_ntuple_even_from_a_directory(tmp_path):
    """ROOT's ``CloneTree`` of a chain clones its first file's tree, so a chain of
    ``TNtuple``s - here one in a directory - is copied, and merged, as a ``TNtuple``."""
    from xrdroot.pyroot.core.files import TFile
    from xrdroot.pyroot.trees import TNtuple

    path = str(tmp_path / "ntuple.root")
    written = TFile(path, "RECREATE")
    written.mkdir("dir").cd()
    ntuple = TNtuple("nt", "", "a:b")
    ntuple.Fill(1.0, 2.0)
    ntuple.Write()
    written.Close()
    chain = TChain("dir/nt")
    chain.Add(path)
    assert chain.CloneTree().ClassName() == "TNtuple"
    assert chain.CopyTree("a > 0").GetEntries() == 1
    chain.Merge(str(tmp_path / "merged.root"))
    chain._xrd.close()
    with xrdroot.open_root(str(tmp_path / "merged.root")) as merged:
        assert merged.classnames() == {"nt": "TNtuple"}


def test_a_merged_chain_keeps_the_title_of_the_tree_it_copies(tmp_path):
    """A chain is titled by whoever made it and its copy by the tree it copies: ROOT's
    ``CloneTree`` of a chain clones the first file's tree, so merging a chain of trees titled
    ``with index`` writes that title - ``cloning/references/index.ref`` prints the merged
    file's index under ``tree/with index``, not under the bare name a chain has no title for."""
    value = np.zeros(1, "i")
    paths = []
    for number in range(2):
        tree = TTree("tree", "with index")
        tree.Branch("run", value, "run/I")
        for i in range(3):
            value[0] = number * 3 + i
            tree.Fill()
        paths.append(str(tmp_path / f"index-{number}.root"))
        with xrdroot.create(paths[-1]) as f:
            tree.SetDirectory(f)
            tree.Write()
    chain = TChain("tree")
    for path in paths:
        chain.Add(path)
    assert chain.CloneTree().GetTitle() == "with index"
    assert chain.Merge(str(tmp_path / "merged.root")) == 1
    untitled = TChain("tree")
    untitled.Add(paths[0])
    assert untitled.Merge(ROOT.TString(str(tmp_path / "named.root")), "") == 1
    for each in (chain, untitled):
        each._xrd.close()
    for name in ("merged.root", "named.root"):
        with xrdroot.open_root(str(tmp_path / name)) as merged:
            assert merged["tree"].title == "with index"


def test_a_chain_notes_the_classes_of_each_file_it_opens_once(files, monkeypatch):
    """A chain opens each of its files once, and opening one notes the layouts it describes
    against their classes - which is where a class with no dictionary is warned about, as
    ``roottest/root/tree/evolution``'s ``SimpleRead.ref`` warns before its table."""
    from xrdroot.pyroot.core import files as opened_files

    noted: list[str] = []
    monkeypatch.setattr(
        opened_files, "_note_layouts", lambda reading: noted.append(reading._source.name)
    )
    chain = TChain("events")
    for path in files:
        chain.Add(path)
    backing = chain._backing()
    backing.tree(0)
    backing.tree(0)  # opened already, and ROOT opens a file it holds no more than once
    assert chain.GetEntries() == 3 * PER_FILE
    assert noted == files
    chain._xrd.close()


def test_a_chain_asks_its_schema_of_the_files_that_hold_the_tree(files, tmp_path):
    """A file the chain cannot find the tree in supplies no layout, so a schema question skips it.

    ``TChain::LoadTree`` reports such a file and reads on, which is why ``_schema_indices``
    counts a file before offering it: the first file here holds a tree of another name, so the
    columns come from the second. A second question reads the counts rather than counting again.
    """
    elsewhere = tmp_path / "elsewhere.root"
    other = TTree("different", "")
    y = np.zeros(1)
    other.Branch("y", y, "y/D")
    other.Fill()
    with xrdroot.create(str(elsewhere)) as f:
        other.SetDirectory(f)
        other.Write()
    chain = TChain("events")
    chain.Add(str(elsewhere))
    chain.Add(files[0])
    backing = chain._backing()
    assert list(backing._schema_indices()) == [1]
    assert list(backing._schema_indices()) == [1]
    assert sorted(backing.keys()) == ["v", "x"]
    chain._xrd.close()


def test_an_entry_list_of_one_file_names_its_entries_by_their_place_in_the_chain(files, capsys):
    chain = TChain("events")
    for path in files:
        chain.Add(str(path))
    second = ROOT.TEntryList("second", "", "events", str(files[1]))
    second.Enter(2)
    second.Enter(4)
    chain.SetEntryList(second)
    assert chain.GetEntryList() is second
    assert [chain.GetEntryNumber(i) for i in range(3)] == [12, 14, -1]
    assert chain.Draw("x", "", "goff") == 2
    assert list(chain.GetV1()[:2]) == [12.0, 14.0]
    second.Enter(6)  # the list is followed as it is, not as it was
    assert chain.GetEntryNumber(2) == 16


def test_an_entry_list_of_no_tree_is_taken_while_it_is_empty(files, capsys):
    chain = TChain("events")
    for path in files:
        chain.Add(str(path))
    unnamed = ROOT.TEntryList("unnamed", "")
    chain.SetEntryList(unnamed)  # empty, it is of any chain, and lists nothing of it
    assert chain.GetEntryList() is unnamed and chain.GetEntryNumber(0) == -1
    assert capsys.readouterr().err == ""
    unnamed.Enter(2)
    chain.SetEntryList(unnamed)
    assert "No list found for the trees in this chain" in capsys.readouterr().err
    assert chain.GetEntryList() is None and chain.GetEntryNumber(0) == 0


def test_a_selection_over_a_chain_is_a_list_per_file_even_where_nothing_passes(files, capsys):
    chain = TChain("events")
    for path in files:
        chain.Add(str(path))
    assert chain.Draw(">>picked", "x>=8 && x<11", "entrylist") == 3
    picked = ROOT.gDirectory.Get("picked")
    assert [(sub.GetFileName(), list(sub)) for sub in picked.GetLists()] == [
        (str(Path(files[0]).resolve()), [8, 9]), (str(Path(files[1]).resolve()), [0]),
        (str(Path(files[2]).resolve()), []),
    ]  # fmt: skip
    chain.SetEntryList(picked)
    assert [chain.GetEntryNumber(i) for i in range(4)] == [8, 9, 10, -1]
    assert chain.Draw(">>again", "x>8", "entrylist") == 2
    assert [list(sub) for sub in ROOT.gDirectory.Get("again").GetLists()] == [[9], [0], []]
    picked.Print("all")
    names = [str(Path(path).resolve()) for path in files]
    assert capsys.readouterr().out.split("\n")[:-1] == [
        f"events {names[0]} 2", "8", "9", f"events {names[1]} 1", "0", f"events {names[2]} 0",
    ]  # fmt: skip


def test_a_variable_in_a_file_s_name_is_kept_in_the_chain_and_looked_up_to_open_it(
    files, monkeypatch
):
    monkeypatch.setenv("RUNS", str(Path(files[0]).parent))
    chain = TChain("events")
    assert chain.Add("$RUNS/run0.root") == 1
    assert chain.Add("$RUNS/run[12].root") == 2
    assert [each.GetTitle() for each in chain.GetListOfFiles()] == [
        "$RUNS/run0.root", "$RUNS/run1.root", "$RUNS/run2.root",
    ]  # fmt: skip
    assert chain.GetEntries() == 3 * PER_FILE
    chain.GetEntry(PER_FILE)
    assert chain.GetCurrentFile().GetName() == str(files[1])
    assert ROOT.TFile("$RUNS/run2.root").GetName() == str(files[2])


def test_an_entry_list_keeps_a_url_as_it_is():
    assert file_name("root://host//store/a.root") == "root://host//store/a.root"
