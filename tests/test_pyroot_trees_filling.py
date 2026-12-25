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
from pycxx.std.cells import Cell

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


def test_a_branch_named_by_a_cpp_string_branches_the_address_it_is_given(tmp_path):
    """``tree->Branch(b, &var)`` with ``b`` a ``std::string``: ROOT's ``const char *`` takes it.

    ``for (const auto &b : branchNames) t.Branch(b.c_str(), &var)`` is ROOT's own idiom - the
    C++ layer converts the name - and ``tree/readspeed``'s test does exactly that.
    """
    f = TFile.Open(str(tmp_path / "named.root"), "recreate")
    t = TTree("t", "t")
    var = array("i", [42])
    for name in std.vector["std::string"](["x", "y_brunch"]):
        t.Branch(name, var)
    for _ in range(3):
        t.Fill()
    t.Write()
    f.Close()
    read = TFile.Open(str(tmp_path / "named.root"))
    back = read.Get("t")
    assert [b.GetName() for b in back.GetListOfBranches()] == ["x", "y_brunch"]
    assert back._xrd["y_brunch"].array().tolist() == [42, 42, 42]
    read.Close()


def test_a_branch_made_a_second_time_binds_the_new_address_it_is_given():
    """``Branch(name, &var)`` of a name the tree has: the fill reads the new address.

    A branch's fill address outlives its macro's scope in ROOT - the storage a called
    function's locals take is what the next call's takes, so the branch a second call
    makes reads the new address however it was passed. TMVACrossValidationApplication's
    helper fills its tree from two scopes, and without the binding every entry of the
    second fill read the first scope's dead address over and over.
    """
    t = TTree("t", "t")
    first = Cell(0.0, "float")
    t.Branch("x", first, "x/F")
    for value in (1.0, 2.0):
        first.value = value
        t.Fill()
    second = Cell(0.0, "float")
    t.Branch("x", second, "x/F")
    for value in (30.0, 40.0):
        second.value = value
        t.Fill()
    t.ResetBranchAddresses()
    read = Cell(0.0, "float")
    t.SetBranchAddress("x", read)
    values = []
    for entry in range(int(t.GetEntries())):
        t.GetEntry(entry)
        values.append(read.value)
    assert values == [1.0, 2.0, 30.0, 40.0]
    assert t.Branch("x") is not None  # with no address: the branch already there, as it was


def test_a_branch_handed_a_number_where_an_address_belongs_is_no_branch_at_all():
    """``tree->Branch("i", i)`` with ``i`` an ``int`` is a macro's mistake, and ROOT makes it
    quietly: the call answers nothing, no branch is made, and the entries after it are filled
    into a tree with no leaves - ``roottest/root/tree/entrylist/runchain.C`` writes exactly
    that line. So a number is a number and never the address of something to read.
    """
    t = TTree("t", "t")
    assert t.Branch("i", 7) is None
    for _ in range(3):
        t.Fill()
    assert t.GetEntries() == 3 and not len(t.GetListOfBranches())
    assert t.GetLeaf("i") is None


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


def test_a_leaf_list_leaf_with_no_name_is_warned_about_by_its_number(capsys):
    """ROOT's ``TBranch::TBranch`` warns for every leaf of a leaf list that has no name, and keeps
    the branch - titled by the leaf list the macro wrote - with one leaf per part of that list."""
    t = TTree("T", "test tree")
    hits = np.zeros(1, np.int32)
    branch = t.Branch("nhitshcal", hits, "nhitshcal/I::/F")
    assert capsys.readouterr().err.splitlines() == [
        "Warning in <TBranch::TBranch>: No name was given to the leaf number '1' in the "
        "leaflist of the branch 'nhitshcal'.",
        "Warning in <TBranch::TBranch>: No name was given to the leaf number '2' in the "
        "leaflist of the branch 'nhitshcal'.",
    ]
    assert branch.GetTitle() == "nhitshcal/I::/F"
    # ROOT's unnamed leaves answer an empty name; a slot here has to be reached by one, so the
    # leaves of such a list are named after the part of it they came from.
    leaves = list(branch.GetListOfLeaves())
    assert [leaf.GetName() for leaf in leaves] == ["nhitshcal", "_1", "_2"]
    # ROOT reads the three leaves on past the one number the macro gave it; each leaf here
    # reads that number, so that a fill of such a branch stays inside the memory it was given.
    t.Fill()
    assert t.GetEntries() == 1


def test_a_run_of_colons_in_a_leaf_list_is_one_leaf_per_token_as_root_reads_it(capsys):
    """Three colons make two unnamed leaves, not one: ROOT reads one leaf per token.

    The oracle on ``"n/I:::/F"`` makes a branch of four leaves and warns about the numbers
    1, 2 and 3, so a run must never be collapsed - the count a ``Scan`` prints and the
    bytes a reader finds both come from the tokens the list was written with.
    """
    t = TTree("T", "test tree")
    hits = np.zeros(1, np.int32)
    branch = t.Branch("b", hits, "n/I:::/F")
    assert capsys.readouterr().err.splitlines() == [
        f"Warning in <TBranch::TBranch>: No name was given to the leaf number '{number}' in the "
        "leaflist of the branch 'b'."
        for number in (1, 2, 3)
    ]
    assert [leaf.GetName() for leaf in branch.GetListOfLeaves()] == ["n", "_1", "_2", "_3"]
    t.Fill()
    assert t._store.columns()["b._3"] == [np.float32(0.0)]


def test_a_leaf_list_over_one_number_reads_that_number_for_every_leaf_of_it(capsys):
    """A macro hands ``Branch`` one number's address and ROOT reads the list on past it, into
    memory the macro never gave it; here every leaf of the list reads that one number."""
    t = TTree("T", "test tree")
    one = Cell(np.int32(5))
    branch = t.Branch("b", one, "a/I:c/I")
    capsys.readouterr()
    assert [leaf.GetName() for leaf in branch.GetListOfLeaves()] == ["a", "c"]
    t.Fill()
    assert [list(row) for row in t._store.columns()["b"]] == [[5, 5]]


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


#: What ROOT 6.40 prints for :func:`_bytes_flushed`'s tree before ``Write``: the first flush
#: where its baskets passed a hundred thousand bytes, entry 4788, and the basket sizes
#: ``TTree::OptimizeBaskets`` chose there - the autosaved tree's key counted in the total.
BYTES_FLUSHED = """\
*Entries :    20000 : Total =          563275 bytes  File  Size = 1 *
*Entries :    20000 : Total  Size=     160968 bytes  File Size  = 1 *
*Baskets :        5 : Basket Size=      38912 bytes  Compression= 1.0 *
*Entries :    20000 : Total  Size=      80891 bytes  File Size  = 1 *
*Baskets :        4 : Basket Size=      19456 bytes  Compression= 1.0 *
*Entries :    20000 : Total  Size=     321144 bytes  File Size  = 1 *
*Baskets :        6 : Basket Size=     115200 bytes  Compression= 1.0 *
"""


def test_a_tree_first_flushes_where_its_bytes_pass_the_autoflush_and_resizes_its_baskets(
    tmp_path, capsys
):
    f = TFile(str(tmp_path / "bytes.root"), "RECREATE", "", 0)  # stored: zipped is unpacked
    t = TTree("t", "bytes")
    x, n, v = np.zeros(1), np.zeros(1, np.int32), np.zeros(50, np.float32)
    t.Branch("x", x, "x/D")
    t.Branch("n", n, "n/I")
    t.Branch("v", v, "v[n]/F")
    t.SetAutoFlush(-100000)
    for i in range(20000):
        x[0], n[0] = i, i % 7
        v[: n[0]] = np.arange(n[0]) + i
        t.Fill()
    t.Print()
    assert _counts(capsys.readouterr().out) == _counts(BYTES_FLUSHED)
    t.Write()
    assert t.GetAutoFlush() == 4788
    f.Close()


def test_set_auto_flush_resizes_the_baskets_at_its_first_cluster_as_root_does(tmp_path, capsys):
    f = TFile(str(tmp_path / "every.root"), "RECREATE")
    trees = [TTree(name, "autoflushed") for name in ("t", "never", "off")]
    x, s = np.zeros(1, np.int32), np.zeros(3, np.float32)
    for tree, every in zip(trees, (5, 100, 0), strict=True):
        tree.Branch("x", x, "x/I")
        tree.Branch("s", s, "a/F:b:c")
        tree.SetAutoFlush(every)  # every 5 entries; more than it holds; never
    for i in range(10):
        x[0], s[:] = i, (i, 2 * i, 3 * i)
        for tree in trees:
            tree.Fill()
    trees[0].Print()
    assert _counts(capsys.readouterr().out) == _counts(
        "*Entries :       10 : Total =            1837 bytes  File  Size = 1 *\n"
        "*Entries :       10 : Total  Size=        651 bytes  File Size  = 1 *\n"
        "*Baskets :        2 : Basket Size=        512 bytes  Compression= 1.0 *\n"
        "*Entries :       10 : Total  Size=        867 bytes  File Size  = 1 *\n"
        "*Baskets :        2 : Basket Size=        512 bytes  Compression= 1.0 *\n"
    )
    for tree in trees[1:]:  # never flushed: their baskets keep the size they were made with
        tree.Print()
        assert "Basket Size=      32000 bytes" in capsys.readouterr().out
    f.Close()


def test_optimize_baskets_leaves_a_branch_of_branches_and_caps_a_huge_basket():
    from types import SimpleNamespace

    from xrdroot.wtree import _optimised

    holding = SimpleNamespace(tot_bytes=0, basket_size=32000, entry_offset_len=0)
    assert _optimised([(holding, True)], 1000, 10, -30_000_000) == [None]
    huge = SimpleNamespace(tot_bytes=10**9, basket_size=10**6, entry_offset_len=0)
    assert _optimised([(huge, False)], 10**9, 10, -30_000_000) == [25_600_000]


def test_a_split_object_s_members_are_resized_and_the_branch_holding_them_is_not(tmp_path):
    ROOT.gInterpreter.Declare("struct FlushedXY { float x; float y; };")
    path = str(tmp_path / "split.root")
    f = TFile(path, "RECREATE")
    t = TTree("t", "split")
    point, v = ROOT.FlushedXY(), std.vector["float"]()
    t.Branch("p", point)
    t.Branch("v", v)
    t.SetAutoFlush(3)
    for i in range(6):
        point.x, point.y = i, -i
        v.clear()
        v.push_back(i)
        t.Fill()
    t.Write()
    f.Close()
    with open_root(path) as opened:
        sizes = {name: branch.record.basket_size for name, branch in opened["t"].branches.items()}
    assert sizes.pop("p") == 32000  # it holds the members, and keeps the size it was made with
    assert set(sizes.values()) == {512}, sizes
