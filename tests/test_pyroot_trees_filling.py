"""``TTree::Print`` of a tree still being filled into a file, and of one just written.

ROOT sends each branch's basket out the moment it is full, so before ``Write``
a tree being filled into a file has its full baskets on file and each branch's
last one in memory - which ``TBranch::Streamer`` streams with the branch, so
``Print`` counts it whole. ``Write`` sends the last ones out and marks no
cluster; only ``FlushBaskets`` does. Every number here is ROOT 6.40's own,
printed by the oracle for the same tree filled by a macro; the compressed sizes
are left out, because zlib builds pack the same bytes differently.
"""

from __future__ import annotations

import re
from array import array

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.file import open_root
from xrdroot.pyroot import TFile, TNtuple, TTree, std
from xrdroot.writer import create

#: What ROOT 6.40 prints for :func:`_filled`'s tree, before ``Write`` and after it, less the
#: compressed sizes and the ratios made of them.
PRINTED = """\
*Entries :     3000 : Total =          455715 bytes  File  Size =  *
*Entries :     3000 : Total  Size=      12615 bytes  One basket in memory    *
*Baskets :        0 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=     108801 bytes  File Size  =  *
*Baskets :        3 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=     108790 bytes  File Size  =  *
*Baskets :        3 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=      24623 bytes  One basket in memory    *
*Baskets :        0 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=      25019 bytes  File Size  =  *
*Baskets :        1 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=      36832 bytes  File Size  =  *
*Baskets :        1 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=     138787 bytes  File Size  =  *
*Baskets :        4 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total =          455300 bytes  File  Size =  *
*Entries :     3000 : Total  Size=      12542 bytes  File Size  =  *
*Baskets :        1 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=     108729 bytes  File Size  =  *
*Baskets :        4 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=     108720 bytes  File Size  =  *
*Baskets :        4 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=      24550 bytes  File Size  =  *
*Baskets :        1 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=      24947 bytes  File Size  =  *
*Baskets :        2 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=      36757 bytes  File Size  =  *
*Baskets :        2 : Basket Size=      32000 bytes  Compression=     *
*Entries :     3000 : Total  Size=     138718 bytes  File Size  =  *
*Baskets :        5 : Basket Size=      32000 bytes  Compression=     *
"""

#: A compressed size, or a ratio of one: what a zlib build decides.
PACKED = re.compile(r"(File +Size *= *)\d+|(Compression= *)\d+\.\d+|( compression factor = *)\S+")


def _counts(printed: str) -> list[str]:
    """The lines of ``Print`` that count bytes and baskets, compressed sizes taken out."""
    kept = [line for line in printed.splitlines() if line.startswith(("*Entries", "*Baskets"))]
    return [" ".join(PACKED.sub(lambda m: m.group(1) or m.group(2) or "", each).split())
            for each in kept]  # fmt: skip


def _filled(tree: TTree, entries: int = 3000) -> None:
    """The branches of every kind ROOT counts, filled as ``t2.C`` fills them under ROOT."""
    n = np.zeros(1, np.int32)
    stat, px = np.zeros(20, np.int32), np.zeros(20, np.float32)
    d, name, pos = np.zeros(1), bytearray(20), np.zeros(3, np.float32)
    v = std.vector["float"]()
    tree.Branch("n", n, "n/I")
    tree.Branch("stat", stat, "stat[n]/I")  # counted by a leaf of its own class
    tree.Branch("px", px, "px[n]/F")
    tree.Branch("d", d, "d/D")
    tree.Branch("name", name, "name/C")
    tree.Branch("pos", pos, "x/F:y/F:z/F")
    tree.Branch("v", v)
    for i in range(entries):
        n[0] = i % 17
        v.clear()
        for j in range(n[0]):
            px[j], stat[j] = i * j, i - j
            v.push_back(j * 0.5)
        d[0] = i
        text = f"e{i % 123}".encode()
        name[:] = text + bytes(20 - len(text))
        pos[:] = (i, -i, 2 * i)
        tree.Fill()


def test_a_tree_being_filled_into_a_file_prints_roots_bytes_before_and_after_write(
    tmp_path, capsys
):
    f = TFile.Open(str(tmp_path / "filled.root"), "recreate")
    t = TTree("t", "a tree")
    _filled(t)
    t.Print()
    t.Write()
    t.Print()
    f.Close()
    assert _counts(capsys.readouterr().out) == _counts(PRINTED)


def test_a_tree_written_and_filled_again_counts_what_was_read_back(tmp_path, capsys):
    f = TFile.Open(str(tmp_path / "again.root"), "recreate")
    t = TTree("t", "a tree")
    _filled(t, 10)
    t.Write()
    t.Fill()  # one more since: the writer's figures are no longer the tree's
    branch = t.GetBranch("pos")  # a leaf list, which the tree read back lists by its leaves
    assert t.GetEntries() == 11 and branch.GetTotBytes() > 0
    f.Close()


def test_write_marks_no_cluster_and_an_autoflush_is_the_trees_own(tmp_path):
    path = str(tmp_path / "clusters.root")
    f = TFile(path, "RECREATE")
    plain, flushed = TTree("plain", ""), TTree("flushed", "")
    x = array("i", [0])
    plain.Branch("x", x, "x/I")
    flushed.Branch("x", x, "x/I")
    flushed.SetAutoFlush(4)
    for i in range(10):
        x[0] = i
        plain.Fill()
        flushed.Fill()
    assert (plain.GetAutoFlush(), flushed.GetAutoFlush()) == (-30_000_000, 4)
    flushed.FlushBaskets()  # MarkEventCluster: the autoflush's size, not the range's own
    plain.Write()
    flushed.Write()
    f.Close()
    with open_root(path) as opened:
        assert opened["plain"].clustering.range_ends == ()
        assert opened["plain"].clustering.auto_flush == -30_000_000
        clustering = opened["flushed"].clustering
        assert (clustering.auto_flush, clustering.range_ends, clustering.sizes) == (4, (9,), (4,))
        assert [stop - start for start, stop in clustering.ranges()] == [4, 4, 2]
    read = TFile.Open(path)
    assert read.Get("flushed").GetAutoFlush() == 4
    chain = ROOT.TChain("flushed")
    chain.Add(path)
    assert chain.GetAutoFlush() == -30_000_000  # a chain is many trees, each with its own


def test_a_flush_with_nothing_new_ends_no_second_cluster():
    import io

    buffer = io.BytesIO()
    with create(buffer) as out:
        tree = out.tree("t", {"x": "i"})
        tree.extend({"x": np.arange(3, dtype=np.int32)})
        tree.flush()
        tree.flush()  # FlushBaskets again with nothing filled since: still one cluster
    with open_root(io.BytesIO(buffer.getvalue())) as opened:
        assert opened["t"].clustering.range_ends == (2,)


def test_a_leaf_list_keeps_its_own_spelling_as_its_title(tmp_path):
    path = str(tmp_path / "staff.root")
    f = TFile(path, "RECREATE")
    t = TTree("T", "staff")
    staff = np.zeros(3, np.int32)
    t.Branch("staff", staff, "Category/I:Flag:Age")
    t.Fill()
    t.Write()
    f.Close()
    read = TFile.Open(path)
    assert read.Get("T").GetBranch("staff").GetTitle() == "Category/I:Flag:Age"


def test_only_a_branch_of_several_leaves_is_titled_by_a_leaf_list():
    import io

    with create(io.BytesIO()) as out:
        tree = out.tree("t", {"x": "i"})
        with pytest.raises(ValueError, match="not a branch of several leaves"):
            tree.title_leaves("x", "x/I:y")


def test_a_text_leaf_is_named_by_the_leaf_list_its_branch_was_given(tmp_path):
    path = str(tmp_path / "text.root")
    f = TFile(path, "RECREATE")
    t = TTree("T", "text")
    division = bytearray(4)
    t.Branch("Divisions", division, "Division/C")
    for each in (b"SPS", b"PS"):
        division[:] = each + bytes(4 - len(each))
        t.Fill()
    t.Write()
    f.Close()
    read = TFile.Open(path).Get("T")
    leaves = list(read.GetBranch("Divisions").GetListOfLeaves())
    assert [(leaf.GetName(), leaf.GetTitle()) for leaf in leaves] == [("Division", "Division")]


def test_a_cloned_ntuple_is_an_ntuple_on_file(tmp_path):
    path = str(tmp_path / "ntuple.root")
    f = TFile(path, "RECREATE")
    ntuple = TNtuple("ntuple", "Demo ntuple", "px:py")
    ntuple.Fill(1, 2)
    copied = ntuple.CloneTree(-1, "fast")
    selected = ntuple.CopyTree("px > 0")
    assert (copied.ClassName(), selected.ClassName()) == ("TNtuple", "TNtuple")
    copied.Write("copied")
    f.Close()
    with open_root(path) as opened:
        assert opened.key("copied").classname == "TNtuple"


def test_a_copy_renamed_keeps_its_branches_titles_and_its_baskets_first_name(tmp_path, capsys):
    """ROOT 6.40's numbers for ``CopyTree`` and ``SetName("TF")``: the branches keep their leaf
    lists as titles, and the baskets, made while the copy was still ``T``, keep that name."""
    f = TFile.Open(str(tmp_path / "renamed.root"), "recreate")
    t = TTree("T", "renamed")
    t.SetName("T")  # renamed before it has branches: its baskets take the name it has now
    x, y = np.zeros(1, np.int32), np.zeros(1, np.float32)
    t.Branch("x", x, "x/I")
    t.Branch("y", y, "y/F")
    for i in range(10000):
        x[0], y[0] = i, 0.5 * i
        t.Fill()
    copied = t.CopyTree("x < 9000")
    copied.SetName("TF")
    copied.SetName("TF")  # a second renaming does not change what the baskets were made as
    copied.Write()
    capsys.readouterr()
    copied.Print()
    printed = capsys.readouterr().out
    f.Close()
    assert "*Br    0 :x         : x/I " in printed
    assert _counts(printed) == _counts(
        "*Entries :     9000 : Total =           73573 bytes  File  Size = 1 *\n"
        "*Entries :     9000 : Total  Size=      36611 bytes  File Size  = 1 *\n"
        "*Baskets :        2 : Basket Size=      32000 bytes  Compression= 1.0 *\n"
        "*Entries :     9000 : Total  Size=      36611 bytes  File Size  = 1 *\n"
        "*Baskets :        2 : Basket Size=      32000 bytes  Compression= 1.0 *\n"
    )
    read = TFile.Open(str(tmp_path / "renamed.root")).Get("TF")
    read.SetName("again")  # a tree read from a file has no branches being made
    assert read.GetName() == "again"
