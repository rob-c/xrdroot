"""The first autoflush: how a tree's baskets grow when its written bytes pass
its target.

Every law here is ROOT 6.40's own, read from ``TTree::OptimizeBaskets`` and
measured against the oracle on the tree201 shape (a probe at
``/tmp/t107/i24/grow3.C`` prints the branches' totals and the sizes ROOT grew
them to).  What fires the growth is ``TTree::Fill``'s own check: once the
baskets written so far take more than thirty megabytes compressed, every open
basket goes out, each branch's baskets take the share of the tree the branch
fills, and the tree counts entries rather than bytes from there on.
"""

from __future__ import annotations

import io

import numpy as np

from xrdroot import create, open_root
from xrdroot.pyroot.trees import TTree
from xrdroot.wtree import _grown, _halved, _sized_for, _Variable


def _measured(tot_bytes: int, entries: int) -> _Variable:
    """A counted column with the totals the oracle's tree201 probe measured."""
    column = _Variable("branch", "f", 32000)
    column.tot_bytes = tot_bytes
    column.starts = [entries]
    return column


def test_the_branches_grow_to_their_shares_of_the_tree_at_the_first_autoflush():
    # ROOT's own numbers for the tree201 shape at 21674 entries: the three
    # branches asked for 32000 bytes and were grown to these, exactly.
    columns = [
        _measured(20_858_235, 21674),
        _measured(166_043_579, 21674),
        _measured(66_582_200, 21674),
    ]
    assert _sized_for(columns) == [963_584, 6_461_952, 2_695_168]


def test_a_branch_that_would_take_more_than_ten_megabytes_is_capped_at_the_ceiling():
    # The ceiling is the memory factor scaled: 256000 * 100, the factor being
    # the tree's bytes over what its branches would have taken at their share.
    big = _measured(4_000_000_000, 1_000_000)
    small = _measured(1, 1_000_000)
    assert _sized_for([big, small]) == [25_600_000, 8_000_512]
    assert _grown(big, 2_000_000_000.5, 100.0) == 25_600_000


def test_a_branch_with_no_entries_takes_no_room_for_an_entry():
    # No entries means no size-of-one-entry floor: the share alone, rounded up.
    empty = _measured(1000, 0)
    assert _grown(empty, 1.0, 1.0) == 256_512


def test_a_tree_of_no_branches_keeps_whatever_sizes_it_has():
    assert _sized_for([]) == []


def test_nothing_planned_for_a_column_given_no_entries():
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"}, basket_size=512)
        assert tree._planned(tree._branches[0], (b"", None)) == []


def test_a_fixed_columns_batch_is_halved_by_entries():
    raw = bytes(range(24))
    before, after = _halved((raw, None), 3, 4)
    assert before == (raw[:12], None)
    assert after == (raw[12:], None)


def test_a_counted_columns_batch_is_halved_at_an_entry_boundary():
    raw = b"abcdefgh"
    sizes = np.asarray([3, 5], dtype=np.int64)
    before, after = _halved((raw, sizes), 1, 1)
    assert before == (b"abc", sizes[:1])
    assert after == (b"defgh", sizes[1:])


def test_a_counted_columns_batch_halved_at_its_end_keeps_everything_before():
    raw = b"abcdef"
    sizes = np.asarray([2, 4], dtype=np.int64)
    before, after = _halved((raw, sizes), 2, 1)
    assert before[0] == raw
    assert list(before[1]) == list(sizes)
    assert after[0] == b""
    assert list(after[1]) == []


def _grown_tree(target: int, entries: int = 400) -> bytes:
    """A file whose tree of counted columns crosses a small autoflush target.

    A counted column's baskets carry a table of where each entry begins, so the
    law's cluster term - a cluster of entry offsets beside the data - grows a
    small tree's baskets visibly, the way the real one's grow.
    """
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"}, basket_size=512)
        tree.autoflush = target
        rows = [np.arange((entry * 37) % 40, dtype=np.int16) for entry in range(entries)]
        tree.extend({"v": rows})
    return buf.getvalue()


def _record_of(data: bytes):
    return open_root(io.BytesIO(data))["t"].branches["v"].record


def test_a_batch_that_crosses_the_target_is_poured_in_two_halves():
    # The crossing lands mid-batch, so the batch is cut at the entry whose
    # baskets carry the tree past its target; both halves go out, and every
    # column's open basket closed at the crossing.
    data = _grown_tree(-300)
    record = _record_of(data)
    fired = open_root(io.BytesIO(data))["t"].clustering.auto_flush
    assert len(record.basket_entry) > 3  # several baskets closed before the crossing
    assert record.basket_size != 512  # grown by the law, not left as asked
    assert record.basket_size % 512 == 0  # as ROOT's OptimizeBaskets rounds them
    assert record.basket_size >= fired * 8  # a cluster of entry offsets beside the data


def test_a_fixed_column_grows_too_when_its_baskets_cross_the_target():
    # A fixed column has no table of entry offsets, so only its share of the
    # tree grows it - but its baskets are planned the same way.
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"px": "f"}, title="grown", basket_size=512)
        tree.autoflush = -400
        tree.extend({"px": np.linspace(-1.0, 1.0, 500)})
    read = open_root(io.BytesIO(buf.getvalue()))
    assert 0 < read["t"].clustering.auto_flush <= 500  # the trigger fired
    assert len(read["t"].branches["px"].record.basket_entry) > 3


def test_the_trees_record_says_where_its_first_autoflush_fired():
    # fAutoFlush and fAutoSave: the entry count at which the crossing happened,
    # written in the tree's record as ROOT writes them.
    read = open_root(io.BytesIO(_grown_tree(-300)))
    assert 0 < read["t"].clustering.auto_flush <= 400


def test_a_tree_filled_an_entry_at_a_time_grows_at_the_same_target():
    # The row-at-a-time path checks after every entry, as ROOT's own Fill does.
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"}, basket_size=512)
        tree.autoflush = -300
        for entry in range(400):
            tree.fill(v=np.arange((entry * 37) % 40, dtype=np.int16))
    record = _record_of(buf.getvalue())
    assert record.basket_size != 512
    assert record.basket_size % 512 == 0


def test_a_batch_after_a_part_filled_basket_carries_it_across_the_target():
    # The first batch leaves a basket part filled; the second crosses the
    # target inside it, so the plan has to start from what is already open.
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"}, basket_size=512)
        tree.autoflush = -5000
        tree.extend({"v": [np.arange((entry * 37) % 40, dtype=np.int16) for entry in range(100)]})
        tree.extend({"v": [np.arange((entry * 37) % 40, dtype=np.int16) for entry in range(400)]})
    assert _record_of(buf.getvalue()).basket_size != 512


def test_a_batch_that_never_reaches_a_basket_boundary_never_crosses_the_target():
    # Nothing is planned past a basket that never fills: the batch pours whole.
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"})
        tree.extend({"v": [np.arange(entry % 7, dtype=np.int16) for entry in range(20)]})
    read = open_root(io.BytesIO(buf.getvalue()))
    assert read["t"].clustering.auto_flush < 0  # the byte target, still unfired
    record = read["t"].branches["v"].record
    assert len(record.basket_seek) == 1  # only the tail, sent with the tree


def test_a_plan_whose_last_basket_fills_on_the_batchs_last_entry_ends():
    # The plan walks to the batch's end without a part-filled tail: the last
    # entry completes a basket, and the pour after it has nothing left open.
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"}, basket_size=512)
        tree.autoflush = -30_000_000  # armed, but nothing this small crosses it
        rows = [np.full(40, entry, dtype=np.int16) for entry in range(5)]
        tree.extend({"v": rows})
    read = open_root(io.BytesIO(buf.getvalue()))
    record = read["t"].branches["v"].record
    assert list(record.basket_entry) == [0, 5]  # one basket, closed at the end
    assert read["t"].clustering.auto_flush < 0


def test_a_tree_in_one_basket_per_cluster_mode_never_grows_its_baskets():
    buf = io.BytesIO()
    with create(buf) as out:
        tree = out.tree("t", {"v": ("h", "n")}, counters={"n": "B"}, basket_size=512)
        tree.autoflush = -400
        tree.only_at_cluster = True
        tree.extend({"v": [np.arange((entry * 37) % 40, dtype=np.int16) for entry in range(200)]})
    assert _record_of(buf.getvalue()).basket_size == 512


def test_setautoflush_with_a_negative_count_sets_the_byte_target(capsys):
    # The facade hands the writer ROOT's compressed-byte target, at which its
    # first autoflush fires: the branches grow even though nothing was written,
    # and the live print says the sizes it grew them to.
    ntrack = np.zeros(1, np.int32)
    stat = np.zeros(500, np.int32)
    t = TTree("t3", "Reconst ntuple")
    t.Branch("ntrack", ntrack, "ntrack/I")
    t.Branch("stat", stat, "stat[ntrack]/I")
    t.SetAutoFlush(-2000)
    for entry in range(1000):
        count = (entry * 37) % 500
        ntrack[0] = count
        for n in range(count):
            stat[n] = n % 3
        t.Fill()
    for branch in t.GetListOfBranches():
        branch.Print()
    out = capsys.readouterr().out
    assert "Basket Size=      32000" not in out
    assert "Basket Size=     126464" in out
