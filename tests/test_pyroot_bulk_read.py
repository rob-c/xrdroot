"""``TBranch::GetBulkRead``: a basket's entries read whole, and the bytes a caller walks.

``GetBulkEntries`` hands back the basket's entries in the machine's own byte order, so an
element of the buffer is the number the file wrote; ``GetEntriesSerialized`` hands back the
bytes as the file wrote them, which a caller deserialises with ``frombuf``. Both are counts
of entries, and both answer a negative number for a branch or an entry ROOT refuses.

The tree here is written the way ``BulkApi.cxx`` writes one - a plain number a branch, its
baskets left small so that a basket holds a handful of entries - and read back through
``wrap``, which is what ``TFile::Get`` answers.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
from xrdroot.pyroot.trees import TTree, frombuf, wrap

ENTRIES = 40
#: A basket of eight floats, so that the tree on file is a run of baskets to walk.
BASKET = 32


def _written(t: TTree) -> TTree:
    """Fill ``t`` with the numbers 0..ENTRIES and answer it: what every test reads."""
    value = np.zeros(1, "f")
    t.Branch("px", value, BASKET, 1)
    for i in range(ENTRIES):
        value[0] = i
        t.Fill()
    return t


@pytest.fixture
def tree(tmp_path):
    out = tmp_path / "bulk.root"
    with xrdroot.create(str(out)) as f:
        t = _written(TTree("t", "for a bulk read"))
        t.SetDirectory(f)
        t.Write()
    with xrdroot.open_root(str(out)) as f:
        yield wrap(f["t"])


@pytest.fixture
def buffer():
    from xrdroot.pyroot.core.buffers import TBufferFile

    return TBufferFile(1, 32 * 1024)


def test_a_basket_read_in_bulk_reads_its_entries_in_the_machine_s_own_order(tree, buffer):
    bulk = tree.GetBranch("px").GetBulkRead()
    assert bulk.SupportsBulkRead()
    read = 0
    while (count := bulk.GetBulkEntries(read, buffer)) > 0:
        held = buffer.GetCurrent()
        assert held.tolist() == [float(read + i) for i in range(count)]
        read += count
    assert read == ENTRIES


def test_a_basket_read_serialized_holds_the_file_s_numbers_and_frombuf_leaves_them(
    tree, buffer
):
    """The point of the serialized read: the bytes are the file's, unswapped.

    Reading an element of the buffer already answers what the file wrote, so ``frombuf`` -
    which a caller makes for every entry - has nothing to convert and says so at once.
    """
    bulk = tree.GetBranch("px").GetBulkRead()
    assert bulk.GetEntriesSerialized(0, buffer) > 0
    held = buffer.GetCurrent()
    assert not held.dtype.isnative  # the file's order, which is not this machine's
    before = held[3]
    frombuf(None, held[3:])
    assert held[3] == before == 3.0


def test_frombuf_swaps_a_number_of_a_buffer_that_is_the_machine_s_own(tree, buffer):
    """A buffer holding the file's bytes read as this machine's numbers is what ``frombuf``
    converts: the number it held before is not the file's, and the one after it is."""
    bulk = tree.GetBranch("px").GetBulkRead()
    assert bulk.GetEntriesSerialized(0, buffer) > 0
    entries = np.frombuffer(bytearray(buffer._data[buffer._pos :]), dtype="<f4")
    before = entries[5]
    frombuf(None, entries[5:])
    assert before != 5.0 and entries[5] == 5.0


def test_a_branch_read_in_bulk_is_one_object_per_branch(tree):
    """``fBulk`` on ``TBranch``: the branch answers the same reader every time it is asked."""
    branch = tree.GetBranch("px")
    assert branch.GetBulkRead() is branch.GetBulkRead()


def test_an_entry_that_is_not_a_basket_s_first_is_refused(tree, buffer):
    bulk = tree.GetBranch("px").GetBulkRead()
    assert bulk.GetBulkEntries(1, buffer) == -1  # "only from full clusters"


def test_a_branch_of_a_container_has_no_bulk_read(tree, buffer):
    from xrdroot.pyroot.stl import std

    held = std.vector["int"]()
    other = TTree("v", "a container")
    other.Branch("v", held, BASKET, 1)
    held.assign([1, 2])
    other.Fill()
    branch = other.GetBranch("v")
    assert not branch.GetBulkRead().SupportsBulkRead()
    assert branch.GetBulkRead().GetBulkEntries(0, buffer) == -1
    assert branch.GetBulkRead().GetEntriesSerialized(0, buffer) == -1


def test_every_entry_is_read_once_and_the_walk_stops_at_the_last(tree, buffer):
    """The count is the basket's own, so a walk that adds up what it was given ends on the
    tree's entry count - and the read after it answers nothing, which is where a loop stops."""
    bulk = tree.GetBranch("px").GetBulkRead()
    read, baskets = 0, 0
    while (count := bulk.GetBulkEntries(read, buffer)) > 0:
        read += count
        baskets += 1
    assert read == ENTRIES and baskets >= 1
    assert bulk.GetBulkEntries(ENTRIES, buffer) < 0  # past the last basket: nothing to read
