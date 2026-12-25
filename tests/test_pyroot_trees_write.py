"""``TTree::Branch`` and ``Fill``: a tree filled through addresses, as ``tree1.C`` fills one.

Every test fills a tree the way ROOT's tutorials do - bind an address to a
branch, change what is at the address, ``Fill`` - and reads the file back
with :func:`xrdroot.open_root`, so what is checked is what was written.
"""

from __future__ import annotations

import array
import ctypes

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import TNtuple, TNtupleD, TTree, hooks


class Cell:
    """What the macro translator makes of ``Float_t x;``: a value to read and set."""

    def __init__(self, value, dtype=None):
        self.value = value
        if dtype is not None:
            self.dtype = dtype


def _plain(values):
    """A column as plain lists, whatever it was read back as."""
    return values.tolist() if hasattr(values, "tolist") else list(values)


def _written(tmp_path, tree, name="t"):
    path = tmp_path / "out.root"
    with xrdroot.create(str(path)) as f:
        tree.SetDirectory(f)
        assert tree.Write() > 0
    with xrdroot.open_root(str(path)) as f:
        return f[name].arrays()


def test_every_kind_of_address_is_read_at_the_moment_fill_is_called(tmp_path):
    px, py, ev = ctypes.c_float(), np.zeros(1, "f"), array.array("i", [0])
    n, arr, vec, text = np.zeros(1, "i"), np.zeros(4, "d"), std.vector["float"](), std.string()
    label, cell = bytearray(16), Cell(0.0)
    t = TTree("t", "a simple tree")
    for name, where, leaflist in [
        ("px", px, "px/F"),
        ("py", py, "py/F"),
        ("ev", ev, "ev/I"),
        ("n", n, "n/I"),
        ("arr", arr, "arr[n]/D"),
        ("label", label, "label/C"),
        ("w", cell, "w/D"),
    ]:
        t.Branch(name, where, leaflist)
    t.Branch("vec", vec)
    t.Branch("text", text)
    for i in range(6):
        px.value, py[0], ev[0], n[0], cell.value = i * 1.5, -i, i, i % 3, i / 4
        arr[: i % 3] = np.arange(i % 3) + i
        vec.assign(range(i % 2 + 1))
        text.assign(f"e{i}")
        label[:3] = f"l{i}\0".encode()[:3]
        assert t.Fill() > 0
    assert (t.GetEntries(), len(t), bool(TTree("empty", ""))) == (6, 6, True)
    got = _written(tmp_path, t)
    assert {name: _plain(values) for name, values in got.items()} == {
        "px": [0, 1.5, 3, 4.5, 6, 7.5],
        "py": [0, -1, -2, -3, -4, -5],
        "ev": [0, 1, 2, 3, 4, 5],
        "n": [0, 1, 2, 0, 1, 2],
        "arr": [[], [1], [2, 3], [], [4], [5, 6]],
        "vec": [[0], [0, 1]] * 3,
        "label": ["l0", "l1", "l2", "l3", "l4", "l5"],
        "w": [0, 0.25, 0.5, 0.75, 1.0, 1.25],
        "text": ["e0", "e1", "e2", "e3", "e4", "e5"],
    }
    assert got["py"].dtype == np.float32


def test_a_leaf_list_of_several_leaves_reads_each_member_of_what_it_was_given(tmp_path):
    class Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_int)]

    class Event:
        def __init__(self):
            self.e, self.t, self.hits = 0.0, 0.0, np.zeros(2, "i")

    record = np.zeros(1, dtype=[("a", "i4"), ("b", "f8")])
    flat, point, event, cells = np.zeros(3, "f"), Point(), Event(), Cell(0.0)
    t = TTree("t", "")
    t.Branch("rec", record, "a/I:b/D")
    t.Branch("xyz", flat, "u:v:z")
    t.Branch("pt", point, "x/F:y/I")
    t.Branch("ev", event, "e/D:t:hits[2]/I")
    holder = type("Holder", (), {"q": cells, "r": 0})()
    t.Branch("h", holder, "q/D:r/I")
    for i in range(3):
        record["a"], record["b"], flat[:] = i, i / 2, [i, 2 * i, 3 * i]
        point.x, point.y, event.e, event.t, event.hits[:] = i, -i, i + 0.5, i * 2.0, [i, i]
        cells.value, holder.r = i * 10.0, i + 1
        t.Fill()
    got = _written(tmp_path, t)
    assert got["a"].tolist() == [0, 1, 2] and got["b"].tolist() == [0, 0.5, 1.0]
    # A leaf list whose leaves are all one type is one branch, as ROOT writes it, so its leaves
    # are read as the branch's own columns - ``xyz.u`` - and not as top-level ones.
    assert got["xyz.u"].tolist() == [0, 1, 2] and got["xyz.z"].tolist() == [0, 3, 6]
    assert got["xyz.z"].dtype == np.float32 and got["x"].tolist() == [0, 1, 2]
    assert got["y"].tolist() == [0, -1, -2] and got["t"].dtype == np.float64
    assert got["hits"].tolist() == [[0, 0], [1, 1], [2, 2]]
    assert got["q"].tolist() == [0, 10, 20] and got["r"].tolist() == [1, 2, 3]
    branch = t.GetBranch("rec")
    assert branch.GetTitle() == "a/I:b/D" and len(branch.GetListOfLeaves()) == 2


def test_a_branch_without_a_leaf_list_takes_its_type_from_its_address(tmp_path):
    t = TTree("t", "")
    t.Branch("d", np.zeros(1))
    t.Branch("i", ctypes.c_int(3))
    t.Branch("l", np.zeros(1, "l"))
    t.Branch("three", np.zeros(3, "h"))
    t.Branch("flag", Cell(True))
    t.Branch("count", Cell(2))
    t.Branch("x", Cell(0.5))
    t.Branch("typed", Cell(1, dtype="float32"))
    t.Fill()
    got = _written(tmp_path, t)
    kinds = {name: values.dtype.str[1:] for name, values in got.items()}
    assert kinds == {
        "d": "f8",
        "i": "i4",
        "l": "i8",
        "three": "i2",
        "flag": "b1",
        "count": "i4",
        "x": "f8",
        "typed": "f4",
    }
    assert got["three"].shape == (1, 3) and got["i"].tolist() == [3]


def test_what_cannot_be_read_in_place_is_refused_by_name():
    t = TTree("t", "")
    with pytest.raises(TypeError, match="a float, and a tree reads and fills only"):
        t.Branch("x", 1.5, "x/F")
    with pytest.raises(ValueError, match="not one contiguous, writable block"):
        t.Branch("x", np.zeros((3, 2))[:, 0], "x/F")
    with pytest.raises(TypeError, match="does not say its type"):
        t.Branch("x", Cell(object()))
    with pytest.raises(TypeError, match="does not say its type"):
        t.Branch("x", np.zeros(1, "c16"))
    with pytest.raises(TypeError, match="a dict, and a tree reads"):
        t.Branch("x", {}, "x/F:y/F")
    with pytest.raises(AttributeError, match="has no y"):
        t.Branch("x", type("P", (), {"x": 0.0})(), "x/F:y/F")


def test_a_collection_of_collections_is_written_whole_with_both_counts():
    """A leaf list counts one level, so a collection of collections cannot be laid out as
    rows: ROOT writes it whole, one entry the outer vector's record, and the branch says
    the collection's class rather than an element's.

    A container's branch is named without its trailing dot, as ``TBranchElement::Init``'s
    collection arm has it: on the 6.40 oracle, ``Branch("myvec.", &vd)`` makes a branch
    named ``myvec`` whose ``GetBranch("myvec.")`` answers nothing - the dotted ask finds
    no branch on either side of such a file.
    """
    t = TTree("t", "")
    inner = std.vector["double"]()
    inner.assign([3.0, 6.0])
    nested = std.vector["std::vector<double>"]()
    nested.push_back(inner)
    t.Branch("myvecvec.", nested)
    assert t.GetBranch("myvecvec").GetClassName() == "vector<vector<double> >"
    assert t.GetBranch("myvecvec.") is None
    t.Branch("myvec.", inner)  # one level of counting is what this writer lays out
    assert t.GetBranch("myvec").GetClassName() == "vector<double>"


def test_a_container_branch_loses_its_trailing_dot_except_a_pointer_collection_split(
    tmp_path,
):
    """The name a container's branch carries follows ``TTree::Bronch``'s two classes.

    ``TBranchElement`` strips the dot and ``TBranchSTL`` keeps it, and the two are decided
    by one comparison - ``splitlevel > kSplitCollectionOfPointers`` *and* the collection
    holds pointers - all measured on the 6.40 oracle: ``Branch("P99.", &vp, 32000, 99)``
    writes a branch named ``P99``, ``P100`` likewise, and ``P101.`` and ``P200.`` keep their
    dots as ``TBranchSTL`` - while a collection of *values* at 200 strips it too, because
    only a collection of pointers is a ``TBranchSTL``. A map loses the dot at any level it
    is branched at, and an object's, a pair's or a ``TClonesArray``'s branch keeps the name
    it was given.
    """
    from xrdroot.pycint.runtime.root import DECLARED

    class Item:
        _cxx_layout_ = ("Item", (), (("m_x", "int", "", ()),))

        def __init__(self):
            self.m_x = 0

    DECLARED["Item"] = Item
    t = TTree("t", "")
    pointers = std.vector["Item*"]()
    values = std.vector["Item"]()
    one = Item()
    one.m_x = 3
    pointers.push_back(one)
    values.push_back(one)
    mapping = std.map["int", "int"]()
    t.Branch("P200.", pointers, 32000, 200)  # above the boundary, of pointers: a TBranchSTL
    t.Branch("P99.", pointers, 32000, 99)  # a TBranchElement: stripped
    t.Branch("V200.", values, 32000, 200)  # values, even at 200: a TBranchElement
    t.Branch("M.", mapping)  # a map, like every container: a TBranchElement
    mapping[2] = 4
    t.Fill()
    named = {branch.GetName() for branch in t.GetListOfBranches()}
    assert named == {"P200.", "P99", "V200", "M"}, "the four names as the oracle writes them"
    path = tmp_path / "out.root"
    with xrdroot.create(str(path)) as handle:
        t.SetDirectory(handle)
        assert t.Write() > 0
    with xrdroot.open_root(str(path)) as handle:
        from xrdroot.pyroot.trees import wrap

        back = wrap(handle["t"])
        assert {branch.GetName() for branch in back.GetListOfBranches()} == named
        read = Cell(None)
        back.SetBranchAddress("P99", read)
        back.GetEntry(0)
        assert [item.m_x for item in read.value] == [3], "the stripped name is the one that binds"


def test_an_object_branch_keeps_the_trailing_dot_the_macro_gave_it():
    """An object is not a container: ``TBranchElement``'s object arm - the one a macro's
    class, a ``TClonesArray`` or a ``std::pair`` takes - keeps the name as it was given, dot
    and all, which is why ``cms-00``'s reads bind ``TestA.`` and ``ltrack.`` with their dots
    while ``TestVectorP`` binds without one."""
    from xrdroot.cppstd.cells import Cell as MacroCell
    from xrdroot.pycint.execute import run_source
    from xrdroot.pyroot.core.declared import find_class

    run_source("class Dotted { public: int m_x; };\n", "dotted.C")
    t = TTree("t", "")
    t.Branch("obj.", MacroCell(find_class("Dotted")()), 32000, 99)
    t.Branch("whole.", MacroCell(find_class("Dotted")()), 32000, 0)
    assert [branch.GetName() for branch in t.GetListOfBranches()] == ["obj.", "whole."]

def test_a_collection_of_collections_as_a_member_of_a_class_is_written_whole(
    tmp_path, monkeypatch
):
    """A collection of collections written the other way: as a member of a class whose
    branch is streamed whole, so both counts are in its record and the inner sizes come
    back - the route roottest's ``treeproxy/vectorint`` takes when it branches its
    ``Top`` object."""
    import xrdroot.pyroot as ROOT
    from xrdroot.pycint.runtime.root import DECLARED

    class Nested:
        _cxx_layout_ = ("Nested", (), (("fVals", "std::vector<std::vector<double> >", "", ()),))

        def __init__(self):
            self.fVals = std.vector["std::vector<double>"]()

    monkeypatch.setitem(DECLARED, "Nested", Nested)
    held = Cell(Nested())
    out = ROOT.TFile(str(tmp_path / "nested.root"), "RECREATE")
    t = TTree("T", "objects")
    t.Branch("n.", held, 32000, 1)
    for first in (3.0, 4.0):
        inner = std.vector["double"]()
        inner.assign([first, 6.0])
        held.value.fVals.clear()
        held.value.fVals.push_back(inner)
        t.Fill()
    t.Write()
    out.Close()
    reader = ROOT.TTreeReader(ROOT.TFile(str(tmp_path / "nested.root")).Get("T"))
    value = ROOT.TTreeReaderValue["Nested"](reader, "n.")
    seen = []
    while reader.Next():
        seen.append([list(inner) for inner in value.__deref__().fVals])
    assert seen == [[[3.0, 6.0]], [[4.0, 6.0]]]


def test_a_leaf_list_that_is_not_one_is_refused_with_what_is_wrong_with_it():
    t = TTree("t", "")
    for leaflist, message in [
        ("x/Q", "not a type ROOT has a letter for"),
        ("x[/F", "is not a leaf"),
        ("x/F:x/F", "names one leaf twice"),
        ("x[3][n]/F", "every size after that is a number"),
        ("x[m]/F", "counted by 'm'"),
    ]:
        with pytest.raises(ValueError, match=message):
            t.Branch("x", np.zeros(4), leaflist)
    t.Branch("f", np.zeros(1), "f/D")
    with pytest.raises(ValueError, match="has to be an integer leaf"):
        t.Branch("y", np.zeros(4), "y[f]/D")
    t.Branch("n", np.zeros(1, "i"), "n/I")
    with pytest.raises(ValueError, match="fixed size inside its count"):
        t.Branch("y", np.zeros(4), "y[n][2]/D")
    # ROOT makes a second branch beside one of the same name and a read of the tree finds
    # the first; this store keeps one branch per name, so a re-branch hands that one back.
    assert t.Branch("n", np.zeros(1, "i"), "n/I").GetName() == "n"
    assert [b.GetName() for b in t.GetListOfBranches()] == ["f", "n"]
    # A leaf list whose names the tree already has is ROOT-10397's case: a leaf listed in a
    # branch belongs to that branch, so its column is "pair.n" and the tree's own "n" is
    # another column - a branch of two leaves, not a refusal.
    assert t.Branch("pair", np.zeros(2), "n/D:f/D").GetName() == "pair"
    assert {"pair.n", "pair.f"} <= set(t._store.slots)


def test_a_counter_that_says_more_than_its_array_holds_refuses_the_whole_entry():
    n, x = np.zeros(1, "i"), np.zeros(2, "f")
    t = TTree("t", "")
    t.Branch("n", n, "n/I")
    t.Branch("x", x, "x[n]/F")
    n[0] = 5
    with pytest.raises(ValueError, match="room for 2"):
        t.Fill()
    assert t.GetEntries() == 0
    n[0] = 1
    t.Fill()
    # ROOT lets a branch be added after the tree has entries - ROOT-9668 fills, writes, adds
    # a branch and fills again - and writes the entries before it as the default value.
    late = np.zeros(1)
    t.Branch("late", late, "late/D")
    late[0] = 7.0
    t.Fill()
    assert t.GetEntries() == 2


def test_a_branch_added_after_the_first_fill_is_written_with_a_default_for_every_entry(tmp_path):
    x, late = np.zeros(1), np.zeros(1)
    t = TTree("t", "")
    t.Branch("x", x, "x/D")
    x[0] = 1.0
    t.Fill()
    t.Branch("late", late, "late/D")
    late[0] = 2.0
    t.Fill()
    with xrdroot.create(str(tmp_path / "late.root")) as f:
        t.SetDirectory(f)
        t.Write()
    with xrdroot.open_root(str(tmp_path / "late.root")) as f:
        assert f["t"].arrays()["late"].tolist() == [0.0, 2.0]
        assert f["t"].arrays()["x"].tolist() == [1.0, 1.0]


def test_a_tree_in_memory_is_written_where_set_directory_puts_it_and_not_before(tmp_path):
    x = np.zeros(1)
    t = TTree("t", "memory")
    t.Branch("x", x, "x/D")
    t.Fill()
    assert t.GetDirectory() is None and t.GetCurrentFile() is None
    with pytest.raises(ValueError, match="in memory, in no file"):
        t.Write()
    path = tmp_path / "two.root"
    with xrdroot.create(str(path)) as f:
        t.SetDirectory(f)
        assert t.AutoSave("SaveSelf") > 0
        x[0] = 2.0
        t.Fill()
        t.Write("renamed")
    with xrdroot.open_root(str(path)) as f:
        assert f["t"].arrays()["x"].tolist() == [0.0]
        assert f["renamed"].arrays()["x"].tolist() == [0.0, 2.0]


def test_a_tree_goes_into_the_directory_current_when_it_is_made(tmp_path, monkeypatch):
    kept = []

    class Directory:
        def __init__(self, out):
            self._xrd = out

        def Append(self, obj):
            kept.append(obj)

    path = tmp_path / "here.root"
    with xrdroot.create(str(path)) as f:
        monkeypatch.setattr(hooks, "directory", lambda: Directory(f))
        t = TTree("t", "")
        t.Branch("x", np.ones(1), "x/D")
        t.Fill()
        assert kept == [t]
        t.Write()
    with xrdroot.open_root(str(path)) as f:
        assert f["t"].arrays()["x"].tolist() == [1.0]


def test_reset_forgets_the_entries_and_keeps_the_branches_and_the_rest_do_nothing():
    x = np.zeros(1)
    t = TTree("t", "")
    t.Branch("x", x, "x/D")
    t.Fill()
    t.Reset()
    assert t.GetEntries() == 0 and t.GetBranch("x") is not None
    t.Fill()
    assert t.GetEntries() == 1
    for setting in (
        t.SetAutoSave,
        t.SetAutoFlush,
        t.SetMaxTreeSize,
        t.SetCircular,
    ):
        assert setting(10) is None
    # StartViewer is no longer a do-nothing: it hands back the spreadsheet over the
    # tree, which test_pyroot_treeviewer.py holds to. A test is a batch session - the
    # shared fixture puts the session in batch - so it opens no window here: a window
    # nobody here could close would hang the suite.
    assert t.StartViewer(10) is not None
    t.SetBasketSize("x", 100)
    t.OptimizeBaskets()
    t.Refresh()
    assert t.SetCacheSize(10) == 0 and t.AddBranchToCache("x") == 0


def test_an_ntuple_is_filled_with_its_values_in_order_or_one_sequence_of_them(tmp_path):
    ntuple = TNtuple("ntuple", "data from ascii file", "x:y:z")
    ntuple.Fill(1, 2, 3)
    ntuple.Fill(np.array([4.0, 5.0, 6.0]))
    ntuple.Fill([7, 8, 9])
    assert ntuple.GetNvar() == 3 and ntuple.ClassName() == "TNtuple"
    assert ntuple.InheritsFrom("TTree") and not ntuple.InheritsFrom("TH1")
    with pytest.raises(ValueError, match="has 3 variables, and Fill was given 2 values"):
        ntuple.Fill(1, 2)
    ntuple.GetEntry(1)
    assert ntuple.GetArgs().tolist() == [4, 5, 6] and ntuple.GetArgs().dtype == np.float32
    got = _written(tmp_path, ntuple, "ntuple")
    assert got["y"].tolist() == [2, 5, 8] and got["x"].dtype == np.float32
    double = TNtupleD("d", "", "a:b")
    assert double.GetArgs().tolist() == [0, 0]
    double.Fill(0.1, 0.2)
    assert _written(tmp_path, double, "d")["a"].dtype == np.float64
    with xrdroot.open_root(str(tmp_path / "out.root")) as f:
        assert f.key("d").classname == "TNtupleD"  # written as what it is, as ROOT writes it


def test_an_ntuple_is_written_as_a_tntuple_not_a_ttree(tmp_path):
    ntuple = TNtuple("ntuple", "Demo ntuple", "px:py")
    ntuple.Fill(1, 2)
    _written(tmp_path, ntuple, "ntuple")
    with xrdroot.open_root(str(tmp_path / "out.root")) as f:
        assert f.key("ntuple").classname == "TNtuple"


def test_read_file_takes_its_branches_from_the_descriptor_or_the_first_line(tmp_path):
    text = tmp_path / "basic.dat"
    text.write_text("# a comment\n1 2 3\n\n4 5 6\n")
    t = TTree("t", "")
    assert t.ReadFile(str(text), "x:y/I:z") == 2
    assert _written(tmp_path, t)["y"].tolist() == [2, 5]
    headed = tmp_path / "headed.csv"
    headed.write_text("YEAR/I:T/F:NAME/C\n1775,-7.4,a\n1776,1.5,bc\n")
    t = TTree("t", "")
    assert t.ReadFile(str(headed), "", ",") == 2
    got = _written(tmp_path, t)
    assert got["YEAR"].tolist() == [1775, 1776] and got["NAME"] == ["a", "bc"]
    ntuple = TNtuple("n", "", "a:b")
    assert ntuple.ReadFile(str(text)) == 2
    assert _written(tmp_path, ntuple, "n")["b"].tolist() == [2, 5]


def test_read_file_splits_at_runs_of_the_delimiter_a_macro_gives_as_a_char(tmp_path):
    text = tmp_path / "toy.dat"
    text.write_text("  5.27  9.9E-02 a\n -1 0x10 bc  ")
    t = TTree("t", "")
    assert t.ReadFile(str(text), "Mes/D:dE:s/C", ord(" ")) == 2
    got = _written(tmp_path, t)
    assert (got["Mes"].tolist(), got["dE"].tolist()) == ([5.27, -1.0], [0.099, 16.0])
    assert got["s"] == ["a", "bc"]


def test_read_file_says_what_it_leaves_out_as_root_does(tmp_path, capfd):
    """What ROOT says of these lines, and the lines it fills."""
    text = tmp_path / "t.dat"
    text.write_text(
        "# c\n  1.5  2 3 4 abc\n\n2.5\t7.5 1 2 de  \n3 4 5\nx 1 2 3 4\n1 2 3 4 5 6  \n 1e3 5 1 2 z")
    t = TTree("t", "")
    assert t.ReadFile(str(text), "a/D:b/I:c[2]/F:s/C") == 4
    said = [f"Warning in <TTree::ReadStream>: {line}" for line in (
        'Ignoring trailing ".5" while reading data for branch b on line 4',
        "Read too few columns (2 < 4) in line 5; ignoring line",
        'Couldn\'t read formatted data in "x" for branch a on line 6; ignoring line',
        "Read too few columns (1 < 4) in line 6; ignoring line",
        'Ignoring trailing " 6" while reading line 7')]  # fmt: skip
    assert capfd.readouterr().err.splitlines() == said
    got = _written(tmp_path, t)
    assert got["b"].tolist() == [2, 7, 2, 5] and got["c"].tolist()[1] == [1.0, 2.0]


def test_a_line_whose_last_column_is_no_number_is_not_filled(tmp_path, capfd):
    text = tmp_path / "t.dat"
    text.write_text("\t1 2\n3 x\n")
    t = TTree("t", "")
    assert (t.ReadFile(str(text), "a:b"), t.GetEntries()) == (1, 1)
    assert capfd.readouterr().err == (
        "Warning in <TTree::ReadStream>: Couldn't read formatted data in \"x\" for branch b on "
        "line 2; ignoring line\n")  # fmt: skip


def test_read_file_takes_commas_for_a_csv_and_leaves_an_empty_value_as_it_was(tmp_path, capfd):
    text = tmp_path / "t.csv"
    text.write_text("# c\na/D,b/I,s/C\n1.5,2,ab \n,3,x y\n 2.5 ,4,z\nnan,7,q\n9,x,q\n,,\n")
    t = TTree("t", "")
    assert t.ReadFile(str(text)) == 3
    got = _written(tmp_path, t)
    assert got["a"].tolist() == [1.5, 1.5, 2.5] and got["s"] == ["ab ", "x y", "z"]
    said = capfd.readouterr().err
    assert said.count("ignoring line") == 5
    assert 'Ignoring trailing " " while reading data for branch a on line 4' in said
    assert 'formatted data in "x" for branch b on line 6' in said


def test_read_file_reads_each_type_as_a_stream_does(tmp_path):
    """ROOT's numbers: clipped to the type, wrapped without a sign, a byte by way of a short,
    an exponent without digits nothing, and any character true."""
    text = tmp_path / "t.dat"
    text.write_text("1e 0 300 -1 99999999999\n-.5 1 5 70000 -99999999999\n1 1 1 -70000 1\n")
    t = TTree("t", "")
    assert t.ReadFile(str(text), "a/F:b/O:c/B:d/s:e/I") == 3
    got = _written(tmp_path, t)
    assert got["a"].tolist() == [0.0, -0.5, 1.0] and got["b"].tolist() == [True, True, True]
    assert got["c"].tolist() == [44, 5, 1] and got["d"].tolist() == [65535, 65535, 65535]
    assert got["e"].tolist() == [2147483647, -2147483648, 1]


def test_read_file_without_a_file_or_a_line_in_it_fills_nothing(tmp_path, capfd):
    t = TTree("t", "")
    assert (t.ReadFile(""), t.ReadFile("no.dat", "a/F")) == (0, 0)
    assert capfd.readouterr().err == (
        "Error in <TTree::ReadFile>: File name not specified\n"
        "Error in <TTree::ReadFile>: Cannot open file: no.dat\n")  # fmt: skip
    empty = tmp_path / "empty.dat"
    empty.write_text("# nothing\n\n")
    assert (t.ReadFile(str(empty)), t.GetNbranches()) == (0, 0)
    empty.write_text("1 2")
    assert (t.ReadFile(str(empty), "x:y"), t.GetEntries()) == (0, 0)
    assert capfd.readouterr().err == (
        "Error in <TTree::ReadStream>: Error reading stream\n"
        "Error in <TTree::ReadStream>: Error reading stream: no newline found.\n")  # fmt: skip


@pytest.mark.parametrize(("text", "given", "rows"), [
    ("1 2\n3 4\n", ("x/I:y/F",), [(1, 2.0), (3, 4.0)]),
    ("x/I:y/F\n1 2\n3 4", (), [(1, 2.0), (3, 4.0)]),
    ("x/I:y/F\r\n1 2\r\n3 4\r\n", (), [(1, 2.0), (3, 4.0)]),
    ("1,2\r3,4\r", ("x/I:y/F", ","), [(1, 2.0), (3, 4.0)]),
    ("1,2\n", ("x/I:y/F", ord(",")), [(1, 2.0)]),
])  # fmt: skip
def test_a_stream_is_read_as_the_file_of_its_text_is(text, given, rows):
    """What ROOT 6.40 fills for each, the stream left at its end and no longer good - but for
    the fourth, whose last line ROOT fills twice."""
    tree, stream = ROOT.TTree("t", "t"), ROOT.istringstream(text)
    assert tree.ReadStream(stream, *given) == tree.GetEntries() == len(rows)
    assert [(event.x, event.y) for event in tree] == rows
    assert not stream.good()


def test_a_stream_that_has_failed_is_not_read(capfd):
    stream = ROOT.istringstream("")
    stream.extract("int")
    assert ROOT.TTree("t", "t").ReadStream(stream, "x/I") == 0
    assert capfd.readouterr().err == "Error in <TTree::ReadStream>: Error reading stream\n"


def test_a_tree_read_from_a_file_is_not_filled(tmp_path):
    from xrdroot.pyroot.trees import wrap

    t = TTree("t", "")
    t.Branch("x", np.zeros(1), "x/D")
    t.Fill()
    _written(tmp_path, t)
    with xrdroot.open_root(str(tmp_path / "out.root")) as f:
        read = wrap(f["t"])
        with pytest.raises(TypeError, match="was read from a file, and Fill adds"):
            read.Fill()
        with pytest.raises(TypeError, match="was read from a file"):
            wrap(f["t"], "TNtuple").Fill(1.0)


def test_a_branch_without_a_leaf_list_takes_the_type_the_macro_declared(tmp_path):
    """A translated ``flex l;`` is a ``Cell`` that knows its C++ type, and ROOT writes the
    branch with that type - ``Long64_t`` for a ``long``, ``Float_t`` for a ``float`` - where
    Python's own ``float`` would make every one of them a ``Double_t``."""
    from xrdroot.cppstd.cells import Cell as MacroCell

    values = {
        "f": MacroCell(0.0, "float"),
        "d": MacroCell(0.0, "double"),
        "i": MacroCell(0, "int"),
        "u": MacroCell(0, "unsigned int"),
        "l": MacroCell(0, "long"),
        "c": MacroCell(0, "char"),
    }
    t = TTree("t", "")
    for name, where in values.items():
        t.Branch(name, where)
    values["f"].value, values["d"].value, values["i"].value = 1.5, 2.5, -3
    values["u"].value, values["l"].value, values["c"].value = 4, 6, 65
    t.Fill()
    assert [t.GetLeaf(name).GetTypeName() for name in values] == [
        "Float_t", "Double_t", "Int_t", "UInt_t", "Long64_t", "Char_t"]
    got = _written(tmp_path, t)
    assert (got["f"].dtype, got["d"].dtype, got["i"].dtype) == (np.float32, np.float64, np.int32)
    assert (got["u"].dtype, got["l"].dtype, got["c"].dtype) == (np.uint32, np.int64, np.int8)


def test_a_branch_of_a_pair_is_roots_split_pair_with_the_two_members_under_it() -> None:
    """``tree->Branch("TestPair", &pr)`` over a ``std::pair`` is ROOT's split pair.

    Measured on the 6.40 oracle: the branch is a ``TBranchElement`` whose one leaf is the pair
    itself, and the two members are branches under it - ``first`` and ``second``, each holding
    its own numbers - with no ``TestPair.first`` to find: ``FindBranch`` answers only the short
    names there. roottest's ``io/datamodelevolution`` gives the branch no leaf list at all, and
    the tree keeps the pair's own values.
    """
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import Cell
    from xrdroot.cppstd.objects import Pair

    tree = ROOT.TTree("PairTree", "")
    pair = Pair(7, 2.5)
    tree.Branch("TestPair", Cell(pair, "pair<int,double>"))
    branch = tree.GetBranch("TestPair")
    assert type(branch).__name__ == "TBranchElement"
    leaves = branch.GetListOfLeaves()
    assert [leaves.At(i).GetName() for i in range(leaves.GetEntries())] == ["TestPair"]
    subs = branch.GetListOfBranches()
    assert [subs.At(i).GetName() for i in range(subs.GetEntries())] == ["first", "second"]
    # ROOT's own reader finds no TestPair.first on such a branch either - only the short name
    assert tree.GetBranch("TestPair.first") is None
    tree.Fill()
    assert pair.first == 7 and pair.second == 2.5


PAIR_WRITE_READ = r"""
#include <utility>
#include <TFile.h>
#include <TTree.h>
void pairw() {
   pair<int,double> *pr = new pair<int,double>(0, 0.0);
   TFile f("pairw.root", "RECREATE");
   TTree t("T", "");
   t.Branch("TestPair", &pr);
   pr->first = 7; pr->second = 8.5; t.Fill();
   pr->first = 9; pr->second = 10.5; t.Fill();
   t.Write();
   f.Close();
   TFile *g = TFile::Open("pairw.root");
   TTree *u = (TTree*)g->Get("T");
   pair<int,double> *rp = new pair<int,double>(0, 0.0);
   u->SetBranchAddress("TestPair", &rp);
   u->GetEntry(0); cout << "e0: (" << rp->first << "," << rp->second << ")";
   u->GetEntry(1); cout << " e1: (" << rp->first << "," << rp->second << ")" << endl;
   pair<int,double> *rq = 0;  // a null pointer: the branch makes its own pair to fill
   u->SetBranchAddress("TestPair", &rq);
   u->GetEntry(0); cout << "q0: (" << rq->first << "," << rq->second << ")" << endl;
}
"""


def test_a_written_pair_branch_reads_back_into_the_pair_a_reader_binds(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A pair branch this writer splits reads back into the pair a macro binds to it - the
    same values ROOT's own reader read out of this writer's file when the shape was measured on
    the oracle.

    The macro names its own file, so it is run where that file cannot land in the checkout.
    """
    from xrdroot.pycint.execute import run_source

    monkeypatch.chdir(tmp_path)
    run_source(PAIR_WRITE_READ, "pairw.C")
    out = capsys.readouterr()
    assert out.out.strip().endswith("e0: (7,8.5) e1: (9,10.5)\nq0: (7,8.5)")
    assert "unknown branch" not in out.err


def test_a_pair_of_no_two_numbers_is_no_type_a_branch_can_read() -> None:
    """A pair holding a text or another object is no two numbers, and no file this writer
    makes holds such a pair: the branch asks the address for its type as any object's branch
    does, and the refusal says what to give instead - a leaf list of the members."""
    import pytest

    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import Cell
    from xrdroot.cppstd.objects import Pair

    tree = ROOT.TTree("TextPair", "")
    with pytest.raises(TypeError) as raised:
        tree.Branch("MixedPair", Cell(Pair("aa", 1), "pair<string,int>"))
    assert "was given no leaf list" in str(raised.value)


def test_a_pair_branch_below_split_level_one_is_roots_whole_branch(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``Branch("TestPairNS", &pr, 32000, 0)`` is the whole branch ROOT writes at a split level
    below one - measured on the 6.40 oracle: one ``TBranchElement`` with a single leaf typed the
    pair, each entry the pair streamed by its description - and a reader binds the pair back
    out of it, as a branch of a class a macro declared binds its object.

    The macro names its own file, so it is run where that file cannot land in the checkout.
    """
    from xrdroot.pycint.execute import run_source

    monkeypatch.chdir(tmp_path)
    run_source(PAIR_WHOLE_WRITE_READ, "pairns.C")
    out = capsys.readouterr()
    assert out.out.strip().endswith("ns0: (7,8.5) ns1: (9,10.5)")
    assert "unknown branch" not in out.err


PAIR_WHOLE_WRITE_READ = r"""
#include <utility>
#include <TFile.h>
#include <TTree.h>
void pairns() {
   pair<int,double> *pn = new pair<int,double>(0, 0.0);
   TFile f("pairns.root", "RECREATE");
   TTree t("T", "");
   t.Branch("TestPairNS", &pn, 32000, 0);
   pn->first = 7; pn->second = 8.5; t.Fill();
   pn->first = 9; pn->second = 10.5; t.Fill();
   t.Write();
   f.Close();
   TFile *g = TFile::Open("pairns.root");
   TTree *u = (TTree*)g->Get("T");
   pair<int,double> *rn = 0;
   u->SetBranchAddress("TestPairNS", &rn);
   u->GetEntry(0); cout << "ns0: (" << rn->first << "," << rn->second << ")";
   u->GetEntry(1); cout << " ns1: (" << rn->first << "," << rn->second << ")" << endl;
}
"""


def test_a_pair_branch_believes_its_declared_spelling_over_the_values_it_holds(
    tmp_path,
) -> None:
    """The cell's declared spelling says which two numbers the pair holds, before any value
    exists: a ``pair<double,int>`` branch is laid out as double-then-int whatever the pair
    holds now, and a value the int member cannot hold is narrowed as C++ narrows it."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.cells import Cell
    from xrdroot.cppstd.objects import Pair

    tree = ROOT.TTree("Said", "")
    pair = Pair(7.5, 2.5)
    tree.Branch("SaidPair", Cell(pair, "pair<double,int>"))
    tree.Fill()
    got = _written(tmp_path, tree, "Said")
    assert (got["first"].dtype, got["second"].dtype) == (np.float64, np.int32)
    assert got["first"].tolist() == [7.5] and got["second"].tolist() == [2]


#: A class of a macro's holding one of ROOT's own: ``Math/SMatrix.h``'s matrix keeps its numbers in
#: a ``MatRepStd`` that ROOT has no dictionary of, so ROOT's ``TStreamerInfo::Build`` warns of the
#: member and leaves it out of the class's layout - nothing of it in the record, nothing read back.
UNSTREAMED_SOURCE = r"""
#include "Math/SMatrix.h"
class Has { public: int fBefore; ROOT::Math::SMatrix<double,2,5> fM; int fAfter; };
"""


def test_a_member_of_a_class_root_has_no_streamer_of_is_left_out_with_root_s_warning(capsys):
    """ROOT keeps a member only where ``clm->GetStreamer()`` answers for its class.

    ``LHCb::Track``'s ``ROOT::Math::SMatrix<double,2,5>`` is a class ROOT has a *dictionary* for
    and no streamer of the ``MatRepStd`` it holds, so its own reference prints two warnings and the
    member is in no layout: ``io/datamodelevolution``'s ``cms-00/test1.ref`` line 1975 onwards is
    that pair of lines, word for word, and the class here stands in for ``LHCb::Track``.
    """
    from xrdroot.pycint.execute import run_source
    from xrdroot.pyroot.core.declared import catalogue_of, find_class

    run_source(UNSTREAMED_SOURCE, "unstreamed.C")
    catalogue = catalogue_of(find_class("Has"))
    assert [element[1] for element in catalogue.info("Has")[2]] == ["fBefore", "fAfter"]
    assert catalogue.dropped == [
        ("Has", "fM", "ROOT::Math::SMatrix<double,2,5,ROOT::Math::MatRepStd<double,2,5> >"),
        (
            "ROOT::Math::SMatrix<double,2,5,ROOT::Math::MatRepStd<double,2,5> >",
            "fRep",
            "ROOT::Math::MatRepStd<double,2,5>",
        ),
    ]
    assert capsys.readouterr().err.splitlines() == [
        "Warning in <TStreamerInfo::Build>: Has: ROOT::Math::SMatrix<double,2,5,"
        'ROOT::Math::MatRepStd<double,2,5> > has no streamer or dictionary, data member "fM" '
        "will not be saved",
        "Warning in <TStreamerInfo::Build>: ROOT::Math::SMatrix<double,2,5,"
        "ROOT::Math::MatRepStd<double,2,5> >: ROOT::Math::MatRepStd<double,2,5> has no streamer "
        'or dictionary, data member "fRep" will not be saved',
    ]


def test_a_declared_class_with_an_unstreamed_member_is_written_and_read_without_it(tmp_path):
    """The member is in no layout, so a record of the class is its two ints and nothing else.

    ROOT reads such a file the same way - ``Build`` drops the member on the reading side too -
    so this kit's own round trip must agree with itself and with ROOT: the objects either side
    hold the ints that were filled and a default-made matrix, and the record is the ints' bytes.
    """
    from xrdroot.cppstd.cells import Cell as MacroCell
    from xrdroot.pycint.execute import run_source
    from xrdroot.pyroot.core.declared import find_class
    from xrdroot.pyroot.trees import wrap

    run_source(UNSTREAMED_SOURCE, "unstreamed.C")
    made = find_class("Has")()
    made.fBefore, made.fAfter = 3, 4
    tree = TTree("t", "")
    tree.Branch("h", MacroCell(made))
    tree.Fill()
    path = tmp_path / "out.root"
    with xrdroot.create(str(path)) as handle:
        tree.SetDirectory(handle)
        assert tree.Write() > 0
    with xrdroot.open_root(str(path)) as handle:
        back = MacroCell(find_class("Has")())
        read = wrap(handle["t"])
        assert read.SetBranchAddress("h", back) == 0
        assert read.GetEntry(0) > 0
    assert (back.value.fBefore, back.value.fAfter) == (3, 4)


def test_a_read_of_a_file_that_carries_its_own_schema_prints_no_build_warning(
    tmp_path, capsys
):
    """`TStreamerInfo::Build`'s dropped-member warnings belong to a layout built for writing.

    A read answers from the file's own schema and builds nothing, which is why the 6.40 oracle's
    ``cms-00/read_test1`` opens the file ``test1`` wrote without a word - where writing it
    printed both warnings, as that test's own reference shows. The class here stands in for
    ``LHCb::Track``: the file is written with the warnings, and opening it again - with the
    catalogue caches cleared, which is a read process's state, nothing published yet - prints
    none, though the layout is published all the same because the reader needs it.
    """
    from xrdroot.cppstd.cells import Cell as MacroCell
    from xrdroot.pycint.execute import run_source
    from xrdroot.pyroot.core import declared
    from xrdroot.pyroot.core.declared import find_class
    from xrdroot.pyroot.trees import wrap

    run_source(UNSTREAMED_SOURCE, "unstreamed.C")
    made = find_class("Has")()
    made.fBefore, made.fAfter = 3, 4
    tree = TTree("t", "")
    tree.Branch("h", MacroCell(made))
    tree.Fill()
    path = tmp_path / "out.root"
    with xrdroot.create(str(path)) as handle:
        tree.SetDirectory(handle)
        assert tree.Write() > 0
    warnings = capsys.readouterr().err
    assert "will not be saved" in warnings, "the write published its layout with the warnings"

    declared._described_by.cache_clear()
    declared._described_for.cache_clear()
    with xrdroot.open_root(str(path)) as handle:
        read = wrap(handle["t"])
        back = MacroCell(find_class("Has")())
        assert read.SetBranchAddress("h", back) == 0
        assert read.GetEntry(0) > 0
    assert (back.value.fBefore, back.value.fAfter) == (3, 4)
    assert "will not be saved" not in capsys.readouterr().err, "the read built nothing"


def test_a_stream_of_numbers_is_read_with_a_macros_delimiter(tmp_path):
    """A macro's ``','`` is a char, which is a number."""
    t = TTree("t", "")
    assert t.ReadStream(ROOT.istringstream("1,2\n3,4\n"), "x/I:y/F", ord(",")) == 2
    got = _written(tmp_path, t)
    assert got["x"].tolist() == [1, 3] and got["y"].tolist() == [2.0, 4.0]


def test_a_container_branch_keeps_a_roots_own_object_as_the_record_it_writes(tmp_path) -> None:
    """A ``std::vector<TNamed>`` member is filled with ROOT's own objects, which carry no
    members of this writer's naming and no bytes of their own: the record its layout writes is
    what the branch keeps - and what was written is read back. An object of this writer's own
    classes keeps itself, bytes already its, and so does a number, which is no row at all.
    """
    from xrdroot.pyroot.trees.store import _row_item

    named = ROOT.TNamed("first", "a name")
    kept = _row_item(named)
    assert kept.classname == "TNamed" and kept.members["fName"] == "first"
    histogram = ROOT.TH1F("counted_by_a_branch", "counted", 3, 0.0, 1.0)
    assert _row_item(histogram) is histogram
    histogram.Delete()
    assert _row_item(kept) is kept
    assert _row_item(7) == 7

    vector = std.vector["TNamed"]()
    vector.push_back(named)
    tree = TTree("t", "t")
    tree.Branch("names", vector)
    tree.Fill()
    assert tree.GetEntries() == 1
    with xrdroot.create(str(tmp_path / "names.root")) as f:
        tree.SetDirectory(f)
        assert tree.Write() > 0
    written = xrdroot.open_root(tmp_path / "names.root")
    assert written.tree("t").num_entries == 1
