"""How long ROOT 6.40 streams what this writer streams: what ``TTree::Print`` counts.

``TBranch::GetTotalSize`` - what ``Print`` adds to a branch's baskets -
streams the branch on its own into a fresh buffer, and ``Print``'s total
for the tree adds the tree's own key and record, and what that record takes
on file. Four things make what ROOT 6.40 streams other than the records this
writer puts in a file, which are of the ROOT 6.08 vintage :mod:`.winfo`
describes: a class named a second time is a four-byte reference back to the
first; a 6.40 ``TTree`` and ``TBranch`` are a version on and carry their
``fIOFeatures``, and its ``TAttMarker`` is a version on too; ``TObject::Streamer``
no longer writes the bits saying an object is on the heap and not deleted;
and the places of baskets are there only while the tree that wrote them is
open - ``held``. A tree still being filled holds more: each branch's basket
that is filling yet, in memory, which ``TBranch::Streamer`` streams whole in
its place among the branch's baskets - when told how long such a basket's key
is, a :class:`Measuring` buffer streams those too (:meth:`Measuring.baskets`).

A :class:`Measuring` buffer is one the writers stream into as they do into a
record, and that makes those differences, byte for byte: its length is
ROOT's, and so - its bytes being ROOT's - is what compressing it takes.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .writer import BITS, WBuffer
from .writer import IO_FEATURES as WRITER_IO_FEATURES

__all__ = ["IO_FEATURES", "Measuring", "basket_slots", "file_named", "version"]

#: What a ROOT 6.40 ``TBranch`` or ``TTree`` streams as its ``fIOFeatures``: a record of
#: version 0, so with the class's checksum, around its one byte of bits, none set. What the
#: writer streams now, so this is the one definition of it: :data:`~.writer.IO_FEATURES`.
IO_FEATURES = WRITER_IO_FEATURES
#: The versions ROOT 6.40 streams the classes at that this writer streams at older ones.
ROOT_VERSIONS = {"TTree": 20, "TBranch": 13, "TAttMarker": 3}
#: ``TObject``'s ``kIsOnHeap`` and ``kNotDeleted``, which 6.40's streamer leaves out.
TRANSIENT = 0x03000000
#: What ROOT adds to a place in a buffer to make a reference to it, and marks a class with.
MAP_OFFSET, CLASS_MASK = 2, 0x80000000
#: ``TBasket``'s class version, which ``TBasket::Streamer`` writes bare, with no byte count.
BASKET_VERSION = 3
#: What a basket's key holds past the ``TKey``'s own header: the version, four sizes, a flag.
BASKET_HEADER = 19
#: The flag ``TBasket::Streamer`` writes for a basket in memory: ten for its buffer being
#: there, plus one when a table of where each entry begins comes first, else two.
WITH_TABLE, WITHOUT_TABLE = 11, 12


def version(buf: WBuffer, classname: str, ours: int) -> int:
    """The version to stream ``classname`` at: this writer's, or ROOT 6.40's when measuring."""
    return ROOT_VERSIONS.get(classname, ours) if isinstance(buf, Measuring) else ours


def file_named(buf: WBuffer, baskets: Any) -> str:
    """``fFileName``: the file a branch's baskets are in, when that is one of their own."""
    apart = baskets.home is not None or isinstance(buf, Measuring)
    return str(baskets.file_name) if apart else ""


def basket_slots(buf: WBuffer, column: Any, slots: int) -> None:
    """``fBaskets``' slots: none set for a basket on file - the last, when a tree being filled
    is measured, holds the basket still filling (:meth:`Measuring.baskets`)."""
    if isinstance(buf, Measuring):
        buf.baskets(column, slots)
    else:
        buf.raw(bytes(4 * slots))


class Measuring(WBuffer):
    """A buffer streamed into as a record is, whose bytes are what ROOT 6.40's would be."""

    def __init__(
        self, held: bool, origin: int = 0, basket_key: Callable[[str], int] | None = None
    ) -> None:
        super().__init__()
        self.held = held
        self.origin = origin
        #: How long the key of a basket of the named branch is, for a tree being filled
        #: whose baskets still filling are streamed with their branches; ``None`` otherwise.
        self.basket_key = basket_key
        self._named: dict[str, int] = {}
        #: Where each basket still filling was streamed, by its column: a branch streamed a
        #: second time - the top of a collection, which each branch under it points back at -
        #: holds the same ``TBasket``, which ``WriteObjectAny`` writes as a reference to the first.
        self._filled: dict[int, int] = {}

    def tag(self, classname: str) -> int:
        first = self._named.get(classname)
        if first is None:
            index = super().tag(classname)
            self._named[classname] = index
            return index
        index = len(self.data)
        self.data += b"\x00\x00\x00\x00"  # the byte count, filled in when the object ends
        self.u32(CLASS_MASK | (self.origin + first + 4 + MAP_OFFSET))
        return index

    def tobject(self, bits: int = BITS, unique: int = 0) -> None:
        super().tobject(bits & ~TRANSIENT, unique)  # a TNamed's TObject comes through here too


    def baskets(self, column: Any, slots: int) -> None:
        """``fBaskets``' slots: none set for a basket on file, and for a tree being filled the
        basket still filling - a column's entries not yet sent out - in the last of them."""
        filling = self.basket_key is not None and slots > 0 and column.pending > 0
        self.raw(bytes(4 * (slots - 1 if filling else slots)))
        if not filling:
            return
        first = self._filled.get(id(column))
        if first is not None:
            self.u32(self.origin + first + MAP_OFFSET)
            return
        assert self.basket_key is not None
        self._filled[id(column)] = len(self.data)
        self._filling(column, self.basket_key(column.name))

    def _filling(self, column: Any, keylen: int) -> None:
        """``TBasket::Streamer`` writing a basket in memory: its key's header, its version,
        its sizes and a flag - which ``keylen`` counts with the header - where each entry
        begins when entries differ in size, and its buffer, which begins with room for the
        whole key, as a basket's buffer always does."""
        at = self.tag("TBasket")
        self._key_header(column, keylen)
        self.u16(BASKET_VERSION)
        last = keylen + len(column.buffer)
        table = column.table(keylen)
        for value in (max(column.basket_size, last), column.nevbuf_size, column.pending, last):
            self.i32(value)
        self.u8(WITH_TABLE if table else WITHOUT_TABLE)
        if table:  # the table on file has a slot more than the entries; this one does not
            self.i32(column.pending)
            self.raw(table[4 : 4 + 4 * column.pending])
        self.raw(bytes(keylen))
        self.raw(bytes(column.buffer))
        self.end(at)

    def _key_header(self, column: Any, keylen: int) -> None:
        self.raw(bytes(keylen - BASKET_HEADER))


class InlineTree(Measuring):
    """A message needs a real key in each basket, including the length before its data."""

    def __init__(self, tree: Any, origin: int) -> None:
        super().__init__(True, origin, tree._basket_key)
        self._title = tree.basket_tree

    def _key_header(self, column: Any, keylen: int) -> None:
        from .writer import _key_fields

        _key_fields(self, 0, 0, (0, 0, keylen), 0, 0, wide=True)
        self.string("TBasket")
        self.string(column.name)
        self.string(self._title)
