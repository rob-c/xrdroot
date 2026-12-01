"""A tree being filled prints its write-session state: the baskets ROOT would
have flushed, and the one still open.

Every number here is ROOT 6.40's own, printed by a probe with no random
element - the counter takes ``(i * 37) % 500`` each entry - so the same fill
reproduces the same baskets, byte for byte, on any machine.  The totals are
``TBranch::GetTotalSize``: the flushed baskets' objects and keys on file, plus
a live stream of the branch with the open basket riding in it, which
``tools/tutorials``' comparison sees whole.
"""

from __future__ import annotations

import numpy as np

from xrdroot.pyroot.trees import TTree

#: What the probe prints under ROOT 6.40, before the tree is written: the
#: fixed branch has nothing flushed - ``Baskets : 0`` and one basket in memory
#: - while the counted one has flushed 32 baskets and kept the last five
#: entries open.  The compression and the file size are the file's own, which
#: a tree made here cannot promise to match; only the counts and the totals
#: are the session's.
COUNTED = """\
*Br    0 :ntrack    : ntrack/I                                               *
*Entries :     1000 : Total  Size=       4647 bytes  One basket in memory    *
*Baskets :        0 : Basket Size=      32000 bytes  Compression=   1.00     *
*............................................................................*
"""


def test_a_tree_being_filled_prints_the_baskets_root_would_have_flushed(capsys):
    ntrack = np.zeros(1, np.int32)
    stat = np.zeros(500, np.int32)
    t = TTree("t3", "Reconst ntuple")
    t.Branch("ntrack", ntrack, "ntrack/I")
    t.Branch("stat", stat, "stat[ntrack]/I")
    for entry in range(1000):
        count = (entry * 37) % 500
        ntrack[0] = count
        for n in range(count):
            stat[n] = n % 3
        t.Fill()
    for branch in t.GetListOfBranches():
        branch.Print()
    lines = capsys.readouterr().out.splitlines()
    assert lines[:4] == COUNTED.splitlines()
    # The counted branch: 32 baskets flushed, five entries still open, and
    # ROOT's own total for them (996664 on file plus the 9115 it streams to).
    assert "Total  Size=    1005779 bytes" in lines[5]
    assert lines[6].startswith("*Baskets :       32 :")


def test_a_small_tree_being_filled_prints_one_basket_in_memory(capsys):
    ntrack = np.zeros(1, np.int32)
    s = np.zeros(500, np.int32)
    t = TTree("t", "t")
    t.Branch("n", ntrack, "n/I")
    t.Branch("s", s, "s[n]/I")
    for entry in range(10):
        ntrack[0] = 3
        s[:3] = entry
        t.Fill()
    t.Print()
    out = capsys.readouterr().out
    # Nothing reaches a basket's target size, so every branch keeps one basket
    # open.  The oracle prints 655 for the fixed one and 767 for the counted
    # at five entries, 1007 at twenty: the sixteen bytes an entry adds - its
    # twelve of values and four of entry offsets - carry the count to ten.
    assert "Total  Size=        655 bytes  One basket in memory" in out
    assert "Total  Size=        847 bytes  One basket in memory" in out


def test_a_fill_ending_on_a_flush_boundary_prints_no_basket_in_memory(capsys):
    """ROOT closes a basket the moment it is full, so a fill that ends exactly on a
    boundary has flushed everything: the branch's list of baskets holds one null more,
    and no open basket rides in the record.  Every number is the oracle's own for
    this fill, whose branch record the byte-diff harness matches whole."""
    a = np.zeros(1000, np.int32)
    t = TTree("t", "t")
    t.Branch("a", a, "a[1000]/I")
    for _ in range(14):
        t.Fill()
    t.Print()
    lines = capsys.readouterr().out.splitlines()
    assert "*Entries :       14 : Total =           56912 bytes  File  Size =" in lines[2]
    assert "*Entries :       14 : Total  Size=      56623 bytes  File Size  =" in lines[6]
    assert lines[7].startswith("*Baskets :        2 :")
    assert not any("basket in memory" in line for line in lines)


def test_the_live_record_of_a_tree_with_no_branches_is_unknown():
    """With nothing to stream the tree's record cannot be measured, so it is None."""
    from xrdroot.pyroot.trees.live import live_record

    assert live_record("t", "t", [], "t") is None


def _counted_branch():
    """The layout of a counted branch, as from_store builds one, without a store."""
    from xrdroot.pyroot.trees.layout import BranchInfo, LeafInfo

    leaf = LeafInfo("s", "s", "s[n]", "Int_t", "TLeafI", 1, "n", "s", False, False)
    return BranchInfo("s", "s[n]/I", "TBranch", [leaf], 5, 7, 3, 0, 32000, 9)


def test_a_counter_the_store_does_not_know_leaves_the_branch_its_old_counts():
    """A counted leaf whose counter has no slot - a chain or a translated tree can
    hold one - is beyond the live model: the branch keeps the counts it had."""
    from types import SimpleNamespace

    from xrdroot.pyroot.trees.memory import autoflush_in_memory
    from xrdroot.pyroot.trees.store import SCALAR

    branch = _counted_branch()
    store = SimpleNamespace(slots={"s": SimpleNamespace(kind=SCALAR)}, entries=5, basket_sizes={})
    made, live = autoflush_in_memory([branch], "t", store)
    assert made[0] is branch
    assert live is None


def test_a_counter_whose_values_do_not_line_up_leaves_the_branch_its_old_counts():
    """A counter with fewer values than the tree has entries, or values that will
    not line up at all, is beyond the live model too: no column is promised."""
    from types import SimpleNamespace

    import numpy as np

    from xrdroot.pyroot.trees.memory import autoflush_in_memory
    from xrdroot.pyroot.trees.store import COUNTED, SCALAR

    branch = _counted_branch()
    short = SimpleNamespace(
        chunks=[np.zeros(0, np.int64)], itemsize=4, seal=lambda: None, kind=SCALAR
    )
    broken = SimpleNamespace(chunks=[[[1, 2], [3]]], itemsize=4, seal=lambda: None, kind=SCALAR)
    for counter in (short, broken):
        store = SimpleNamespace(
            slots={
                "s": SimpleNamespace(kind=COUNTED, size=1, itemsize=4, seal=lambda: None),
                "n": counter,
            },
            entries=5,
            basket_sizes={},
        )
        made, live = autoflush_in_memory([branch], "t", store)
        assert made[0] is branch
        assert live is None


def test_a_counting_leaf_whose_values_will_not_flatten_keeps_a_maximum_of_nothing():
    """A leaf another branch counts by, whose values will not flatten, keeps a
    maximum of nothing: its own branch still streams, the counted one does not."""
    from types import SimpleNamespace

    from xrdroot.pyroot.trees.layout import BranchInfo, LeafInfo
    from xrdroot.pyroot.trees.memory import autoflush_in_memory
    from xrdroot.pyroot.trees.store import SCALAR

    leaf = SimpleNamespace(
        chunks=[[[1, 2], [3]]], itemsize=4, size=1, seal=lambda: None, kind=SCALAR
    )
    plain = LeafInfo("n", "n", "n", "Int_t", "TLeafI", 1, None, "n", False, False)
    counter = BranchInfo("n", "n/I", "TBranch", [plain], 5, 0, 0, 0, 32000)
    store = SimpleNamespace(slots={"n": leaf}, entries=5, basket_sizes={})
    made, live = autoflush_in_memory([counter, _counted_branch()], "t", store)
    assert made[0].streamed > 0 and live is None


def _clones_fill(path: str, entries: int, basket_size: int) -> None:
    """Fill a tree of three ``TLine`` objects an entry, as ROOT's own
    ``clons.C`` probe fills one, and leave the session open: the print that
    follows says what the fill holds, not what a write would lay down."""
    import xrdroot.pyroot as R

    R.TFile(path, "recreate")
    tree = R.TTree("T", "test clonesarray")
    array = R.TClonesArray("TLine")
    tree.Branch("tcl", array, basket_size, 0)
    array.BypassStreamer()
    for entry in range(entries):
        array.Clear()
        for each in range(3):
            line = array.ConstructedAt(each)
            line.members.update(fX1=entry * 0.01, fY1=0.5, fX2=0.6, fY2=0.7)
        tree.Fill()
    return tree


#: What ROOT 6.40's own run of that probe prints before the tree is written:
#: the whole tree in one basket still open, so nothing on file yet.
OBJECT_OPEN = """\
*Br    0 :tcl       : TClonesArray                                           *
*Entries :       20 : Total  Size=       4656 bytes  One basket in memory    *
*Baskets :        0 : Basket Size=     256000 bytes  Compression=   1.00     *
*............................................................................*
"""


def test_a_branch_of_objects_prints_roots_live_totals(capsys, tmp_path):
    """A tree of whole objects prints the same totals as ROOT before it is written."""
    tree = _clones_fill(str(tmp_path / "clones.root"), 20, 256000)
    tree.Print()
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == (
        "*Entries :       20 : Total =            4985 bytes  File  Size =          0 *"
    )
    for branch in tree.GetListOfBranches():
        branch.Print()
    assert capsys.readouterr().out.splitlines()[:4] == OBJECT_OPEN.splitlines()


def test_a_flushed_branch_of_objects_prints_its_flush_count(capsys, tmp_path):
    """A branch of objects with a basket flushed prints the count and the open
    basket's bytes, as ROOT's fill session holds it: the first flush also
    shrinks the entry-offset table to four bytes an entry (620 for the 155
    entries that basket held)."""
    tree = _clones_fill(str(tmp_path / "clones.root"), 200, 32000)
    tree.Print()
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == (
        "*Entries :      200 : Total =           41244 bytes  File  Size =       2292 *"
    )
    for branch in tree.GetListOfBranches():
        branch.Print()
    out = capsys.readouterr().out.splitlines()
    assert out[1] == (
        "*Entries :      200 : Total  Size=      40915 bytes  File Size  =       2292 *"
    )
    assert out[2].startswith("*Baskets :        1 :")
