"""A tree's baskets: the size ROOT gives a branch, and the clusters ``SetAutoFlush`` makes.

ROOT closes a basket when the next entry would not fit, keeps at least room for the
basket's own key (``100 + strlen(branch name)``, which is why ``SetBasketSize(100)`` on
``branch`` answers 106), and - with ``SetAutoFlush(n)`` - sends every part-filled basket
out at each ``n``-entry cluster end. ``kOnlyFlushAtCluster`` closes baskets *only* there,
which is ROOT's one-basket-per-cluster mode and the reason ROOT's own test wants 2.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def filled(count: int = 1000, only_at_cluster: bool = False, auto_flush: int = 0) -> tuple:
    """ROOT's own testTTreeCluster fixture: ``count`` doubles into one branch."""
    holder = ROOT.TFile("baskets.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    if only_at_cluster:
        tree.SetBit(ROOT.TTree.kOnlyFlushAtCluster)
    if auto_flush:
        tree.SetAutoFlush(auto_flush)
    data = np.zeros(1)
    branch = tree.Branch("branch", data)
    for entry in range(count):
        data[0] = entry
        tree.Fill()
        if entry == 100:
            branch.SetBasketSize(100)
    holder.Write()
    return holder, branch


def test_a_branchs_basket_keeps_room_for_its_own_key_as_roots_does() -> None:
    holder = ROOT.TFile("size.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    branch = tree.Branch("branch", np.zeros(1))
    expect((branch.GetBasketSize(), 32000))  # fmt: skip
    branch.SetBasketSize(100)
    expect((branch.GetBasketSize(), 106), (branch.GetBasketSize(), 100 + len("branch")))
    branch.SetBasketSize(50000)  # above the room the key needs: kept as given
    expect((branch.GetBasketSize(), 50000))  # fmt: skip
    holder.Write()
    holder.Close()


def test_a_tree_being_read_keeps_the_basket_size_the_file_was_written_with() -> None:
    holder, _ = filled(10)
    holder.Close()
    back = ROOT.TFile("baskets.root")
    read = back.Get("t").GetBranch("branch")
    read.SetBasketSize(100)  # nothing to size: a tree read answers what its file says
    expect((read.GetBasketSize(), 32000))  # fmt: skip
    back.Close()


def test_the_autoflush_closes_a_baskets_worth_at_every_cluster_end() -> None:
    holder, branch = filled(1000, auto_flush=500)
    expect((branch.GetWriteBasket() > 2, True))  # the size rule closes most of them
    holder.Close()


def test_one_basket_per_cluster_closes_nothing_on_size() -> None:
    """ROOT's own numbers: 1000 entries in two 500-entry clusters are 2 baskets of 106 bytes."""
    holder, branch = filled(1000, only_at_cluster=True, auto_flush=500)
    expect((branch.GetWriteBasket(), 2), (branch.GetBasketSize(), 106))
    holder.Close()

    back = ROOT.TFile("baskets.root")
    read = back.Get("t").GetBranch("branch")
    tree_back = back.Get("t")
    expect((read.GetWriteBasket(), 2), (read.GetBasketSize(), 106), (tree_back.GetEntries(), 1000))
    back.Close()


def test_the_autoflush_holds_for_a_column_of_rows_and_a_scalar_alike() -> None:
    """Two columns pick their baskets at their own rate, and the clusters end for both."""
    holder = ROOT.TFile("mixed.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    tree.SetAutoFlush(10)
    wide = tree.Branch("wide", np.zeros(8, dtype=np.float64))
    narrow = tree.Branch("narrow", np.zeros(1))
    for entry in range(30):
        wide.SetAddress(np.full(8, float(entry)))
        narrow.SetAddress(np.array([float(entry)]))
        tree.Fill()
    tree.FlushBaskets()
    holder.Write()
    expect((wide.GetWriteBasket() >= 3, True), (narrow.GetWriteBasket() >= 3, True))
    holder.Close()


def test_a_tree_being_read_is_told_nothing_of_a_writers_clusters() -> None:
    """A tree read from a file has no writer to tell, and the calls answer quietly."""
    holder, _ = filled(10, auto_flush=5)
    holder.Close()
    back = ROOT.TFile("baskets.root")
    read = back.Get("t")
    read.SetAutoFlush(500)  # nothing to set: the file's layout is the answer
    read.SetBit(ROOT.TTree.kOnlyFlushAtCluster)  # and this asks the same nothing
    read.SetBit(ROOT.TTree.kCircular)  # a bit that is not the writer's
    expect((read.TestBit(ROOT.TTree.kOnlyFlushAtCluster), True))
    read.SetBit(ROOT.TTree.kOnlyFlushAtCluster, False)
    back.Close()


def test_the_autoflush_of_zero_leaves_the_basket_size_to_decide() -> None:
    holder = ROOT.TFile("zero.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    tree.SetAutoFlush(0)  # ROOT's own choice: the baskets' size alone
    branch = tree.Branch("branch", np.zeros(1))
    for _ in range(20):
        tree.Fill()
    holder.Write()
    expect((branch.GetWriteBasket(), 1))  # fmt: skip
    holder.Close()


def test_a_tstring_names_a_branch_as_the_characters_it_holds() -> None:
    """ROOT's C++ layer converts a ``TString`` to ``const char*``, so a branch named with one is
    named by its text - ``tree->Branch(lname, &var, lname)`` with a ``TString`` is ROOT's own idiom
    in ``roottest/root/tree/cache/runmultiTree.C``."""
    import ctypes

    import xrdroot.pyroot as ROOT

    tree = ROOT.TTree("tstring", "")
    value = ctypes.c_int()
    tree.Branch(ROOT.TString("v"), value, ROOT.TString("v/I"))
    assert [branch.GetName() for branch in tree.GetListOfBranches()] == ["v"]


def test_a_branch_has_the_basket_it_was_asked_for_and_then_the_one_the_tree_gives_it() -> None:
    """ROOT 6.40's own numbers: the sizes ``Branch`` was given, never under a hundred, and -
    the tree flushing itself after twenty thousand bytes, 464 entries in - those
    ``TTree::OptimizeBaskets`` gives each branch, with the baskets they come to."""
    holder = ROOT.TFile("sizes.root", "RECREATE")
    holder.SetCompressionLevel(0)
    tree = ROOT.TTree("t", "t")
    tree.SetAutoFlush(-20000)
    x, k, v = np.ones(1), np.zeros(1, dtype="i4"), np.zeros(9, dtype="f4")
    made = [
        tree.Branch("x", x, "x/D", 1000), tree.Branch("y", x, 1500), tree.Branch("k", k, "k/I", 50),
        tree.Branch("v", v, "v[k]/F", 2000), tree.Branch("z", x, "z/D"),
    ]  # fmt: skip
    assert [branch.GetBasketSize() for branch in made] == [1000, 1500, 100, 2000, 32000]
    for at in range(3000):
        k[0] = at % 9
        tree.Fill()
    tree.Write()
    assert [branch.GetBasketSize() for branch in made] == [1024, 1536, 512, 7168, 21504]
    baskets = [branch.GetWriteBasket() for branch in tree.GetListOfBranches()]
    assert baskets == [26, 20, 85, 17, 7]
    # the saves are worked out from what had gone out before the flush: 300000000 / 21551 / 464
    assert (tree.GetAutoFlush(), tree.GetAutoSave()) == (464, 13920)
    holder.Close()


def test_a_tree_told_how_often_to_save_itself_saves_at_the_end_of_whole_clusters() -> None:
    """``TTree::Fill`` makes what ``SetAutoSave`` was given whole clusters of the first."""
    holder = ROOT.TFile("saves.root", "RECREATE")
    for given, kept in ((1250, 1000), (0, 0), (-10**9, 500 * (10**9 // 4065 // 500))):
        tree = ROOT.TTree("t", "t")
        tree.SetAutoFlush(500)
        tree.SetAutoSave(given)
        assert tree.GetAutoSave() == given
        x = np.zeros(1)
        tree.Branch("x", x, "x/D")
        for _ in range(1200):
            tree.Fill()
        tree.Write()
        assert tree.GetAutoSave() == kept
    holder.Close()


def test_a_tree_told_to_flush_at_nothing_says_so() -> None:
    holder = ROOT.TFile("never.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    tree.SetAutoFlush(0)
    x = np.zeros(1)
    tree.Branch("x", x, "x/D")
    tree.Fill()
    tree.Write()
    assert tree.GetAutoFlush() == 0
    holder.Close()


def test_a_tree_says_what_its_baskets_on_file_take_packed_and_unpacked() -> None:
    """ROOT 6.40's numbers, part way through the fill and at its end. The compressed ones are
    its zlib's, so what they are held to here is that they are the smaller."""
    holder = ROOT.TFile("bytes.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    x, n = np.zeros(1), np.zeros(4, dtype="i4")
    n[0] = 1
    tree.Branch("x", x, "x/D", 3000)
    tree.Branch("n", n, "n[4]/I")
    for at in range(12000):
        x[0] = at % 100
        if at == 7000:
            assert tree.GetTotBytes() == 152822
        tree.Fill()
    assert tree.GetTotBytes() == 287686
    tree.Write()
    assert tree.GetTotBytes() == 290600
    assert 0 < tree.GetZipBytes() < 20000
    holder.Close()


def test_a_read_branch_gives_back_the_basket_it_reads_and_the_list_of_them() -> None:
    """``TBranch::GetBasket`` and ``GetListOfBaskets``: what ROOT's own basket tests ask.

    A basket past the ones the file holds is no basket, one the read brought holds the
    entries ROOT's does, and a branch's list has a place for every basket it may have and a
    basket only where a read has one.
    """
    holder, _ = filled(10)
    holder.Close()
    back = ROOT.TFile("baskets.root")
    branch = back.Get("t").GetBranch("branch")
    basket = branch.GetBasket(0)
    assert basket.GetNevBuf() == 10 and basket.GetBranch() is not None
    assert basket.GetEntryOffset() is None  # ten doubles of one size: no table of places
    assert basket.GetLast() > 0 and basket.GetBufferSize() == basket.GetLast()
    assert basket.IsZombie() is False
    assert branch.GetBasket(99) is None
    branches = branch.GetListOfBaskets()
    assert (len(branches), branches.At(0) is not None, branches.At(99)) == (1, True, None)
    back.Close()


def test_a_basket_of_entries_of_different_lengths_says_where_each_begins() -> None:
    """``GetEntryOffset``: the table a variable-length branch's basket carries."""
    holder = ROOT.TFile("rows.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    count, values = np.zeros(1, "i"), np.zeros(3, "i")
    tree.Branch("n", count, "n/I")
    tree.Branch("x", values, "x[n]/I")
    for entry in range(3):
        count[0] = entry
        tree.Fill()
    holder.Write()
    holder.Close()
    back = ROOT.TFile("rows.root")
    basket = back.Get("t").GetBranch("x").GetBasket(0)
    offsets = basket.GetEntryOffset()
    # The entry with no values begins where the one before does, and the next begins four
    # bytes on - one Int_t - which is where ROOT's own table puts them.
    assert offsets is not None and int(offsets[1]) == int(offsets[0])
    assert int(offsets[2]) - int(offsets[1]) == 4
    assert basket.GetNevBufSize() > 0
    back.Close()


def _in_memory_nevbufs(branch) -> list[int]:
    """Entry counts of the baskets currently held in memory for ``branch``."""
    return [basket.GetNevBuf() for basket in branch.GetListOfBaskets() if basket]


def test_the_baskets_a_read_leaves_in_memory_are_what_max_virtual_size_says() -> None:
    """``SetMaxVirtualSize`` and ``SetClusterPrefetch``: which baskets a read keeps."""
    holder = ROOT.TFile("kept.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    data = np.zeros(1)
    tree.Branch("x", data, "x/D")
    for entry in range(30):
        data[0] = entry
        tree.Fill()
        if entry % 10 == 9:
            tree.FlushBaskets()  # a cluster end at every tenth entry
    holder.Write()
    holder.Close()
    back = ROOT.TFile("kept.root")
    read = back.Get("t")
    branch = read.GetBranch("x")
    read.SetClusterPrefetch(False)
    read.SetMaxVirtualSize(0)
    branch.GetEntry(0)
    assert _in_memory_nevbufs(branch) == [10]
    read.SetClusterPrefetch(True)
    branch.GetEntry(15)  # the cluster being read is brought in whole and the first let go
    assert _in_memory_nevbufs(branch) == [10]
    read.SetMaxVirtualSize(-1)
    branch.GetEntry(25)  # the cluster before kept as well
    assert len(_in_memory_nevbufs(branch)) == 2
    read.SetMaxVirtualSize(0)
    read.SetClusterPrefetch(False)
    branch.GetEntry(25)  # prefetching off, only the basket read is kept
    assert _in_memory_nevbufs(branch) == [10]
    assert (read.GetMaxVirtualSize(), read.GetTotBytes() > 0) == (0, True)
    back.Close()


def test_a_tree_being_filled_answers_no_basket_and_names_its_totals() -> None:
    holder = ROOT.TFile("filling.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    branch = tree.Branch("x", np.zeros(1), "x/D")
    tree.Fill()
    # ROOT answers the basket being filled, which this reader keeps in a file in memory.
    assert branch.GetBasket(0).GetNevBuf() == 1
    assert branch.GetBasket(7) is None  # a basket the branch does not have
    assert (tree.GetTotBytes(), tree.GetZipBytes() >= 0) == (0, True)
    holder.Write()
    holder.Close()
