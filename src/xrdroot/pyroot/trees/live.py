"""The live record of a tree mid-fill, streamed as ROOT 6.40 streams it.

``TTree::AutoSave``, called while a tree is still being filled, writes the
tree's record with the open basket of every branch riding inside it - and
that record is the ground truth for every number ``TTree::Print`` says
before ``Write``: each branch's ``Total Size`` column is its own record
streamed into a scratch buffer (``TBranch::GetTotalSize``), and the
header's total is this whole record plus the file key's length.  Rather
than model that arithmetic with fitted constants, the whole record is
streamed here, byte for byte as the oracle writes it, and measured: a
class named a second time is a reference (the :class:`Measuring` buffer
does that), a leaf another counts by is the one object referred to rather
than streamed again, and the open basket rides in the branch's list of
baskets with its whole buffer inline - its key twice over, since the
buffer's own bytes begin with the header-only copy of the key the basket
would take on file.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Sequence
from typing import NamedTuple

from ...wbranch import OBJECT_BITS, WHOLE_BITS
from ...wmeasure import MAP_OFFSET, Measuring, version
from ...writer import BITS
from ...wtree import (
    ATTRIBUTE_VERSION,
    AUTO_FLUSH,
    AUTO_SAVE,
    BRANCH_BITS,
    BRANCH_VERSION,
    ESTIMATE,
    FILL_STYLE,
    MAX_ENTRIES,
    MIN_BASKETS,
    OFFSET_LEN,
    OWNER_BIT,
    SCAN_FIELD,
    TREE_BITS,
    TREE_VERSION,
    WEIGHT,
    _attributes,
    _cluster_arrays,
    _objarray,
    _table,
)

__all__ = ["LiveLeaf", "LiveBranch", "LiveObject", "live_column", "live_record"]

#: The datime a key carries while its basket is still in memory: ROOT's own value,
#: the same one in every probe across sessions, so it is reproduced rather than guessed.
LIVE_DATIME = 0x9C421000

#: The key of a basket in memory is the file key's shape - version 1004, so its
#: two seek points are eight bytes each.
BASKET_KEY_VERSION = 1004

#: What the header-only copy of the key, the one a basket's buffer begins with,
#: says its own length is: ROOT's constant for a branch of numbers, whatever
#: the names; a branch of objects' copy says the file key's own length.
INNER_KEYLEN = 29


def _inner_keylen(name: str, tree: str, objects: bool) -> int:
    """The length a basket's header-only key copy claims for itself."""
    return 63 + len(name) + len(tree) if objects else INNER_KEYLEN

#: The record versions ROOT 6.40 streams a ``TBranchElement`` and its leaf at.
ELEMENT_VERSION, LEAF_ELEMENT_VERSION = 10, 1

#: The record versions ROOT 6.40 streams a basket and a leaf's two records at.
BASKET_RECORD_VERSION, LEAF_VERSION, SUBLEAF_VERSION = 3, 2, 1

#: A big-endian double, for the limits a leaf of doubles carries.
_F64 = struct.Struct(">d")

#: One big-endian integer, for the offset table a counted basket carries.
_I32 = struct.Struct(">i")
_I64 = struct.Struct(">q")


class LiveLeaf(NamedTuple):
    """One leaf of a branch being filled, as far as its record's bytes go."""

    name: str
    title: str
    classname: str
    itemsize: int
    size: int
    unsigned: bool
    #: A leaf another leaf counts by: its name here, ``None`` for one of its own size.
    counter: str | None
    #: Whether this leaf counts another branch's: ROOT keeps such a leaf's range
    #: and its maximum, and its record says so.
    isrange: bool = False
    #: The largest value a counting leaf has held, which its record carries.
    maximum: int = 0


class LiveBranch(NamedTuple):
    """One branch of a tree mid-fill: its record's shape, its baskets, its open one."""

    name: str
    title: str
    leaf: LiveLeaf
    entries: int
    tot_bytes: int
    zip_bytes: int
    #: How many baskets were flushed to the file while filling.
    flushed: int
    #: Where each flushed basket's entries start, and the bytes each takes on file.
    starts: tuple[int, ...]
    sizes: tuple[int, ...]
    #: The open basket: how many entries it holds, the bytes of their values, and
    #: where each entry starts inside it (the counted kind only).
    open_entries: int
    open_bytes: int
    offsets: tuple[int, ...]
    #: The values themselves, or bytes of the same length when only a length is asked.
    values: bytes
    compress: int = 101
    basket_size: int = 32000
    #: The offset table's target length: ROOT's default for a branch of a counted leaf.
    entry_offset_len: int = OFFSET_LEN


class LiveObject(NamedTuple):
    """A branch of whole objects mid-fill, as its record's bytes go.

    A ``TBranchObject`` is a plain branch's record with the held class's name
    after the file name, and its leaf a ``TLeafObject`` titled by that class.
    Its baskets hold one object stream per entry with an offset each, like a
    counted branch's; the last basket stays open while the tree fills.
    """

    name: str
    #: The class the branch holds, its record's last string: ``TClonesArray``.
    classname: str
    entries: int
    tot_bytes: int
    zip_bytes: int
    #: How many baskets were flushed to the file while filling.
    flushed: int
    #: Where each flushed basket's entries start, and the bytes each took on file.
    starts: tuple[int, ...]
    sizes: tuple[int, ...]
    #: The open basket: how many entries it holds, the bytes of their values, and
    #: where each entry starts inside it.
    open_entries: int
    open_bytes: int
    offsets: tuple[int, ...]
    compress: int = 101
    basket_size: int = 32000
    entry_offset_len: int = OFFSET_LEN


class LiveElement(NamedTuple):
    """A branch of whole objects a class description streams, mid-fill.

    A ``TBranchElement`` of no member at all - ``fID`` -1 - is the same plain
    branch's record with the held class's description after the file name: the
    class's name, whose member this is, the checksum and the class's version,
    then the member's identity and how it streams.  Its leaf is a
    ``TLeafElement``, which carries the same identity of its own.
    """

    name: str
    #: The class the branch holds, whose description follows the record.
    classname: str
    entries: int
    tot_bytes: int
    zip_bytes: int
    #: How many baskets were flushed to the file while filling.
    flushed: int
    starts: tuple[int, ...]
    sizes: tuple[int, ...]
    open_entries: int
    open_bytes: int
    offsets: tuple[int, ...]
    compress: int = 101
    basket_size: int = 32000
    entry_offset_len: int = OFFSET_LEN
    parent: str = ""
    clones: str = ""
    checksum: int = 0
    #: The version of the class the record names, as the description gives it.
    cversion: int = 0
    #: Which member this branch is (-1 for none) and how it streams: ROOT's fID,
    #: fType, fStreamerType and fMaximum.
    fid: int = -1
    btype: int = 0
    stype: int = -1
    maximum: int = 0
    #: The leaf's own type and identity: the element's, again.
    lentype: int = 0
    leaffid: int = -1
    leafftype: int = -1


def _basket_key(buf: Measuring, keylen: int, objlen: int, name: str, tree: str) -> None:
    """A basket's key in memory: the file key's shape, every place-holding field zero.

    ``objlen`` is what the key's own length leaves of the buffer the basket was
    made with; the name and title are the branch's and the tree's.
    """
    buf.i32(0)
    buf.u16(BASKET_KEY_VERSION)
    buf.i32(objlen)
    buf.u32(LIVE_DATIME)
    buf.i16(keylen)
    buf.i16(0)
    buf.i64(0)
    buf.i64(0)
    buf.string("TBasket")
    buf.string(name)
    buf.string(tree)


class _HeldBasket(NamedTuple):
    """The open basket of any branch, in the terms its stream needs.

    ``counted`` says whether the offset table follows the basket's fields:
    a counted leaf's branch and a branch of objects both carry one, a branch of
    one plain number does not.
    """

    name: str
    basket_size: int
    entry_offset_len: int
    counted: bool
    nevsize: int
    open_entries: int
    open_bytes: int
    offsets: tuple[int, ...]
    values: bytes
    inner_keylen: int = INNER_KEYLEN


def _live_basket(buf: Measuring, held: _HeldBasket, tree: str) -> None:
    """The open basket, riding in the branch's list with its whole buffer inline.

    Its object tag names ``TBasket`` the first time and refers back after; its
    key is the file key's shape; and its buffer - ``fLast`` bytes - begins with
    the header-only copy of the key and then the values.
    """
    keylen = 63 + len(held.name) + len(tree)
    at = buf.tag("TBasket")
    _basket_key(buf, keylen, held.basket_size - keylen, held.name, tree)
    buf.i16(BASKET_RECORD_VERSION)
    buf.i32(held.basket_size)
    buf.i32(held.nevsize)
    buf.i32(held.open_entries)
    buf.i32(keylen + held.open_bytes)
    buf.u8(11 if held.counted else 12)
    if held.counted:
        buf.i32(len(held.offsets))
        buf.raw(b"".join(_I32.pack(at) for at in held.offsets))
    _basket_key(buf, held.inner_keylen, 0, held.name, tree)
    buf.i16(BASKET_RECORD_VERSION)
    buf.i32(held.basket_size)
    buf.i32(held.entry_offset_len if held.counted else 0)
    buf.i32(0)
    buf.i32(0)
    buf.u8(0)
    buf.raw(held.values)
    buf.end(at)


def _leaf_limits(buf: Measuring, leaf: LiveLeaf) -> None:
    """The leaf's minimum and maximum, as wide as its own values are.

    A leaf of doubles carries the two as doubles; every other leaf ROOT streams
    here holds numbers that fit the integer pair.
    """
    if leaf.classname == "TLeafD":
        buf.raw(_F64.pack(0.0))
        buf.raw(_F64.pack(float(leaf.maximum)))
    else:
        buf.i32(0)
        buf.i32(leaf.maximum)


def _object_leaf(buf: Measuring, held: LiveObject | LiveElement) -> int:
    """The branch's one ``TLeafObject``, titled by the class the branch holds.

    Its record carries no limits - it holds objects, not numbers - and the one
    byte before its outer end is the class's own, ROOT's streamer leaves it.
    """
    at = buf.tag("TLeafObject")
    outer = buf.start(4)
    inner = buf.start(LEAF_VERSION)
    buf.named(held.name, held.classname)
    buf.i32(1)
    buf.i32(4)
    buf.i32(0)
    buf.u8(0)
    buf.u8(0)
    buf.u32(0)
    buf.end(inner)
    buf.u8(0)
    buf.end(outer)
    buf.end(at)
    return at


def _leaf_record(buf: Measuring, leaf: LiveLeaf, count: int) -> None:
    """A leaf's two records and their members; a counting leaf's range rides in."""
    outer = buf.start(SUBLEAF_VERSION)
    inner = buf.start(LEAF_VERSION)
    buf.named(leaf.name, leaf.title)
    buf.i32(leaf.size)
    buf.i32(leaf.itemsize)
    buf.i32(0)
    buf.u8(int(leaf.isrange))
    buf.u8(int(leaf.unsigned))
    buf.u32(count)
    buf.end(inner)
    _leaf_limits(buf, leaf)
    buf.end(outer)


def _counter_at_pointer(buf: Measuring, leaf: LiveLeaf) -> None:
    """A counting leaf at the pointer of the leaf it counts: an object of its own.

    Streamed where the counted leaf's ``fLeafCount`` field is, it is an item
    like any other: its tag names its class the first time and refers back to
    it after, and its record follows.  Its class is the counted leaf's, which
    has just named it, so what is written is the reference.
    """
    at = buf.tag(leaf.classname)
    _leaf_record(buf, leaf, 0)
    buf.end(at)


def _leaf_pointing(buf: Measuring, leaf: LiveLeaf, counter: LiveLeaf) -> None:
    """A counted leaf's record with its counter riding at the pointer to it.

    A branch's own column holds the counter nowhere else, so the leaf says its
    class and the counter follows as the object the pointer leads to.
    """
    outer = buf.start(SUBLEAF_VERSION)
    inner = buf.start(LEAF_VERSION)
    buf.named(leaf.name, leaf.title)
    buf.i32(leaf.size)
    buf.i32(leaf.itemsize)
    buf.i32(0)
    buf.u8(int(leaf.isrange))
    buf.u8(int(leaf.unsigned))
    _counter_at_pointer(buf, counter)
    buf.end(inner)
    _leaf_limits(buf, leaf)
    buf.end(outer)


def _leaves_list(
    buf: Measuring, branch: LiveBranch, count: int, column: bool, counter: LiveLeaf | None
) -> int:
    """The branch's list of leaves: its one leaf, with what it counts by in place.

    In the tree's own record the leaf's pointer is a reference to the one
    object the counter is; in a branch's column, where the counter is nowhere
    else in the buffer, it is streamed whole at the pointer - so the counter
    leaf itself has to be at hand, as it is another branch's.
    """
    leaves = _objarray(buf, 1)
    at = buf.tag(branch.leaf.classname)
    if column and branch.leaf.counter is not None and counter is not None:
        _leaf_pointing(buf, branch.leaf, counter)
    else:
        _leaf_record(buf, branch.leaf, count)
    buf.end(at)
    buf.end(leaves)
    return at


def _branch_body(
    buf: Measuring,
    held: _HeldBasket,
    fields: LiveBranch | LiveObject | LiveElement,
    leaves: Callable[[], int],
    tree: str,
    bits: int = BITS | BRANCH_BITS,
) -> int:
    """The shared middle of a branch's live record, from its name to its file name.

    ``leaves`` writes the branch's list of leaves; the kinds of branch differ
    only in what that holds, in the bits their name carries, and in what follows
    the body.  A plain branch's live name carries the heap's two bits beside
    ROOT's own; the two kinds of objects' carry the kind's bits alone.
    """
    title = fields.name if isinstance(fields, LiveObject | LiveElement) else fields.title
    buf.named(fields.name, title, bits)
    fill = buf.start(ATTRIBUTE_VERSION)
    buf.i16(0)
    buf.i16(FILL_STYLE)
    buf.end(fill)
    width = max(MIN_BASKETS, fields.flushed + 1)
    buf.i32(fields.compress)
    buf.i32(fields.basket_size)
    buf.i32(held.entry_offset_len if held.counted else 0)
    buf.i32(fields.flushed)
    buf.i64(fields.entries)
    buf.features()
    buf.i32(0)
    buf.i32(width)
    buf.i32(0)
    buf.i64(fields.entries)
    buf.i64(0)
    buf.i64(fields.tot_bytes)
    buf.i64(fields.zip_bytes)
    empty = _objarray(buf, 0)
    buf.end(empty)
    leaves_at = leaves()
    # The list holds one slot per basket ever made: a null for each flushed to
    # the file and the open one after them - or, for a fill that ended exactly
    # on a flush boundary, one more null, the slot the closed basket left.
    baskets = _objarray(buf, fields.flushed + 1)
    for _ in range(fields.flushed + (0 if held.open_entries else 1)):
        buf.u32(0)
    if held.open_entries:
        _live_basket(buf, held, tree)
    buf.end(baskets)
    _table(buf, list(fields.sizes), width, "i")
    _table(buf, list(fields.starts), width, "q")
    _table(buf, [0] * fields.flushed, width, "q")
    buf.string("")
    return leaves_at


def _live_branch(
    buf: Measuring,
    branch: LiveBranch,
    tree: str,
    count: int,
    column: bool = False,
    counter: LiveLeaf | None = None,
) -> int:
    """One branch's record: the writer's shape with the fill session's numbers.

    ``fWriteBasket`` is how many baskets were flushed - the open one does not
    count - and the branch's list of baskets holds a null for each of those
    with the open basket after them.  Where the leaf landed comes back, for
    the tree's list of leaves to refer to.
    """
    at = buf.tag("TBranch")
    index = buf.start(version(buf, "TBranch", BRANCH_VERSION))
    held = _HeldBasket(
        branch.name,
        branch.basket_size,
        branch.entry_offset_len,
        bool(branch.leaf.counter),
        branch.entry_offset_len if branch.leaf.counter else branch.leaf.size * branch.leaf.itemsize,
        branch.open_entries,
        branch.open_bytes,
        branch.offsets,
        branch.values,
    )
    leaves_at = _branch_body(
        buf, held, branch, lambda: _leaves_list(buf, branch, count, column, counter), tree
    )
    buf.end(index)
    buf.end(at)
    return leaves_at


def _object_record(buf: Measuring, held: LiveObject | LiveElement, tree: str) -> int:
    """The plain branch's record inside an objects' wrapper, which is all its size is.

    ``TBranch::GetTotalSize`` streams a branch as a plain ``TBranch`` however it
    was made - the wrapper and the class it holds are left out - so the column
    a branch of objects prints is this record alone.
    """
    index = buf.start(version(buf, "TBranch", BRANCH_VERSION))
    basket = _HeldBasket(
        held.name,
        held.basket_size,
        held.entry_offset_len,
        True,
        held.entry_offset_len,
        held.open_entries,
        held.open_bytes,
        held.offsets,
        b"\x00" * held.open_bytes,
        _inner_keylen(held.name, tree, True),
    )
    def write_leaves() -> int:
        if isinstance(held, LiveElement):
            return _element_leaves(buf, held)
        return _object_leaves(buf, held)

    place = _branch_body(
        buf, basket, held, write_leaves, tree, OBJECT_BITS
    )
    buf.end(index)
    return place


def _live_object_branch(buf: Measuring, held: LiveObject, tree: str) -> int:
    """A branch of whole objects' record: a branch's body in its own two records.

    A ``TBranchObject`` wraps the plain branch's record in one more of its own,
    and the class it holds is the last string: after the file name, before the
    inner record's end, as its reader reads it.
    """
    at = buf.tag("TBranchObject")
    outer = buf.start(1)
    place = _object_record(buf, held, tree)
    buf.string(held.classname)
    buf.end(outer)
    buf.end(at)
    return place


def _live_element_branch(buf: Measuring, held: LiveElement, tree: str) -> int:
    """A branch of a class description's whole objects: the branch, then what it says of the class.

    A ``TBranchElement`` wraps the plain branch's record as a ``TBranchObject``
    does, but what follows the file name is the description: the class's name,
    whose member this branch is, the checksum and the class's version, then the
    member's identity and how it streams - and its leaf carries the same
    identity of its own.
    """
    at = buf.tag("TBranchElement")
    index = buf.start(ELEMENT_VERSION)
    basket = _HeldBasket(
        held.name,
        held.basket_size,
        held.entry_offset_len,
        True,
        held.entry_offset_len,
        held.open_entries,
        held.open_bytes,
        held.offsets,
        b"\x00" * held.open_bytes,
        _inner_keylen(held.name, tree, True),
    )
    place = _branch_body(
        buf, basket, held, lambda: _element_leaves(buf, held), tree, WHOLE_BITS
    )
    _element_info(buf, held)
    buf.end(index)
    buf.end(at)
    return place


def _element_info(buf: Measuring, held: LiveElement) -> None:
    """What a ``TBranchElement`` says beyond its branch, after the inner record."""
    buf.string(held.classname)
    buf.string(held.parent)
    buf.string(held.clones)
    buf.u32(held.checksum)
    buf.i16(held.cversion)
    for value in (held.fid, held.btype, held.stype, held.maximum):
        buf.i32(value)


def _element_leaves(buf: Measuring, held: LiveElement) -> int:
    """The element branch's list of leaves: its one ``TLeafElement``."""
    leaves = _objarray(buf, 1)
    at = buf.tag("TLeafElement")
    outer = buf.start(LEAF_ELEMENT_VERSION)
    inner = buf.start(LEAF_VERSION)
    buf.named(held.name, held.name)
    buf.i32(1)
    buf.i32(held.lentype)
    buf.i32(0)
    buf.u8(0)
    buf.u8(0)
    buf.u32(0)
    buf.end(inner)
    buf.i32(held.leaffid)
    buf.i32(held.leafftype)
    buf.end(outer)
    buf.end(at)
    buf.end(leaves)
    return at


def _object_leaves(buf: Measuring, held: LiveObject | LiveElement) -> int:
    """The object branch's list of leaves: its one ``TLeafObject``."""
    leaves = _objarray(buf, 1)
    at = _object_leaf(buf, held)
    buf.end(leaves)
    return at


Held = LiveBranch | LiveObject | LiveElement


def live_column(branch: Held, tree: str, counters: dict[str, LiveLeaf] | None = None) -> int:
    """What ``TBranch::GetTotalSize`` says beyond the baskets: the branch alone.

    ROOT streams the branch into a fresh buffer where no class has been named
    before, so a counted leaf's counter rides at its pointer, streamed whole;
    the tag in front of the record is not part of the count.  ``counters`` maps
    a counter leaf's name to the leaf itself, which lives in another branch.
    """
    buf = Measuring(held=True)
    if isinstance(branch, (LiveObject, LiveElement)):
        at = buf.tag("TBranch")
        _object_record(buf, branch, tree)
        buf.end(at)
        return len(buf.data) - 16
    leaf = (counters or {}).get(branch.leaf.counter or "")
    _live_branch(buf, branch, tree, 0, column=True, counter=leaf)
    return len(buf.data) - 16


def _record_bytes(
    name: str, title: str, branches: Sequence[Held], tree: str, origin: int = 0
) -> bytes:
    """The tree's whole record streamed, so it can be measured - or matched byte for byte.

    ``origin`` is what a reference to a place in here has added to it: the length
    of the key in front when these bytes are one, which the byte-for-byte
    comparison against the oracle's own record needs.
    """
    buf = Measuring(held=True, origin=origin)
    places: dict[str, int] = {}
    index = buf.start(version(buf, "TTree", TREE_VERSION))
    buf.named(name, title, BITS | TREE_BITS)
    _attributes(buf)
    buf.i64(branches[0].entries)
    buf.i64(sum(branch.tot_bytes for branch in branches))
    buf.i64(sum(branch.zip_bytes for branch in branches))
    buf.i64(0)
    buf.i64(0)
    buf.raw(_F64.pack(WEIGHT))
    buf.i32(0)
    buf.i32(SCAN_FIELD)
    buf.i32(0)
    buf.i32(OFFSET_LEN)
    buf.i32(0)
    buf.i64(MAX_ENTRIES)
    buf.i64(MAX_ENTRIES)
    buf.i64(0)
    buf.i64(AUTO_SAVE)
    buf.i64(AUTO_FLUSH)
    buf.i64(ESTIMATE)
    _cluster_arrays(buf, [], [])
    buf.features()
    tops = _objarray(buf, len(branches), BITS | OWNER_BIT)
    for branch in branches:
        if isinstance(branch, LiveElement):
            place = _live_element_branch(buf, branch, tree)
            places[branch.name] = buf.origin + place + MAP_OFFSET
            continue
        if isinstance(branch, LiveObject):
            place = _live_object_branch(buf, branch, tree)
            places[branch.name] = buf.origin + place + MAP_OFFSET
            continue
        count = places.get(branch.leaf.counter or "", 0)
        place = _live_branch(buf, branch, tree, count)
        places[branch.leaf.name] = buf.origin + place + MAP_OFFSET
    buf.end(tops)
    leaves = _objarray(buf, len(branches))
    for branch in branches:
        name = branch.name if isinstance(branch, LiveObject | LiveElement) else branch.leaf.name
        buf.u32(places.get(name, 0))
    buf.end(leaves)
    buf.u32(0)
    buf.i32(0)
    buf.i32(0)
    buf.u32(0)
    buf.u32(0)
    buf.u32(0)
    buf.u32(0)
    buf.end(index)
    return bytes(buf.data)


def live_record(name: str, title: str, branches: Sequence[Held], tree: str) -> int | None:
    """The whole tree's record while it is being filled, or ``None`` if no branch can be.

    Every branch rides in the tree's list, every leaf in the tree's, and a leaf
    another branch counts by is the one object referred to rather than streamed
    again - the savings that make this record shorter than the branches' own
    columns add up to, each of them this stream's own mechanics.
    """
    if not branches:
        return None
    return len(_record_bytes(name, title, branches, tree))
