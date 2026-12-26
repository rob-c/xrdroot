"""Coverage tests for batch E2_trees_io (trees, readers, chains, bulk I/O, and writers)."""

from __future__ import annotations

import array
import ctypes
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot
from xrdroot import pyroot as ROOT
from xrdroot.buffer import Buffer
from xrdroot.cppstd.cells import Cell
from xrdroot.interp import _nested_containers
from xrdroot.pyroot.core.buffers import TBuffer
from xrdroot.pyroot.core.tiofeatures import ExperimentalEIOFeatures, TIOFeatures
from xrdroot.pyroot.trees import wrap
from xrdroot.pyroot.trees.addresses import storage_of
from xrdroot.pyroot.trees.copying import subset
from xrdroot.pyroot.trees.core import _file_read_from
from xrdroot.pyroot.trees.layout import branch_layout
from xrdroot.pyroot.trees.reader import TTreeReader, TTreeReaderValue, _caster, _settled_read
from xrdroot.pyroot.trees.readerbuffer import ReaderBuffer
from xrdroot.pyroot.trees.readerfast import TTreeReaderFast, TTreeReaderValueFast
from xrdroot.pyroot.trees.reading import _in_cluster
from xrdroot.pyroot.trees.store import _uniform_length, _values_of, _with_defaults
from xrdroot.pyroot.trees.tree import _named_members
from xrdroot.tree import BasketIOFeatures, _checked_bits
from xrdroot.wbranch import _held
from xrdroot.writer import _keep_record
from xrdroot.wtree import PackedFloat, _Packed, _row


def _write_scalar_file(path: Path, tree_name: str, values: list[int], col: str = "x") -> None:
    """Create a small ROOT file holding a single integer branch."""
    with xrdroot.create(path) as out:
        tree = out.tree(tree_name, {col: "i4"})
        for val in values:
            tree.fill(**{col: val})


# ---------------------------------------------------------------------------
# src/xrdroot/chain.py (lines 496, 555)
# ---------------------------------------------------------------------------


def test_chain_branch_leaf_and_pick_from_beside_friend(tmp_path: Path) -> None:
    p1 = tmp_path / "c1.root"
    p2 = tmp_path / "c2.root"
    pf = tmp_path / "friend.root"
    _write_scalar_file(p1, "t", [10, 20], "x")
    _write_scalar_file(p2, "t", [30, 40], "x")
    _write_scalar_file(pf, "f", [100, 200, 300, 400], "y")

    with xrdroot.chain("t", [p1, p2]) as ch, xrdroot.open_root(pf) as ffile:
        assert ch["x"].leaf is not None
        ch.add_friend(ffile["f"], "fr")
        picked = ch["fr.y"].pick(np.array([3, 1], dtype=np.int64))
        assert list(picked) == [400, 200]


# ---------------------------------------------------------------------------
# src/xrdroot/interp.py (line 2686)
# ---------------------------------------------------------------------------


def test_nested_container_reads_bare_inner_map_without_record_header() -> None:
    step = _nested_containers("vector<map<int,int>>", SimpleNamespace(streamers=lambda: {}), ())
    assert step is not None
    # Version u16 (9), outer count = 1, inner map count = 1 (no BYTE_COUNT_MASK), key = 7, val = 9
    raw = (
        (9).to_bytes(2, "big")
        + (1).to_bytes(4, "big")
        + (1).to_bytes(4, "big")
        + (7).to_bytes(4, "big")
        + (9).to_bytes(4, "big")
    )
    result = step(Buffer(raw), {})
    assert result == [[(7, 9)]]


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/addresses.py (line 481)
# ---------------------------------------------------------------------------


def test_storage_of_returns_none_when_std_array_data_is_not_numeric_ndarray() -> None:
    stub = SimpleNamespace(_is_std_array=True, dtype=np.dtype("i4"), data=lambda: [1, 2, 3])
    assert storage_of(stub, "arr") is None

    obj_stub = SimpleNamespace(
        _is_std_array=True,
        dtype=np.dtype("i4"),
        data=lambda: np.array(["a", "b"], dtype=object),
    )
    assert storage_of(obj_stub, "arr") is None


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/branches.py
# ---------------------------------------------------------------------------


def test_leaf_get_leaf_counter_covers_all_bracket_cases() -> None:
    tree = ROOT.TTree("t", "t")
    n_buf = array.array("i", [2])
    vals = array.array("d", [1.0, 2.0, 3.0, 4.0])
    fixed = array.array("i", [1, 2, 3, 4, 5, 6])
    tree.Branch("n", n_buf, "n/I")
    tree.Branch("v", vals, "v[n]/D")
    tree.Branch("f", fixed, "f[2][3]/I")
    tree.Fill()

    out = ctypes.c_int(0)
    assert tree.GetLeaf("n").GetLeafCounter(out) is None
    assert out.value == 1

    leaf_v = tree.GetLeaf("v")
    counter = leaf_v.GetLeafCounter(out)
    assert counter is not None and counter.GetName() == "n"
    assert out.value == 1
    assert leaf_v.GetLeafCounter() is counter

    leaf_f = tree.GetLeaf("f")
    assert leaf_f.GetLeafCounter(out) is None
    assert out.value == 6


def test_leaf_get_leaf_counter_handles_malformed_unknown_and_dotted_titles() -> None:
    tree = ROOT.TTree("t", "t")
    buf = array.array("i", [1, 2])
    tree.Branch("grp", buf, "cnt/I:item/I")
    tree.Fill()

    leaf = tree.GetLeaf("item")
    out = ctypes.c_int(0)
    orig = leaf._info

    # Unclosed bracket -> -1
    leaf._info = orig._replace(title="item[cnt/I")
    assert leaf.GetLeafCounter(out) is None
    assert out.value == -1

    # Unknown counter name -> -1
    leaf._info = orig._replace(title="item[missing]/I")
    assert leaf.GetLeafCounter(out) is None
    assert out.value == -1

    # Same-branch counter with extra non-digit and digit brackets
    leaf._info = orig._replace(title="item[cnt][x][2]/I")
    found = leaf.GetLeafCounter(out)
    assert found is not None and found.GetName() == "cnt"
    assert out.value == 2

    # Non-dotted and dotted leaf name lookup
    leaf._info = orig
    assert leaf._counter_named("missing") is None
    leaf.SetName("grp.item")
    assert leaf._counter_named("missing") is None
    assert leaf._counter_named("cnt") is not None


def test_branch_expected_type_and_find_leaf() -> None:
    tree = ROOT.TTree("t", "t")
    buf = array.array("i", [1])
    br = tree.Branch("b", buf, "b/I")
    assert br.GetExpectedType() == 0
    assert br.FindLeaf("b") is not None
    from xrdroot.pyroot.trees._base import _BackRef

    assert isinstance(type(br)._tree, _BackRef)

    empty_info = br._info._replace(leaves=())
    stub = ROOT.TBranch(tree, empty_info)
    stub._tree = SimpleNamespace(
        _branch_info=lambda name: empty_info, _branch_at=lambda path: empty_info
    )
    assert stub.GetExpectedType() == 1


def test_branch_get_basket_caches_handle_flushes_iobits_and_reports_refused_basket(
    tmp_path: Path,
) -> None:
    path = tmp_path / "iobits.root"
    f = ROOT.TFile(str(path), "RECREATE")
    try:
        tree = ROOT.TTree("t", "t")
        x = array.array("i", [0])
        tree.Branch("x", x, "x/I")
        for i in range(5):
            x[0] = i
            tree.Fill()
        tree.Write()
    finally:
        f.Close()

    # Open, read basket twice (cached handle 445->447), and flush on read-only tree
    f2 = ROOT.TFile(str(path))
    try:
        tree2 = f2.Get("t")
        br2 = tree2.GetBranch("x")
        b0 = br2.GetBasket(0)
        b0_again = br2.GetBasket(0)
        assert b0 is b0_again
        with pytest.raises(TypeError):
            br2.FlushBaskets()
    finally:
        f2.Close()

    # Write a file with unsupported IO bit via FlushBaskets on a writable tree and read back
    bad_path = tmp_path / "bad_iobits.root"
    f3 = ROOT.TFile(str(bad_path), "RECREATE")
    try:
        t3 = ROOT.TTree("t", "t")
        y = array.array("i", [0])
        b3 = t3.Branch("y", y, "y/I")
        for i in range(4):
            y[0] = i
            t3.Fill()
        t3._basket_handles["y"] = {0: SimpleNamespace(fIOBits=4)}
        b3.FlushBaskets()
        t3._store.basket_bits["nonexistent_obj"] = 1
        t3.Write()
    finally:
        f3.Close()

    f4 = ROOT.TFile(str(bad_path))
    try:
        t4 = f4.Get("t")
        b4 = t4.GetBranch("y")
        assert b4.GetBasket(0) is None
        # Also test _reading_file_name fallback when GetCurrentFile returns None
        b4._tree._directory = None
        b4._tree._current_file = lambda: None
        assert b4._reading_file_name() == str(b4._tree._source.name)
    finally:
        f4.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/bulkread.py (66, 115-116, 137, 149)
# ---------------------------------------------------------------------------


def test_bulk_branch_read_repr_disabled_unwritten_and_failed_count_leaf(tmp_path: Path) -> None:
    # Branch whose reader record is absent -> _region returns -1 (line 149)
    mem = ROOT.TTree("mem", "mem")
    val = array.array("i", [1])
    br_mem = mem.Branch("a", val, "a/I")
    bulk_mem = br_mem.GetBulkRead()
    assert "TBulkBranchRead" in repr(bulk_mem)
    ghost = SimpleNamespace(
        GetName=lambda: "ghost",
        GetStatus=lambda: True,
        _info=br_mem._info,
        _tree=mem,
    )
    assert type(bulk_mem)(ghost).GetBulkEntries(0, TBuffer()) == -1

    # Written tree with counted branch
    path = tmp_path / "bulk.root"
    with xrdroot.create(path) as out:
        t = out.tree("t", {"v": ("i4", "n")})
        t.fill(v=[1, 2])
        t.fill(v=[3])

    f = ROOT.TFile(str(path))
    try:
        tree = f.Get("t")
        br_v = tree.GetBranch("v")
        bulk_v = br_v.GetBulkRead()

        # Succeeding count_buffer read (115->117)
        assert bulk_v.GetEntriesSerialized(0, TBuffer(), TBuffer()) == 2

        # Disable count branch -> GetEntriesSerialized with count_buffer fails with -1 (115-116)
        tree.SetBranchStatus("n", 0)
        assert bulk_v.GetEntriesSerialized(0, TBuffer(), TBuffer()) == -1

        # Disable branch itself -> _refused returns True (137)
        tree.SetBranchStatus("v", 0)
        assert not bulk_v.SupportsBulkRead()
        assert bulk_v.GetBulkEntries(0, TBuffer()) == -1
    finally:
        f.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/cache/__init__.py (line 834)
# ---------------------------------------------------------------------------


def test_tree_perf_stats_warns_when_implicit_mt_is_enabled(tmp_path: Path) -> None:
    path = tmp_path / "perf.root"
    _write_scalar_file(path, "t", [1, 2, 3])
    ROOT.EnableImplicitMT()
    try:
        f = ROOT.TFile(str(path))
        try:
            tree = f.Get("t")
            stats = ROOT.TTreePerfStats("ps", tree)
            assert stats.GetTree() is tree
        finally:
            f.Close()
    finally:
        ROOT.DisableImplicitMT()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/chain.py (553-560, 647, 660-662)
# src/xrdroot/pyroot/trees/core.py (489, 520, 658)
# ---------------------------------------------------------------------------


def test_chain_copy_tree_with_friends_value_at_empty_and_implicit_mt(tmp_path: Path) -> None:
    p1 = tmp_path / "ch1.root"
    pf = tmp_path / "chf.root"
    _write_scalar_file(p1, "t", [1, 2, 3], "x")
    _write_scalar_file(pf, "f", [4, 5, 6], "y")

    empty_chain = ROOT.TChain("t")
    with pytest.raises((KeyError, AttributeError, ValueError, RuntimeError)):
        empty_chain._value_at("x", -1)

    ch = ROOT.TChain("t")
    fr = ROOT.TChain("f")
    try:
        ch.Add(str(p1))
        fr.Add(str(pf))
        ch.LoadTree(0)
        sub = ch.GetTree()
        assert sub.GetCurrentFile() is not None
        assert sub.GetImplicitMT() is False
        ch.SetImplicitMT(True)
        assert sub.GetImplicitMT() is True

        # CopyTree without friends works
        copied = ch.CopyTree("")
        assert copied is not None and copied.GetEntries() == 3

        # CopyTree with friends returns None
        ch.AddFriend(fr, "fr")
        assert ch.CopyTree("") is None
    finally:
        ch.Reset()
        fr.Reset()


def test_tree_get_current_file_returns_none_for_untracked_file(tmp_path: Path) -> None:
    path = tmp_path / "untracked.root"
    _write_scalar_file(path, "t", [1, 2])
    with xrdroot.open_root(path) as raw_file:
        wrapped = wrap(raw_file["t"])
        assert wrapped.GetCurrentFile() is None

    first = ROOT.TFile(str(path))
    f = ROOT.TFile(str(path))
    try:
        assert _file_read_from(f._reading) is f
        assert _file_read_from(first._reading) is first
    finally:
        f.Close()
        first.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/copying.py (lines 884-886)
# ---------------------------------------------------------------------------


def test_copy_tree_subset_handles_zero_branch_tree_preserving_entry_count() -> None:
    tree = ROOT.TTree("empty_cols", "empty_cols")
    tree.Fill()
    tree.Fill()
    tree.Fill()
    sub = subset(tree._backing(), [0, 1, 2], "empty_cols")
    assert len(sub) == 3


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/entrylist.py (line 484)
# ---------------------------------------------------------------------------


def test_event_list_writes_members_to_file(tmp_path: Path) -> None:
    path = tmp_path / "evlist.root"
    f = ROOT.TFile(str(path), "RECREATE")
    try:
        el = ROOT.TEventList("elist", "selected")
        el.Enter(2)
        el.Enter(5)
        el.SetReapplyCut(True)
        members = el._members({"fName": "elist", "fTitle": "selected"})
        assert members["fN"] == 2
        el.Write()
    finally:
        f.Close()

    f2 = ROOT.TFile(str(path))
    try:
        loaded = f2.Get("elist")
        assert loaded is not None
        assert loaded.GetN() == 2
    finally:
        f2.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/friends.py (lines 377-384)
# ---------------------------------------------------------------------------


def test_chain_friends_wraps_backing_without_add_friend_method(tmp_path: Path) -> None:
    p1 = tmp_path / "m1.root"
    p2 = tmp_path / "f1.root"
    p3 = tmp_path / "f2.root"
    _write_scalar_file(p1, "t", [1, 2], "x")
    _write_scalar_file(p2, "f", [10, 20], "y")
    _write_scalar_file(p3, "fi", [1, 2], "x")

    f1 = ROOT.TFile(str(p1))
    f2 = ROOT.TFile(str(p2))
    f3 = ROOT.TFile(str(p3))
    try:
        t1 = f1.Get("t")
        t2 = f2.Get("f")
        t3 = f3.Get("fi")
        t3.BuildIndex("x")
        t1.AddFriend(t2, "fr")
        t1.AddFriend(t3, "fri")
        real_backing = t1._backing()

        class _ReadOnlyBacking:
            def __init__(self, inner: Any) -> None:
                self._inner = inner

            def __len__(self) -> int:
                return len(self._inner)

            def __getattr__(self, name: str) -> Any:
                if name == "add_friend":
                    raise AttributeError(name)
                return getattr(self._inner, name)

            def __getitem__(self, key: str) -> Any:
                return self._inner[key]

        view = t1._chain_friends(_ReadOnlyBacking(real_backing))
        assert list(view["fr.y"].array()) == [10, 20]
    finally:
        f1.Close()
        f2.Close()
        f3.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/layout.py (line 206)
# ---------------------------------------------------------------------------


def test_branch_layout_returns_none_for_unknown_branch() -> None:
    tree = ROOT.TTree("t", "t")
    buf = array.array("i", [1])
    tree.Branch("a", buf, "a/I")
    assert branch_layout(tree._store, "missing") is None


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/processors.py (arc 169->167)
# ---------------------------------------------------------------------------


def test_tree_processor_mt_skips_chain_trees_outside_entries_range(tmp_path: Path) -> None:
    p1 = tmp_path / "pr1.root"
    p2 = tmp_path / "pr2.root"
    _write_scalar_file(p1, "t", [1, 2, 3], "x")
    _write_scalar_file(p2, "t", [4, 5, 6], "x")

    ch = ROOT.TChain("t")
    try:
        ch.Add(str(p1))
        ch.Add(str(p2))
        proc = ROOT.TTreeProcessorMT(ch, 0, (4, 6))
        seen: list[int] = []

        def work(reader: TTreeReader) -> None:
            val = TTreeReaderValue(reader, "x")
            while reader.Next():
                seen.append(int(val.value))

        proc.Process(work)
        assert seen == [5, 6]
    finally:
        ch.Reset()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/reader.py and readerbuffer.py
# ---------------------------------------------------------------------------


def test_reader_leaf_of_branch_skips_nonmatching_siblings_and_aliased_miss(tmp_path: Path) -> None:
    p1 = tmp_path / "r1.root"
    pf = tmp_path / "rf.root"
    f1 = ROOT.TFile(str(p1), "RECREATE")
    try:
        t = ROOT.TTree("t", "t")
        buf = array.array("i", [11, 22])
        t.Branch("pair", buf, "a/I:b/I")
        t.Fill()
        t.Write()
    finally:
        f1.Close()
    _write_scalar_file(pf, "f", [99], "z")

    f_main = ROOT.TFile(str(p1))
    f_fr = ROOT.TFile(str(pf))
    try:
        t = f_main.Get("t")
        fr = f_fr.Get("f")
        t.AddFriend(fr, "fr")
        reader = TTreeReader(t)
        assert reader._read_file() == ""
        val_b = TTreeReaderValue(reader, "pair.b")
        assert reader.Next()
        assert int(val_b.value) == 22

        # Non-matching alias loops through friends and raises KeyError (987->986, 989)
        with pytest.raises(KeyError):
            TTreeReaderValue(reader, "other.z")

        # Unresolved value hits _setup_status (1183), _value (1024), and ProxyRead (1206-1207)
        r_miss = TTreeReader()
        v_miss = TTreeReaderValue(r_miss, "other.z")
        r_miss._proxies_set = True
        assert v_miss.GetSetupStatus() == v_miss.kSetupNotSetup
        r_miss.SetTree(t)
        assert r_miss.Next()
        assert v_miss.ProxyRead() == v_miss.kReadError
    finally:
        f_main.Close()
        f_fr.Close()


def test_reader_empty_notify_buffer_setup_status_and_matched_leaf_keyerror() -> None:
    empty_reader = TTreeReader()
    assert empty_reader._notify() is True
    assert empty_reader._read_file() == ""
    empty_reader._warn_longer_friends()
    orphan = TTreeReaderValue(empty_reader, "x")
    assert orphan._buffer() is None

    # Tree with 0 entries -> kSetupMatchButEntryBeyondEnd (1183)
    tree = ROOT.TTree("t0", "t0")
    buf = array.array("i", [0])
    tree.Branch("x", buf, "x/I")
    r0 = TTreeReader(tree)
    v0 = TTreeReaderValue(r0, "x")
    assert not r0.Next()
    assert v0.GetSetupStatus() == v0.kSetupMatchButEntryBeyondEnd

    # _matched_leaf catching KeyError (1061-1062)
    class _BrokenTree:
        def _branch_at(self, path: str) -> Any:
            return None

        def _leaves(self) -> list[Any]:
            raise KeyError("boom")

        def _leaf_info(self, name: str) -> Any:
            raise KeyError(name)

    assert v0._matched_leaf(_BrokenTree()) is None


def test_reader_friends_indexed_range_longer_and_unbuffered_friend_read(tmp_path: Path) -> None:
    p_main = tmp_path / "rm.root"
    p_fr = tmp_path / "rfr.root"
    with xrdroot.create(p_main) as out:
        t = out.tree("t", {"id": "i4", "s": str})
        for i in range(4):
            t.fill(id=i, s=f"m{i}")
    with xrdroot.create(p_fr) as out:
        t = out.tree("f", {"id": "i4", "label": str})
        for i in range(4):
            t.fill(id=i, label=f"lbl{i}")

    fm = ROOT.TFile(str(p_main))
    ff = ROOT.TFile(str(p_fr))
    try:
        tm = fm.Get("t")
        tf = ff.Get("f")
        tf.BuildIndex("id")
        tm.AddFriend(tf, "fr")

        # Indexed friend + unbuffered string read from friend (592, 609, 1071)
        reader = TTreeReader(tm)
        val_lbl = TTreeReaderValue(reader, "fr.label")
        seen = []
        while reader.Next():
            seen.append(val_lbl.value)
        assert seen == ["lbl0", "lbl1", "lbl2", "lbl3"]

        # Entries range hitting _warn_longer_friends early return (603)
        r_range = TTreeReader(tm)
        r_range.SetEntriesRange(0, 2)
        val_id = TTreeReaderValue(r_range, "id")
        ids = []
        while r_range.Next():
            ids.append(int(val_id.value))
        assert ids == [0, 1]
    finally:
        fm.Close()
        ff.Close()


def test_reader_settled_read_falls_back_when_entry_or_tree_changes() -> None:
    tree = ROOT.TTree("th", "th")
    holder = Cell(0)
    tree.Branch("h", holder, "h/I")
    for i in (10, 20):
        holder.value = i
        tree.Fill()

    reader = TTreeReader(tree)
    vh = TTreeReaderValue(reader, "h")
    with pytest.raises(ValueError):
        vh._value()
    assert reader.Next()
    assert int(vh.__deref__()) == 10
    assert reader.Next()
    assert int(vh.__deref__()) == 20

    assert vh._read is not None
    tree._read_entry = -1
    assert vh._read() is None
    reader._tree = ROOT.TTree("other", "other")
    assert vh._read() is None


def test_reader_settled_read_answers_from_the_leaf_s_block() -> None:
    reloaded: list[int] = []
    fake_buffer = SimpleNamespace(
        entry=7, item=lambda index: 42, reload=lambda entry: reloaded.append(entry)
    )
    fake_tree = SimpleNamespace(_read_entry=7, _value_at=lambda col, e: 42)
    fake_reader = SimpleNamespace(
        _reader=SimpleNamespace(_tree=fake_tree),
        _buffered_for=fake_tree,
        kReadSuccess=0,
        _read_status=-1,
    )
    fn = _settled_read(fake_reader, fake_tree, "h", (int, int), fake_buffer)
    assert fn() == 42
    assert reloaded == []
    assert fake_reader._read_status == 0
    fake_tree._read_entry = 8
    assert fn() == 42
    assert reloaded == [8]
    fake_tree._value_at = lambda col, e: "not this kind"
    fake_buffer.entry, fake_tree._read_entry = 7, 9
    assert fn() is None
    fake_tree._read_entry = -1
    assert fn() is None
    fake_tree._read_entry = 9
    fake_reader._reader = SimpleNamespace(_tree=SimpleNamespace())
    assert fn() is None


def test_reader_caster_readerbuffer_fixed_array_and_direct_matches(tmp_path: Path) -> None:
    path = tmp_path / "caster.root"
    with xrdroot.create(path) as out:
        t = out.tree("t", {"s": "i4", "arr": ("i4", 2)})
        t.fill(s=5, arr=[1, 2])
        t.fill(s=6, arr=[3, 4])

    f = ROOT.TFile(str(path))
    try:
        tf = f.Get("t")
        r2 = TTreeReader(tf)
        v_s = TTreeReaderValue(r2, "s")
        assert r2.Next()
        rb = ReaderBuffer(tf, v_s._leaf, np.dtype("i4"))
        rb.reload(0)
        assert int(rb.peek()) == 5
        arr_leaf = tf._leaf_info("arr")
        rb_arr = ReaderBuffer(tf, arr_leaf, np.dtype("i4"))
        rb_arr.reload(0)
        assert list(rb_arr.peek()) == [1, 2]
        caster = _caster(arr_leaf)
        assert list(caster(np.array([1, 2], dtype=np.int32))) == [1, 2]

        class _DirectOnly:
            def _branch_at(self, path: str) -> Any:
                return None

            def _leaves(self) -> list[Any]:
                return list(tf._leaves())

            def _leaf_info(self, name: str) -> Any:
                return None

        matched_leaf, matches = v_s._matching_leaf(_DirectOnly(), "s")
        assert matched_leaf is not None and len(matches) == 1
    finally:
        f.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/readerfast.py
# ---------------------------------------------------------------------------


def test_tree_reader_fast_handles_missing_and_empty_trees(tmp_path: Path) -> None:
    bare = TTreeReaderFast()
    assert list(bare) == []
    assert bare.GetEntryStatus() == bare.kEntryNoTree
    with pytest.raises(KeyError):
        bare._basket_values("x", 0)
    bare_val = TTreeReaderValueFast(bare, "x")
    with pytest.raises(ValueError):
        bare_val.__deref__()

    empty_path = tmp_path / "fast_empty.root"
    _write_scalar_file(empty_path, "t", [])
    f_empty = ROOT.TFile(str(empty_path))
    try:
        rf_empty = TTreeReaderFast(f_empty.Get("t"))
        assert list(rf_empty) == []
        assert rf_empty.GetEntryStatus() == rf_empty.kEntryNotLoaded
    finally:
        f_empty.Close()


def test_tree_reader_fast_iterates_baskets_caches_and_refuses_wrong_reader(
    tmp_path: Path,
) -> None:
    path = tmp_path / "fast.root"
    f = ROOT.TFile(str(path), "RECREATE")
    try:
        tree = ROOT.TTree("t", "t")
        x = array.array("d", [0.0])
        tree.Branch("x", x, "x/D")
        for i in range(6):
            x[0] = float(i * 10)
            tree.Fill()
            if i == 2:
                tree.FlushBaskets()
        tree.Write()
    finally:
        f.Close()

    f2 = ROOT.TFile(str(path))
    try:
        t2 = f2.Get("t")
        rf = TTreeReaderFast(t2)
        vf = TTreeReaderValueFast(rf, "x")
        assert [float(vf) for _entry in rf] == [0.0, 10.0, 20.0, 30.0, 40.0, 50.0]
        assert rf.GetEntryStatus() == rf.kEntryValid

        rf.SetEntry(5)
        assert float(vf) == 50.0
        rf.SetEntry(4)
        assert float(vf) == 40.0
        rf.SetEntry(0)
        assert float(vf) == 0.0

        with pytest.raises(KeyError):
            rf._basket_values("nope", 0)

        plain_r = TTreeReader(t2)
        wrong_vf = TTreeReaderValueFast(plain_r, "x")
        assert plain_r.Next()
        with pytest.raises(TypeError):
            wrong_vf.__deref__()
    finally:
        f2.Close()


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/reading.py (168, 585)
# ---------------------------------------------------------------------------


def test_reading_in_cluster_out_of_range_and_find_leaf() -> None:
    record = SimpleNamespace(basket_entry=[0, 5])
    assert _in_cluster(record, [0], -1, 5) == []
    assert _in_cluster(record, [0], 2, 5) == []

    tree = ROOT.TTree("t", "t")
    buf = array.array("i", [1])
    tree.Branch("x", buf, "x/I")
    assert tree.FindLeaf("x") is not None


# ---------------------------------------------------------------------------
# src/xrdroot/pyroot/trees/store.py, pyroot/trees/tree.py, wtree.py,
# wbranch.py, wcolumns.py, tree.py, writer.py
# ---------------------------------------------------------------------------


def test_packed_float_column_validates_rows_and_titles() -> None:
    p_fixed = _Packed("pf", "f", 2, 32000, "[0,10,12]")
    assert p_fixed.len_type == 4
    assert p_fixed.title == "pf[2]/f[0,10,12]"
    assert p_fixed.pack_one([1.0, 2.0])[0]
    with pytest.raises(ValueError, match="not a sequence"):
        _row(123, 2, "pf")
    with pytest.raises(ValueError, match="this one has 1"):
        _row([1.0], 2, "pf")
    with pytest.raises(ValueError, match="takes 2 values per entry"):
        p_fixed.pack_many(np.array([1.0, 2.0, 3.0], dtype=np.float32))

    p_part = _Packed("pd", "d", 1, 32000, "", part=("pd", "pd"))
    assert p_part.len_type == 8
    assert p_part.leaf_title == "pd"


def test_packed_float_branches_write_and_extend_cleanly(tmp_path: Path) -> None:
    path = tmp_path / "packed.root"
    f = ROOT.TFile(str(path), "RECREATE")
    try:
        t = ROOT.TTree("t", "t")
        f16 = array.array("f", [0.0])
        d32 = array.array("d", [0.0])
        d32_arr = array.array("d", [0.0, 0.0])
        t.Branch("f16", f16, "f16/f[0,100,12]")
        t.Branch("d32", d32, "d32/d[0,100,20]")
        t.Branch("darr", d32_arr, "darr[2]/d[0,100,20]")
        for i in range(3):
            f16[0] = float(i + 1)
            d32[0] = float(i * 10 + 1)
            d32_arr[0] = float(i + 1)
            d32_arr[1] = float(i + 2)
            t.Fill()
        assert t.GetLeaf("f16").GetTypeName() == "Float16_t"
        assert t.GetLeaf("d32").GetTypeName() == "Double32_t"
        assert t.GetLeaf("f16").ClassName() == "TLeafF16"
        assert t.GetLeaf("d32").ClassName() == "TLeafD32"
        t.Write()
    finally:
        f.Close()

    path2 = tmp_path / "packed_many.root"
    with xrdroot.create(path2) as out:
        wt = out.tree("t", {"a": PackedFloat("f", 1, "[0,10,12]"), "b": PackedFloat("d", 2, "")})
        wt.extend(
            {
                "a": np.array([1.0, 2.0], dtype=np.float32),
                "b": np.array([[1.0, 2.0], [3.0, 4.0]]),
            }
        )


def test_store_helpers_pad_defaults_slice_lists_and_check_lengths() -> None:
    from xrdroot.tree import Jagged

    padded_arr = _with_defaults(np.array([5, 6], dtype=np.int32), 2)
    assert list(padded_arr) == [0, 0, 5, 6]
    jag = Jagged(np.array([7, 8], dtype=np.int32), np.array([0, 2], dtype=np.int64))
    padded_jag = _with_defaults(jag, 1)
    assert [list(row) for row in padded_jag] == [[], [7, 8]]
    assert _with_defaults(["hi"], 2) == ["", "", "hi"]
    assert _with_defaults([[1, 2]], 1) == [[], [1, 2]]
    assert _values_of([1, 2, 3], 1, 2) == [2, 3]
    assert _uniform_length({"a": [], "b": []}) is None
    assert _uniform_length({"a": [1], "b": [1, 2]}) is None


def test_tree_fill_bulk_handles_validation_autoflush_and_ref_branch(tmp_path: Path) -> None:
    path = tmp_path / "bulkfill.root"
    f = ROOT.TFile(str(path), "RECREATE")
    try:
        tb = ROOT.TTree("tb", "tb")
        tb.SetAutoFlush(2)
        assert tb._fill_bulk({"x": [1]}) is None

        rx = Cell(0)
        ry = Cell(0)
        tb.Branch("x", rx, "x/I")
        tb.Branch("y", ry, "y/I")
        assert tb._fill_bulk({"missing": [1, 2]}) is None
        assert tb._fill_bulk({"x": [1], "y": [1, 2]}) is None

        assert tb._fill_bulk({"x": [1, 2, 3], "y": [10, 20, 30]}) is not None
        tb.GetEntry(0)
        tb._store.stop = tb._store.entries
        assert tb._fill_bulk({"x": [4, 5]}) is not None

        if tb._store.live is not None:
            tb._store.live_done = True
            tb._store.advance(tb._store.live._file, ("tb", "tb", "TTree"))

        tb._ref_branch = "ref"
        assert tb._fill_bulk({"x": [6]}) is None
        tb._ref_branch = None
        tb.Write()
    finally:
        f.Close()


def test_std_array_leaf_list_and_io_features_generate_offset_map(tmp_path: Path) -> None:
    assert _named_members(
        SimpleNamespace(a=1, b=2),
        [SimpleNamespace(name="a", code="i"), SimpleNamespace(name="b", code="i")],
    )

    arr = ROOT.std.array["int", 3]()
    arr[0], arr[1], arr[2] = 3, 4, 5
    t_arr = ROOT.TTree("ta", "ta")
    t_arr.Branch("a", arr, "a[3]/I")
    t_arr.Fill()
    assert list(t_arr._backing()["a"].array()[0]) == [3, 4, 5]

    path = tmp_path / "genoffset.root"
    f = ROOT.TFile(str(path), "RECREATE")
    try:
        t = ROOT.TTree("t", "t")
        feats = TIOFeatures()
        feats.Set(ExperimentalEIOFeatures.kGenerateOffsetMap)
        t.SetIOFeatures(feats)
        assert t.GetIOFeatures().GetFeatures() == ExperimentalEIOFeatures.kGenerateOffsetMap

        n = array.array("i", [2])
        vals = array.array("d", [1.5, 2.5, 3.5])
        s = array.array("i", [7])
        obj = ROOT.TH1F("h", "h", 2, 0.0, 2.0)
        t.Branch("s", s, "s/I")
        t.Branch("n", n, "n/I")
        t.Branch("v", vals, "v[n]/D")
        t.Branch("obj", obj, 32000, 0)
        for i in range(3):
            s[0] = i
            n[0] = i + 1
            t.Fill()
        t.Write()
        t._store.closed = True
        assert t.GetIOFeatures().GetFeatures() == ExperimentalEIOFeatures.kGenerateOffsetMap
    finally:
        f.Close()

    f2 = ROOT.TFile(str(path))
    try:
        t2 = f2.Get("t")
        with pytest.raises(TypeError):
            t2._fill_bulk({"s": [1]})
        t2.SetIOFeatures(TIOFeatures(1))
        assert t2.GetIOFeatures().GetFeatures() == 0
        got = [list(row) for row in t2._backing()["v"].array()]
        assert got == [[1.5], [1.5, 2.5], [1.5, 2.5, 3.5]]
    finally:
        f2.Close()


def test_a_tree_s_branch_list_is_roots_to_objarray() -> None:
    """``GetListOfBranches`` and its kin answer ``TObjArray``'s collection surface."""
    tree = ROOT.TTree("t", "t")
    tree.Branch("x", array.array("i", [0]), "x/I")
    listed = tree.GetListOfBranches()
    assert listed.ClassName() == "TObjArray"
    assert listed.GetName() == "TObjArray"
    assert listed.IsFolder() is True
    seen: list[tuple[str, str]] = []
    browser = SimpleNamespace(Add=lambda item, name: seen.append((item.GetName(), name)))
    listed.Browse(browser)
    assert seen == [("x", "x")]
    assert listed.Browse() is None


def test_basket_io_bits_contains_non_string_and_writer_helpers(tmp_path: Path) -> None:
    with pytest.raises(BasketIOFeatures) as exc_info:
        _checked_bits(0b10, 128)
    assert exc_info.value.bits == 2 and exc_info.value.seek == 128

    p_m = tmp_path / "amb_m.root"
    p_a = tmp_path / "amb_a.root"
    p_b = tmp_path / "amb_b.root"
    _write_scalar_file(p_m, "t", [1], "x")
    _write_scalar_file(p_a, "fa", [2], "dup")
    _write_scalar_file(p_b, "fb", [3], "dup")
    with xrdroot.open_root(p_m) as fm, xrdroot.open_root(p_a) as fa, xrdroot.open_root(p_b) as fb:
        tm = fm["t"]
        tm.add_friend(fa["fa"], "a")
        tm.add_friend(fb["fb"], "b")
        assert (123 in tm) is False
        assert ("dup" in tm) is False

    assert _held("NoSuchDonorClass") == ["NoSuchDonorClass"]

    key = ("_test_cov_e2_dup_key",)
    _keep_record(key, b"payload")
    _keep_record(key, b"payload")
