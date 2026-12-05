"""``TTreeCache`` and ``TTreePerfStats``: what a loop over a tree's entries really costs.

The cache is the difference between reading a basket at a time and reading a cluster of
them: with it on, the baskets of every cached branch for the cluster being read are fetched
in one call to the file, and the reads after it come out of memory. These tests hold the
cache to that - the same values, fewer reads - and to ROOT's own answers for the calls a
script makes: ``SetCacheSize``, ``AddBranchToCache``, ``DropBranchFromCache``,
``SetCacheEntryRange``, ``SetCacheLearnEntries`` and ``StopCacheLearningPhase`` on the tree,
and the cache's and the performance statistic's methods on the objects themselves.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import ClassVar

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pycint.runtime import Cell
from xrdroot.pycint.runtime.root import DECLARED
from xrdroot.pyroot.trees import TTreeCache, TTreePerfStats
from xrdroot.pyroot.trees.cache import (
    _CachedSource,
    _Plan,
    _rate,
    counted,
    matches,
    prefetchable,
    reads_of,
    trees_of,
)


@pytest.fixture
def fresh_dir(tmp_path):
    yield from fresh(tmp_path)


def _written(entries: int = 300, flush: int = 50, name: str = "events.root") -> str:
    """A file of one tree, ``x`` counting up and ``y`` twice it, a cluster every ``flush``."""
    out = ROOT.TFile(name, "RECREATE")
    tree = ROOT.TTree("events", "numbers")
    x, y = np.zeros(1), np.zeros(1)
    tree.Branch("x", x, "x/D")
    tree.Branch("y", y, "y/D")
    tree.SetAutoFlush(flush)
    for i in range(entries):
        x[0], y[0] = i, 2 * i
        tree.Fill()
    tree.Write()
    out.Close()
    return name


def _sums(tree) -> float:
    """Every entry read in turn and both branches touched, as a script's loop does."""
    total = 0.0
    for entry in range(tree.GetEntries()):
        tree.GetEntry(entry)
        total += tree.x + tree.y
    return total


def test_the_cache_brings_a_cluster_home_in_one_read_and_the_values_are_the_same(fresh_dir):
    path = _written()
    plain = ROOT.TFile(path)
    tree = plain.Get("events")
    stats = TTreePerfStats("ioperf", tree)
    total = _sums(tree)
    uncached = stats.GetReadCalls()
    plain.Close()

    opened = ROOT.TFile(path)
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    stats = TTreePerfStats("ioperf", tree)
    assert _sums(tree) == total  # the same values, read out of the cache
    cache = opened.GetCacheRead(tree)
    expect(
        (uncached, 12),  # six clusters of two baskets, read one at a time
        (stats.GetReadCalls(), 6),  # the same six clusters, brought home whole
        (cache.GetEfficiency(), 1.0),
        (cache.GetEfficiencyRel(), 1.0),
        (cache.GetNoCacheReadCalls(), 0),
    )
    opened.Close()


def test_setting_the_cache_to_zero_turns_it_off_and_the_size_is_what_was_set(fresh_dir):
    path = _written()
    opened = ROOT.TFile(path)
    tree = opened.Get("events")
    assert tree.GetCacheSize() == 0  # ROOT's fCacheSize, until a cache is asked for
    assert tree.SetCacheSize(1_000) == 0
    expect(
        (tree.GetCacheSize(), 1_000),
        (bool(opened.GetCacheRead(tree) is not None), True),
        (tree.SetCacheSize(-1), 0),
        (tree.GetCacheSize(), 30_000_000),  # ROOT's own default, asked for with -1
    )
    assert tree.SetCacheSize(0) == 0
    expect((tree.GetCacheSize(), 0), (opened.GetCacheRead(tree), None), (tree._cache, None))
    stats = TTreePerfStats("ioperf", tree)
    _sums(tree)
    expect((stats.GetReadCalls(), 12))  # off is off: a basket a read, as before
    opened.Close()


def test_a_drawn_scanned_or_sliced_column_reads_the_same_with_the_cache_on(fresh_dir):
    path = _written()
    plain = ROOT.TFile(path)
    tree = plain.Get("events")
    before = (tree.Draw("y", "", "goff"), tree.GetV1().tolist(), tree.GetEntries("y > 100"))
    plain.Close()

    opened = ROOT.TFile(path)
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    after = (tree.Draw("y", "", "goff"), tree.GetV1().tolist(), tree.GetEntries("y > 100"))
    expect((after, before), (len(after[1]), 300))
    opened.Close()


def test_the_cache_lists_the_branches_it_was_given_by_name_and_by_wildcard(fresh_dir, capsys):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    cache = opened.GetCacheRead(tree)
    expect(
        ([branch.GetName() for branch in cache.GetCachedBranches()], ["x", "y"]),
        (tree.DropBranchFromCache("y"), 0),
        ([branch.GetName() for branch in cache.GetCachedBranches()], ["x"]),
        (tree.AddBranchToCache("y*"), 0),
        ([branch.GetName() for branch in cache.GetCachedBranches()], ["x", "y"]),
        (tree.AddBranchToCache("*", True), 0),  # every branch, and the subbranches under them
        ([branch.GetName() for branch in cache.GetCachedBranches()], ["x", "y"]),
        (tree.AddBranchToCache("nothing"), -1),  # ROOT's answer for a name no branch has
        (tree.DropBranchFromCache("nothing"), -1),
    )
    told = capsys.readouterr().err
    expect(
        ("Error in <TTreeCache::AddBranch>: unknown branch -> nothing" in told, True),
        ("Error in <TTreeCache::DropBranch>: unknown branch -> nothing" in told, True),
    )
    opened.Close()


def test_a_split_object_is_cached_member_by_member_when_its_subbranches_are_asked_for(
    fresh_dir, monkeypatch
):
    class Vector3:
        _cxx_layout_ = ("Vector3", (), (("fX", "Double_t", "", ()), ("fY", "Double_t", "", ()),
                                        ("fZ", "Double_t", "", ())))  # fmt: skip

        def __init__(self):
            self.fX = self.fY = self.fZ = 0.0

    monkeypatch.setitem(DECLARED, "Vector3", Vector3)
    held = Cell(Vector3())
    out = ROOT.TFile("split.root", "RECREATE")
    tree = ROOT.TTree("T", "")
    tree.Branch("v3", held, 32000, 1)
    tree.SetAutoFlush(25)
    for i in range(100):
        held.value.fX, held.value.fY, held.value.fZ = i, 2 * i, 3 * i
        tree.Fill()
    tree.Write()
    out.Close()

    opened = ROOT.TFile("split.root")
    back = opened.Get("T")
    cache = TTreeCache(back, 1_000_000)
    expect(([branch.GetName() for branch in cache.GetCachedBranches()], ["v3"]))
    assert back.DropBranchFromCache("*") == 0
    expect(([branch.GetName() for branch in cache.GetCachedBranches()], []))
    assert back.AddBranchToCache("v3", True) == 0  # the object and its three members
    expect(
        ([branch.GetName() for branch in cache.GetCachedBranches()], ["v3", "fX", "fY", "fZ"]),
        (cache._columns, ["v3", "fX", "fY", "fZ"]),
    )
    stats = TTreePerfStats("ioperf", back)
    total = 0.0
    for entry in range(back.GetEntries()):
        back.GetEntry(entry)
        total += back.GetLeaf("fX").GetValue()
    expect((total, 4950.0), (stats.GetReadCalls() < 20, True))
    opened.Close()


def test_the_entry_range_keeps_the_cache_to_the_entries_it_was_given(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    assert tree.SetCacheEntryRange(100, 149) == 0
    cache = opened.GetCacheRead(tree)
    expect((cache.GetEntryMin(), 100), (cache.GetEntryMax(), 149))
    stats = TTreePerfStats("ioperf", tree)
    _sums(tree)
    # the cluster of entries 100-149 is the one the cache holds: the rest are read through
    expect((cache._prefetched, 2), (cache._miss > 0, True), (stats.GetReadCalls() > 2, True))
    opened.Close()


def test_the_learning_phase_stops_by_itself_and_when_a_script_stops_it(fresh_dir):
    TTreeCache.SetLearnEntries(100)  # the static every cache reads, back to ROOT's default
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    cache = opened.GetCacheRead(tree)
    expect((cache.IsLearning(), True), (TTreeCache.GetLearnEntries(), 100))
    tree.SetCacheLearnEntries(2)
    expect((TTreeCache.GetLearnEntries(), 2), (cache.GetLearnEntries(), 2))
    tree.SetCacheLearnEntries(0)  # ROOT keeps at least one entry
    expect((TTreeCache.GetLearnEntries(), 1))
    _sums(tree)
    expect((cache.IsLearning(), False))  # an entry past the ones watched stopped it
    assert cache.StopLearningPhase() is None
    expect((cache.IsLearning(), False))
    assert tree.StopCacheLearningPhase() == 0
    cache.StartLearningPhase()
    expect((cache.IsLearning(), True))
    opened.Close()


def test_stopping_the_learning_phase_keeps_prefetching_the_branches_read(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    tree.SetCacheLearnEntries(1)  # one entry of watching, and no more
    cache = opened.GetCacheRead(tree)
    tree.GetEntry(0)
    assert tree.x == 0.0  # x read, y never: the cluster x is in brought both home
    tree.GetEntry(1)  # the entry past the one watched ends the learning phase
    expect((cache.IsLearning(), False), (len(cache._prefetch), 1))
    cache.StopLearningPhase()  # what was watched is x alone: a cluster brings x home only
    expect((bool(cache.FillBuffer()), False), (len(cache._prefetch), 1))
    TTreeCache.SetLearnEntries(100)
    opened.Close()


def test_filling_the_buffer_brings_the_cluster_home_before_it_is_asked_for(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    cache = opened.GetCacheRead(tree)
    expect((bool(cache.FillBuffer()), True))  # entry 0's cluster, fetched whole
    expect((bool(cache.FillBuffer()), False))  # and nothing left to fetch for it
    opened.Close()


def test_a_buffer_too_small_for_a_cluster_reads_one_basket_at_a_time(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(120)  # less than a cluster of two baskets is
    cache = opened.GetCacheRead(tree)
    expect((cache.GetBufferSize(), 120), (cache.SetBufferSize(64), 1), (cache.SetBufferSize(64), 0))
    expect((cache.SetBufferSize(0), -1))
    stats = TTreePerfStats("ioperf", tree)
    _sums(tree)
    expect((stats.GetReadCalls(), 12), (cache.GetEfficiency(), 0.0))
    opened.Close()


def test_a_tree_being_filled_has_no_file_for_a_cache_to_read(fresh_dir):
    tree = ROOT.TTree("t", "")
    x = np.zeros(1)
    tree.Branch("x", x, "x/D")
    tree.Fill()
    expect(
        (tree.SetCacheSize(10), 0),
        (tree.GetCacheSize(), 10),
        (tree.AddBranchToCache("x"), 0),
        (tree.DropBranchFromCache("x"), -1),
        (tree.SetCacheEntryRange(0, 1), -1),
        (tree.StopCacheLearningPhase(), -1),
        (trees_of(tree), []),
    )
    assert tree.SetCacheSize(0) == 0 and tree.GetCacheSize() == 0


def test_a_cache_made_by_hand_is_told_to_the_file_and_answers_for_its_tree(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    cache = TTreeCache(tree, 500_000)
    expect(
        (bool(opened.GetCacheRead(tree) is cache), True),
        (cache.GetTree() is tree, True),
        (cache.GetFile() is opened, True),
        (cache.GetBufferSize(), 500_000),
        (tree.GetCacheSize(), 500_000),
    )
    cache.UpdateBranches(tree)  # the same tree again: nothing to do
    other = ROOT.TFile(_written(name="other.root")).Get("events")
    cache.UpdateBranches(other)
    expect((cache.GetTree() is other, True), (len(cache._installed), 2))
    opened.Close()


def test_the_cache_and_its_branches_are_printed_as_root_prints_them(fresh_dir, capsys):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    tree.SetCacheLearnEntries(1)  # what the line about the learning phase prints
    cache = opened.GetCacheRead(tree)
    _sums(tree)
    cache.Print()
    printed = capsys.readouterr().out
    expect(
        ("******TreeCache statistics for tree: events in file: events.root ******" in printed,
         True),
        ("Number of branches in the cache ...: 2" in printed, True),
        ("Cache Efficiency ..................: 1.000000" in printed, True),
        ("Learn entries......................: 1" in printed, True),
        ("Cached branches" in printed, False),
    )
    cache.Print("cachedbranches")
    printed = capsys.readouterr().out
    expect(
        ("Cached branches....................:" in printed, True),
        ("Branch name........................: x" in printed, True),
        ("Branch name........................: y" in printed, True),
    )
    empty = TTreeCache()
    empty.Print()
    expect(("no tree set" in capsys.readouterr().out, True))
    opened.Close()


def test_a_performance_statistic_prints_and_saves_the_reads_it_saw(fresh_dir, capsys):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    stats = TTreePerfStats("ioperf", tree)
    expect((stats.GetTree() is tree, True), (stats.GetName(), "ioperf"))
    _sums(tree)
    stats.Print()
    printed = capsys.readouterr().out
    expect(
        ("TreeCache = 1 MBytes" in printed, True),
        ("N leaves  = 2" in printed, True),
        ("ReadCalls = 6" in printed, True),
        ("ReadTotal = " in printed, True),
        ("ReadCP    = " in printed, True),
        (stats.GetBytesRead() > 0, True),
        (stats.GetBytesReadExtra(), 0),
        (stats.GetNleaves(), 2),
        (stats.GetTreeCacheSize(), 1_000_000),
        (stats.GetDiskTime(), 0.0),
        (stats.GetRealTime() >= 0.0, True),
        (stats.GetCpuTime() >= 0.0, True),
        (stats.GetReadaheadSize(), ROOT.TFile.GetReadaheadSize()),
    )
    stats.SaveAs("ioperf.root")
    saved = capsys.readouterr().err
    expect(("Info in <TTreePerfStats::SaveAs>: ROOT file ioperf.root has been created" in saved,
            True))
    back = ROOT.TFile("ioperf.root").Get("ioperf")
    expect((back.GetN(), 6))  # one point a read
    opened.Close()


def test_a_performance_statistic_without_a_tree_counts_nothing(fresh_dir, capsys):
    stats = TTreePerfStats("lonely")
    stats.Print()
    printed = capsys.readouterr().out
    expect(
        (stats.GetReadCalls(), 0),
        (stats.GetBytesRead(), 0),
        (stats.GetNleaves(), 0),
        (stats.GetTreeCacheSize(), 0),
        ("ReadCalls = 0" in printed, True),
        (stats._compress(), 1.0),
        (stats.GetTree(), None),
    )
    stats.Finish()


def test_a_chain_caches_both_files_it_reads_from(fresh_dir):
    made = []
    for number in range(2):
        out = ROOT.TFile(f"run{number}.root", "RECREATE")
        tree = ROOT.TTree("events", "")
        x = np.zeros(1)
        tree.Branch("x", x, "x/D")
        tree.SetAutoFlush(50)
        for i in range(100):
            x[0] = number * 100 + i
            tree.Fill()
        tree.Write()
        out.Close()
        made.append(f"run{number}.root")
    chain = ROOT.TChain("events")
    for path in made:
        chain.Add(path)
    assert chain.GetEntries() == 200
    assert chain.SetCacheSize(1_000_000) == 0
    expect((chain.AddBranchToCache("*"), 0), (chain.GetCacheSize(), 1_000_000))
    stats = TTreePerfStats("ioperf", chain)
    total = 0.0
    for entry in range(chain.GetEntries()):
        chain.GetEntry(entry)
        total += chain.x
    expect((total, 19900.0), (stats.GetReadCalls(), 4))  # two clusters a file, one read each
    chain.SetCacheSize(0)
    chain._backing().close()  # every file the chain opened itself
    chain._destruct()


def test_a_translated_cpp_macro_reads_a_tree_through_a_cache(fresh_dir, capsys):
    _written()
    with open("caching.C", "w") as macro:
        macro.write(
            "void caching()\n"
            "{\n"
            '   TFile *f = TFile::Open("events.root");\n'
            '   TTree *t = (TTree *)f->Get("events");\n'
            "   t->SetCacheSize(1000000);\n"
            '   t->AddBranchToCache("*");\n'
            "   t->SetCacheEntryRange(0, t->GetEntries() - 1);\n"
            "   t->SetCacheLearnEntries(5);\n"
            "   TTreeCache *cache = (TTreeCache *)f->GetCacheRead(t);\n"
            "   cache->StopLearningPhase();\n"
            '   printf("%d %d %d\\n", cache->GetCachedBranches()->GetEntries(),\n'
            "          cache->IsLearning(), cache->GetBufferSize());\n"
            "   cache->SetEntryRange(0, t->GetEntries() - 1);\n"
            "   cache->FillBuffer();\n"
            "   cache->Print();\n"
            '   TTreePerfStats *ps = new TTreePerfStats("ioperf", t);\n'
            "   double x = 0;\n"
            '   t->SetBranchAddress("x", &x);\n'
            "   double total = 0;\n"
            "   for (int i = 0; i < t->GetEntries(); ++i) { t->GetEntry(i); total += x; }\n"
            '   printf("%d %g\\n", ps->GetReadCalls(), total);\n'
            '   ps->SaveAs("macroperf.root");\n'
            '   printf("%d\\n", TTreeCache::GetLearnEntries());\n'
            "}\n"
        )
    ROOT.gROOT.Macro("caching.C")
    printed = capsys.readouterr().out
    expect(
        ("2 0 1000000" in printed, True),  # two branches cached, learning stopped
        # FillBuffer brought the first cluster home before the statistic was made, so
        # the six clusters of the loop cost the five reads it counted.
        ("5 44850" in printed, True),  # five reads, and the sum of 0..299
        (printed.rstrip().endswith("5"), True),  # TTreeCache::GetLearnEntries, as told
    )
    saved = ROOT.TFile("macroperf.root").Get("ioperf")
    expect((saved.GetN(), 5))  # one point for each read the statistic saw


def test_a_cache_and_a_statistic_stand_in_the_namespace_by_root_s_own_names():
    expect(
        (ROOT.TTreeCache is TTreeCache, True),
        (ROOT.TTreePerfStats is TTreePerfStats, True),
        (TTreeCache().ClassName(), "TTreeCache"),
        (TTreePerfStats("x").ClassName(), "TTreePerfStats"),
        (TTreeCache().InheritsFrom("TTreeCache"), True),
    )


def test_a_cache_disabled_reads_straight_from_the_file_again(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)
    cache = opened.GetCacheRead(tree)
    expect((cache.IsEnabled(), True))
    cache.Disable()
    expect((cache.IsEnabled(), False))
    stats = TTreePerfStats("ioperf", tree)
    _sums(tree)
    expect((stats.GetReadCalls(), 12), (cache.GetEfficiency(), 0.0))
    cache.Enable()
    expect((cache.IsEnabled(), True), (bool(cache.FillBuffer()), True))
    cache.ResetCache()
    expect((cache._blocks, {}))
    opened.Close()


def test_a_branch_whose_baskets_are_in_another_file_or_none_is_not_cached(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    backing = tree._backing()
    expect(
        (prefetchable(backing.branches["x"]), True),
        (prefetchable(object()), False),
        (prefetchable(ROOT.gROOT), False),  # something with no record at all
    )
    backing.branches["x"].record.file_name = "elsewhere.root"  # a branch of SetFile's
    expect((prefetchable(backing.branches["x"]), False))
    opened.Close()


def test_a_plan_knows_which_cluster_a_basket_is_in_and_reads_none_of_an_empty_tree(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    backing = tree._backing()
    plan = _Plan(backing, [backing.branches["x"].record])
    expect(
        (plan.cluster(0), (0, 50)),
        (plan.cluster(74), (50, 100)),
        (plan.index_of(backing.branches["x"].record, 218), 0),
        (plan.index_of(backing.branches["x"].record, 1), None),
    )
    empty = ROOT.TFile("empty.root", "RECREATE")
    bare = ROOT.TTree("bare", "")
    blank = np.zeros(1)
    bare.Branch("x", blank, "x/D")
    bare.Write()
    empty.Close()
    read = ROOT.TFile("empty.root").Get("bare")
    nothing = _Plan(read._backing(), [])
    elsewhere = backing.branches["x"].record
    expect(
        (read.GetEntries(), 0),
        (nothing.cluster(0), None),
        (nothing._span_of(elsewhere, int(elsewhere.basket_seek[0]), 0, 1 << 62), None),
    )
    opened.Close()


def test_the_sources_a_branch_reads_through_count_every_read_and_pass_on_the_rest():
    class Given:
        name = "a-file.root"
        companions: ClassVar[list[object]] = []

        def __init__(self):
            self.windows: list[tuple[int, int]] = []

        def read(self, offset: int, size: int) -> bytes:
            return b"x" * size

        def window(self, offset: int, size: int, span: int) -> bytes:
            self.windows.append((offset, size))
            return b"w" * size

    class Branch:
        def __init__(self, source):
            self._source = source

    inner = Given()
    branch = Branch(inner)
    counts = reads_of(branch)
    wrapped = counted(branch, counts)
    expect((branch._source is wrapped, True), (counted(branch, counts) is wrapped, True))
    expect(
        (wrapped.name, "a-file.root"),
        (wrapped.companions, []),
        (wrapped.read(10, 4), b"xxxx"),
        (wrapped.window(0, 2, 16), b"ww"),
        (counts.calls, 1),
        (counts.bytes, 4),
        (inner.windows, [(0, 2)]),
    )
    cached = _CachedSource(TTreeCache(), branch, None, wrapped)
    expect((cached._fetch(0, 3), b"xxx"), (counts.calls, 2))


def test_a_name_matches_a_branch_by_its_own_or_the_tree_s_long_name(fresh_dir):
    class Info:
        def __init__(self, name):
            self.name = name

    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    expect(
        (matches(tree, Info("x"), "x"), True),
        (matches(tree, Info("x"), "events.x"), True),
        (matches(tree, Info("x"), "*"), True),
        (matches(tree, Info("x"), ""), True),
        (matches(tree, Info("x"), "y*"), False),
    )
    expect((_rate(10, 0.0), float("inf")), (_rate(10, 2.0), 5.0))
    opened.Close()


def test_a_cache_with_no_tree_caches_no_branch_and_fetches_nothing():
    cache = TTreeCache()
    expect(
        (cache.AddBranch("*"), -1),  # a cache of no tree has no branch to cache
        (cache.DropBranch("x"), -1),
        (len(list(cache.GetCachedBranches())), 0),
        (cache.FillBuffer(), False),
        (repr(cache), "<TTreeCache over None with 0 branches>"),
    )
    cache._take(SimpleNamespace(name="x"))  # a branch of no tree: its columns are none
    expect((cache._columns, []))


def test_a_cached_branch_caches_the_columns_of_every_leaf_it_has():
    class Leaf:
        def __init__(self, column):
            self.column = column

    class Info:
        def __init__(self, name, *columns):
            self.name, self.leaves = name, [Leaf(column) for column in columns]

        def walk(self):
            return [self]

    class Tree:
        def _layout(self):
            return [Info("point", "x", "y", "x"), Info("elsewhere", "z")]

    cache = TTreeCache()
    cache._tree = Tree()
    cache._infos = ["point"]
    cache._rebuild()
    expect((cache._columns, ["x", "y"]))  # both leaves, once each


def test_a_plan_leaves_alone_the_baskets_it_cannot_place_or_was_not_asked_for(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    backing = tree._backing()
    x, y = backing.branches["x"], backing.branches["y"]
    plan = _Plan(backing, [x.record, y.record])
    seek = int(x.record.basket_seek[0])
    nothing = SimpleNamespace(
        basket_seek=[seek], basket_entry=[], basket_bytes=[10], baskets=[], file_name=""
    )
    half = SimpleNamespace(basket_seek=[seek, seek + 9], basket_entry=[0, 50], file_name="",
                           basket_bytes=[10, 10], baskets=[b"inside", None])  # fmt: skip
    expect(
        (plan.group(x, 1, 0, 1 << 62, None), None),  # where no basket of the branch starts
        (plan._touched(half, 0, 100), [(half, seek + 9, 10)]),  # the one inside is no read
        (plan.group(SimpleNamespace(record=nothing), seek, 0, 1 << 62, None), None),
        # only the branches a read brings home: y's, whose basket is the cluster's other one
        (plan.group(x, seek, 0, 1 << 62, {y.record}),
         [(y.record, int(y.record.basket_seek[0]), int(y.record.basket_bytes[0]))]),
    )
    opened.Close()


def test_a_buffer_that_fills_lets_the_basket_kept_longest_go(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(700)  # two clusters of two baskets, and not a third
    cache = opened.GetCacheRead(tree)
    stats = TTreePerfStats("ioperf", tree)
    total = _sums(tree)
    expect(
        (total, 134550.0),  # x + y over three hundred entries
        (cache._kept <= 700, True),
        (len(cache._order) < 12, True),  # the oldest baskets were dropped to make room
        (cache.prefetch(cache._installed[0][1], 10**6), False),  # no cluster of an entry there
        (cache.GetBytesRead() > 700, True),  # every byte the file was asked for
        (stats.GetReadCalls() >= 6, True),
    )
    opened.Close()


def test_a_wrapper_taken_off_a_branch_by_another_is_left_alone(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    cache = TTreeCache(tree, 1_000_000)
    branch, wrapper = cache._installed[0]
    branch._source = wrapper._inner  # put back by someone else before the cache is done
    cache._uninstall()
    expect((branch._source is wrapper, False), (cache._installed, []))
    opened.Close()


def test_a_cache_needs_a_file_to_read_and_lets_go_of_one_that_closed(fresh_dir):
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    opened.Close()  # the tree has no file now, so there is nothing to cache from
    expect(
        (tree.AddBranchToCache("x"), 0),
        (tree.SetCacheEntryRange(0, 10), -1),
        (tree.StopCacheLearningPhase(), -1),
    )
    opened = ROOT.TFile(_written())
    tree = opened.Get("events")
    tree.SetCacheSize(1_000_000)  # a cache, and the file told of it
    opened.Close()
    expect((tree.SetCacheSize(0), 0), (tree.GetCacheSize(), 0), (tree._cache, None))
