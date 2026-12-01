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
