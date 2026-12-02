"""What ``TTree::Print`` counts for a circular tree: its one basket, never written.

``TTree::SetCircular`` keeps a tree's entries in memory and its baskets
there with them - ROOT never flushes a circular tree's basket, it moves the
oldest entries out instead - so ``TBranch::GetTotalSize``, which streams the
branch on its own, streams that one basket with it: its class tag, its key
header, its own fields, and its buffer, which holds the key header again
before the values. The key header names the branch and the tree, so each of
their names is counted twice.

``TTree::Print``'s total streams the whole tree in one buffer instead, so a
class seen once is a reference after: each branch after the first names
``TBranch`` in four bytes rather than twelve, a leaf of a class already
streamed saves its class's name, and a basket after the first saves
``TBasket``'s. Every branch in the tree's buffer also carries its own byte
count, and the tree's list of leaves a reference to its leaf.

The arithmetic holds for the branches this writer streams as ROOT does -
one leaf of a fixed number of values - and the counts were measured against
ROOT 6.40's; any other branch keeps the counts of the baskets this writer
would write.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise
from typing import Any, NamedTuple

import numpy as np

from ...tree import Basket
from .layout import BranchInfo
from .live import LiveBranch, LiveElement, LiveLeaf, LiveObject, live_column
from .sizes import Streamed, streamed
from .store import COUNTED, FIXED, SCALAR, Store

__all__ = ["circular", "branch_in_memory", "tree_record", "autoflush_in_memory"]

#: A basket streamed with its branch, less its two copies of the branch's and the tree's
#: names: its byte count and class tag, key header and fields, and the header again.
BASKET_RECORD = 142
#: The tree's own record without its branches, less its name and title.
TREE_RECORD = 267
#: A branch in the tree's list: its byte count, and the tree's reference to its leaf.
IN_LIST = 8
#: The class tag naming ``TBranch`` the first time, and a reference to it after.
BRANCH_TAG, BRANCH_REFERENCE = 12, 4
#: What a basket after the first saves: ``TBasket``'s name, and its string's length.
BASKET_NAME = len("TBasket") + 1


def _plain(branch: BranchInfo) -> bool:
    """Whether the branch is one leaf of a fixed number of values, as ROOT's circular ones."""
    if len(branch.leaves) != 1:
        return False
    leaf = branch.leaves[0]
    return leaf.counter is None and not leaf.text and not leaf.vector


def circular(branches: Sequence[BranchInfo], tree: str, store: Store) -> list[BranchInfo]:
    """The branches of a circular tree as ROOT counts them, each with its basket in memory."""
    return [
        branch_in_memory(branch, tree, store.slots[branch.leaves[0].name].dtype.itemsize)
        for branch in branches
    ]


def branch_in_memory(branch: BranchInfo, tree: str, itemsize: int) -> BranchInfo:
    """The branch as a circular tree holds it: its values and one basket, all in memory."""
    if not _plain(branch):
        return branch
    leaf = branch.leaves[0]
    values = branch.entries * leaf.size * itemsize
    basket = BASKET_RECORD + 2 * len(branch.name) + 2 * len(tree) if branch.entries else 0
    record = Streamed(
        branch.name,
        branch.title,
        leaf.name,
        leaf.title.split("/")[0],  # ROOT's leaf is titled by its leaf list, less the type
        leaf.classname,
        leaf.typename.startswith("U"),
        leaf.size,
        None,
        1,
    )
    return branch._replace(tot_bytes=values + basket, streamed=streamed(record))


def tree_record(name: str, title: str, branches: Sequence[BranchInfo]) -> int | None:
    """What the tree adds to its branches' bytes, streamed in one buffer; None if unknown.

    ``branch_in_memory`` counts the basket in a branch's total bytes and its
    record apart, the two added being what ``GetTotalSize`` says; this is
    every record, the tree's own among them, as the tree's buffer holds them.
    """
    if not all(_plain(branch) for branch in branches):
        return None
    total = TREE_RECORD + len(name) + len(title)
    classes: set[str] = set()
    baskets = 0
    for at, branch in enumerate(branches):
        total += IN_LIST + (BRANCH_REFERENCE if at else BRANCH_TAG) + branch.streamed
        leaf = branch.leaves[0].classname
        total -= len(leaf) + 1 if leaf in classes else 0
        classes.add(leaf)
        if branch.entries:
            total -= BASKET_NAME if baskets else 0
            baskets += 1
    return total


#: A basket's key as its own buffer holds it: the key header, the three strings,
#: and nothing of the fields the file's copy carries.
IN_MEMORY_KEY = 44

#: A basket's key on file: the header, the three strings, and the nineteen
#: bytes of TBasket fields ROOT keeps in the key rather than the object.
ON_FILE_KEY = 63

#: The overhead of a basket's object on file beyond its values: its key, and
#: the offset table's head and the two lengths the counted kind adds.
BASKET_ON_FILE_FIXED = 8
BASKET_ON_FILE_COUNTED = 8


def autoflush_in_memory(
    branches: Sequence[BranchInfo], tree: str, store: Any, stats: Any = None
) -> tuple[list[BranchInfo], list[Any] | None]:
    """The branches as the fill session holds them, and their live descriptions.

    ROOT writes a branch's baskets to the open file while it fills, whenever a
    basket's buffer has grown past its target size, and the last one stays in
    memory with its buffer whole.  What a basket cost is its object and its key
    on file; what the branch's ``GetTotalSize`` says is a stream of the branch
    with the open basket riding in it.  The descriptions this hands back are
    the same branches as :mod:`.live` streams them, one per branch when every
    branch has one - the tree's own record is streamed from those - and
    ``None`` the moment a branch is beyond the model.  ``stats`` is the tree as
    written to memory and read back, whose records hold what a branch of
    objects' baskets took - ROOT's own layout, which this writer makes.
    """
    counting = {
        branch.leaves[0].counter
        for branch in branches
        if _countable(branch) and branch.leaves[0].counter
    }
    described = [
        _described_element(branch, stats)
        if _whole_element(branch)
        else _described_object(branch, stats)
        if _whole_objects(branch)
        else _described(branch, tree, store, branch.leaves[0].name in counting)
        if _countable(branch)
        else None
        for branch in branches
    ]
    return _remade(described, branches, tree)


def _remade(
    described: Sequence[tuple[Any, Any] | None],
    branches: Sequence[BranchInfo],
    tree: str,
) -> tuple[list[BranchInfo], list[Any] | None]:
    """The branches with their live columns, and the descriptions the tree can stream.

    Every branch that was described gets the column :func:`live_column` measures
    for it; the descriptions come back whole only when every branch has one,
    because the tree's record is one stream that either holds them all or none.
    """
    lives = [pair[1] for pair in described if pair is not None]
    made = [
        pair[0]._replace(streamed=live_column(pair[1], tree, _counters(lives)))
        if pair is not None
        else branch
        for pair, branch in zip(described, branches, strict=True)
    ]
    every = lives if lives and len(lives) == len(branches) else None
    return made, every


def _counters(lives: Sequence[Any]) -> dict[str, LiveLeaf]:
    """The counting leaves among the descriptions, for the columns that count by one.

    A branch of whole objects has no leaf that another branch counts by, so
    its description is passed over here.
    """
    return {
        live.leaf.name: live.leaf for live in lives if isinstance(live, LiveBranch)
    }


def _countable(branch: Any) -> bool:
    return (
        not branch.children
        and len(branch.leaves) == 1
        and not branch.leaves[0].text
        and not branch.leaves[0].vector
    )


def _whole_objects(branch: Any) -> bool:
    """Whether the branch is one of whole objects, unsplit, as a clones array is."""
    return (
        not branch.children
        and len(branch.leaves) == 1
        and branch.leaves[0].classname == "TLeafObject"
    )


def _whole_element(branch: Any) -> bool:
    """Whether the branch is a class description's whole objects, as a histogram's is."""
    return (
        not branch.children
        and len(branch.leaves) == 1
        and branch.leaves[0].classname == "TLeafElement"
    )


def _described_object(branch: Any, stats: Any) -> tuple[Any, LiveObject] | None:
    """A branch of whole objects as the fill session holds it, from what it wrote.

    The tree as written to memory holds the branch's baskets in ROOT's own
    layout - this writer makes the same boundaries ROOT's fill would - so the
    record it read back says what flushing cost and what the last basket, still
    open in the session, holds: everything but its object and key are the live
    totals, and its entries' offsets are the open basket's own.
    """
    held = _open_basket(branch, stats)
    if held is None:
        return None
    live = held.facts
    made = branch._replace(
        tot_bytes=live.tot_bytes,
        zip_bytes=live.zip_bytes,
        baskets=live.flushed,
        basket_size=live.basket_size,
        streamed=0,
    )
    return made, LiveObject(branch.name, branch.leaves[0].title, *live)


def _described_element(branch: Any, stats: Any) -> tuple[Any, LiveElement] | None:
    """A branch of a class description's whole objects, as the fill holds it.

    What the record read back says of the held class - the name, whose member
    this branch is, the checksum and the class's version - is beside the same
    live totals every branch of whole objects carries; the leaf's type and
    identity are the ones ROOT's own whole-object leaf carries, from the probe
    of its live record (``probes-i22/t201asv.root``).
    """
    held = _open_basket(branch, stats)
    if held is None:
        return None
    _parent, clones, checksum, cversion, fid, btype, stype, maximum = held.record.element
    live = held.facts
    made = branch._replace(
        tot_bytes=live.tot_bytes,
        zip_bytes=live.zip_bytes,
        baskets=live.flushed,
        basket_size=live.basket_size,
        streamed=0,
    )
    return made, LiveElement(
        branch.name,
        branch.leaves[0].typename,
        *live,
        clones=clones,
        checksum=checksum,
        cversion=cversion,
        fid=fid,
        btype=btype,
        stype=stype,
        maximum=maximum,
    )


class LiveFacts(NamedTuple):
    """What every branch of whole objects shares mid-fill, from its last write."""

    entries: int
    tot_bytes: int
    zip_bytes: int
    flushed: int
    starts: tuple[int, ...]
    sizes: tuple[int, ...]
    open_entries: int
    open_bytes: int
    offsets: tuple[int, ...]
    compress: int
    basket_size: int
    entry_offset_len: int


class OpenBasket(NamedTuple):
    """The record a branch last wrote to memory, and the live facts it gives."""

    record: Any
    facts: LiveFacts


def _open_basket(branch: Any, stats: Any) -> OpenBasket | None:
    """The live facts of a branch of whole objects: what flushing cost, what the open basket holds.

    The tree as written to memory holds the branch's baskets in ROOT's own
    layout - this writer makes the same boundaries ROOT's fill would - so the
    record it read back says what flushing cost and what the last basket, still
    open in the session, holds: everything but its object and key are the live
    totals, and its entries' offsets are the open basket's own.
    """
    if stats is None:
        return None
    held = stats.branches.get(branch.name)
    if held is None:
        return None
    record = held.record
    if not record.basket_seek:
        return None
    source = held._source
    raw = source.read(record.basket_seek[-1], record.basket_bytes[-1])
    basket = Basket.parsed(raw, True)
    last = _basket_key_sizes(source, record.basket_seek[-1])
    if last is None:
        return None
    flushed = len(record.basket_seek) - 1
    return OpenBasket(
        record,
        LiveFacts(
            record.entries,
            record.tot_bytes - (last[0] + last[1]),
            record.zip_bytes - record.basket_bytes[-1],
            flushed,
            tuple(record.basket_entry[: flushed + 1]),
            tuple(record.basket_bytes[:flushed]),
            basket.nevbuf,
            basket.last - basket.keylen,
            tuple(basket.offsets[: basket.nevbuf]),
            record.compress,
            record.basket_size,
            _offset_len(record.basket_entry, flushed),
        ),
    )


def _offset_len(entries: Sequence[int], flushed: int) -> int:
    """The entry-offset table's size, as ROOT's fill keeps re-assigning it.

    A branch of objects starts with a table of 1000 bytes, and every basket it
    flushes sets the table's size from its own entry count: shrunk to four
    bytes an entry when the basket held fewer than the table had room for, or
    doubled when it overran it - ``TBranch::WriteBasketImpl``'s two clauses.
    """
    length = 1000
    starts = list(entries[: flushed + 1])
    for low, high in pairwise(starts):
        count = high - low
        if length > 10 and 4 * count < length:
            length = 4 * count if count >= 3 else 10
        elif count > length:
            length = 2 * count
    return length


def _basket_key_sizes(source: Any, seek: int) -> tuple[int, int] | None:
    """The object and key sizes of the basket record at ``seek``, from its key."""
    from ...buffer import Buffer
    from ...file import Key

    try:
        key = Key(Buffer(source.read(seek, 128)))
    except Exception:
        return None
    return int(key.objlen), int(key.keylen)


def _described(
    branch: Any, tree: str, store: Any, isrange: bool
) -> tuple[Any, LiveBranch] | None:
    """One countable branch as the fill session holds it, and as ``.live`` streams it.

    The emulation ROOT's own fill loop performs: baskets closed by size, the
    last open in memory.  Its tot bytes are every flushed basket's object and
    key; the description carries the same facts for the streamer.  ``None`` if
    the branch's values are not ones the emulation can follow.
    """
    leaf = branch.leaves[0]
    slot = store.slots.get(leaf.name)
    if slot is None or slot.kind not in (SCALAR, FIXED, COUNTED):
        return None
    counted = _entry_bytes(leaf, slot, store)
    if counted is None:
        return None
    buffer_key = IN_MEMORY_KEY + len(branch.name) + len(tree)
    keylen = ON_FILE_KEY + len(branch.name) + len(tree)
    limit = store.basket_sizes.get(branch.name) or 32000
    bounds = _baskets(counted, buffer_key, limit, store.entries)
    tot, zipped, sizes = _account(counted, bounds, keylen, leaf.counter)
    low = bounds[-1][1] if bounds else 0
    open_entries = store.entries - low
    open_bytes = int(counted[low:].sum())
    offsets = (
        tuple(int(each) + keylen for each in np.cumsum(counted[low:]))
        if leaf.counter
        else ()
    )
    live = LiveBranch(
        branch.name,
        branch.title,
        _live_leaf(branch, store, isrange),
        store.entries,
        tot,
        zipped,
        len(bounds),
        (0, *(high for _, high in bounds)),
        tuple(sizes),
        open_entries,
        open_bytes,
        offsets,
        b"\x00" * open_bytes,
    )
    made = branch._replace(tot_bytes=tot, zip_bytes=zipped, baskets=len(bounds), streamed=0)
    return made, live


def _account(
    counted: Any, bounds: list[tuple[int, int]], keylen: int, counter: str | None
) -> tuple[int, int, list[int]]:
    """What every flushed basket costs: the tree's two byte totals and their sizes.

    A basket's object on file holds its values, and the counted kind the head
    of the offset table and an offset per entry as well; its key is the rest.
    """
    tot = zipped = 0
    sizes: list[int] = []
    for low, high in bounds:
        values = int(counted[low:high].sum())
        entries = high - low
        objlen = values + (BASKET_ON_FILE_COUNTED + 4 * entries if counter else 0)
        tot += objlen + keylen
        zipped += objlen
        sizes.append(objlen + keylen)
    return tot, zipped, sizes


def _live_leaf(branch: Any, store: Any, isrange: bool) -> LiveLeaf:
    """The branch's leaf for the live stream: its shape, and a counter's range.

    A leaf another branch counts by keeps its maximum - the largest value it
    has held - which its record carries.
    """
    leaf = branch.leaves[0]
    slot = store.slots.get(leaf.name)
    itemsize = slot.itemsize if slot is not None else 4
    maximum = 0
    if isrange and slot is not None:
        slot.seal()
        try:
            held = np.concatenate([np.asarray(chunk).ravel() for chunk in slot.chunks])
            maximum = int(held.max())
        except ValueError:
            maximum = 0
    return LiveLeaf(
        leaf.name,
        leaf.title.split("/")[0],
        leaf.classname,
        itemsize,
        leaf.size,
        leaf.typename.startswith("U"),
        leaf.counter,
        isrange,
        maximum,
    )


def _entry_bytes(leaf: Any, slot: Any, store: Any) -> Any:
    """The bytes each entry adds to the branch's basket, or None if they are not known.

    A leaf of its own size is a constant; a counted one follows the counter's
    own values, which the counter's slot has kept.
    """
    if leaf.counter is None:
        slot.seal()
        return np.full(store.entries, slot.size * slot.itemsize, dtype=np.int64)
    counter = store.slots.get(leaf.counter)
    if counter is None:
        return None
    counter.seal()
    try:
        counts = np.concatenate(
            [np.asarray(chunk, dtype=np.int64).ravel() for chunk in counter.chunks]
        )
    except ValueError:
        return None
    if len(counts) != store.entries:
        return None
    return counts * (slot.size * slot.itemsize)


def _baskets(each: Any, key: int, limit: int, entries: int) -> list[tuple[int, int]]:
    """Where ROOT closes a basket: after the entry that makes the buffer reach its target.

    The buffer holds the key and the values, and the entry counts twice over -
    once in the offset table ROOT counts on both sides of the check - so the
    rule, from ``TBranch::FillImpl`` and pinned on every oracle boundary, is:
    close after the entry whose buffer, offsets and own bytes together first
    reach the target size.
    """
    bounds: list[tuple[int, int]] = []
    at = 0
    while at < entries:
        buffer = key + np.cumsum(each[at:]) + 8 * np.arange(1, entries - at + 1) + each[at:]
        reached = np.nonzero(buffer >= limit)[0]
        if not len(reached):
            break
        end = at + int(reached[0]) + 1
        bounds.append((at, end))
        at = end
    return bounds
