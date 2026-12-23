"""A tree being filled: what each ``Fill`` read, kept until it is written.

ROOT's ``Fill`` reads every branch's address and puts what it finds in the
branch's basket. Here each leaf is a :class:`Slot` that reads its address
into a list, and the lists are turned into columns - NumPy arrays, rows of
:class:`~xrdroot.Jagged`, lists of strings - only when the tree is written or
read back. Writing hands the columns to :class:`xrdroot.WritableTree`, which
lays them out as ROOT does; reading back writes them into a ROOT file in
memory and opens it with :func:`xrdroot.open_root`, so a tree still being
filled is drawn, scanned and read by exactly the code that reads one from a
file.

What a leaf is follows from how it was declared: a number, a fixed array
(``x[3]/F``), an array counted by another leaf of the same tree
(``x[n]/F``, written as ROOT writes it: the counter's branch, then the
array's, pointing at it), a ``std::vector`` (written as rows with a counter
of their own, ``n`` and the branch's name, since this writer lays out rows
the leaf-list way) or text (``/C`` or a ``std::string``).
"""

from __future__ import annotations

import copy
import io
import math
from collections.abc import Mapping
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...jagged import take
from ...tree import Jagged, concatenate
from ...wbranch import Vector
from ...wpacking import DOUBLE32, FLOAT16
from .addresses import Address, Value
from .leaflist import LEAF_CLASSES, TYPE_NAMES

__all__ = ["Slot", "Store", "memory_tree"]

#: The kinds of leaf a slot can be, which say how it is read and written.
SCALAR, FIXED, COUNTED, VECTOR, TEXTS, TEXT = (
    "scalar", "fixed", "counted", "vector", "texts", "text")
#: A ``std::vector`` of fixed-layout rows - a ``vector<pair<A,B>>``: one count per entry
#: and then every member of every element, member-wise, as ROOT writes the container.
ROWS = "rows"
#: A branch of objects, which :mod:`.objects` fills.
OBJECT = "object"
#: ROOT's compression when nothing says another: zlib at level 1.
ZLIB: tuple[str | None, int | None] = ("zlib", 1)
#: ``TTree``'s own ``fAutoSave``, negated: the compressed bytes it saves itself after.
AUTO_SAVE = 300_000_000
#: How many entries at a time a tree is tried in memory to find where it first flushes.
TRIAL_STEP = 1000
#: What a tree's baskets may weigh past their entries' bytes - keys, tables - at the most, so
#: that a tree whose entries cannot come to the autoflush's bytes is not tried.
RAW_MARGIN = 1.25
#: The bytes each entry may add to a basket's table of where entries begin, and their count.
ROW_TABLE = 8
#: ``TTree``'s own ``fAutoFlush`` until something sets it: thirty million compressed bytes.
AUTO_FLUSH = -30_000_000
#: What a basket spends before its entries - its key, its own header and the table of where
#: each entry begins - left out of a basket's size when counting the entries it can hold.
BASKET_HEADER = 1024

#: The type codes a counter can be: the integers.
INTEGERS = "bBhHiIqQ"

#: The entry no fill reaches, held as the next entry a fill has anything to look at when
#: nothing can come: an integer compare, where the answer would be asked and be no.
_NEVER = 1 << 62


def _values_of(values: Any, start: int, count: int) -> list[Any]:
    """``count`` of a column's values from ``start``, as the plain numbers a fill keeps.

    A column a fused fill worked out is one NumPy array, whose slice as plain Python numbers
    is one call (``tolist``) rather than a turn of the loop per value; anything else is a
    sequence already.
    """
    if isinstance(values, np.ndarray):
        return [*values[start : start + count].tolist()]
    return [*values[start : start + count]]


def _read_off_holder(address: Address) -> bool:
    """Whether an address's value is its holder's ``.value``, read without a call of its own.

    :meth:`~.addresses.Value.get` answers the holder's value for a number and the holder's
    text for a string, so only a holder of a number is one whose ``value`` is what ``get``
    would have answered.
    """
    return isinstance(address, Value) and not address.text


class Slot:
    """One leaf being filled: where its values come from, and what they have been.

    ``branch`` is the name of the branch it is a leaf of, which is its own
    name unless the branch was given a list of several leaves.
    """

    def __init__(
        self,
        name: str,
        branch: str,
        code: str,
        address: Address,
        *,
        size: int = 1,
        counter: str | None = None,
        title: str | None = None,
        own: tuple[str, str] | None = None,
        packed: tuple[str, str] = ("", ""),
    ) -> None:
        self.name = name
        self.branch = branch
        #: The type letter the leaf list spelled - ``f`` and ``d`` are the two packed floats,
        #: and ``F`` and ``D`` the plain ones with the same :mod:`array` codes - and the
        #: recipe that follows it, ``[0,1000000,20]``; both empty for a leaf stored whole.
        self.letter, self.recipe = packed
        #: The leaf's own name and bracket text when the branch was given a leaf list: ROOT
        #: names the leaf after the list's token - ``Branch("i", &i, "ianalias/I")`` writes a
        #: leaf called ``ianalias`` in a branch called ``i`` - where this kit's column is the
        #: branch. ``None`` for a leaf whose name is its column's.
        self.own = own
        #: A typed member has an unambiguous position in a mixed leaf list.
        self.typed_member = False
        self.code = code
        self.address = address
        self.size = size
        self.counter = counter
        self.title = name if title is None else title
        #: The members of a container of pairs, or none.
        self.members = tuple(getattr(address, "members", ()))
        self.kind = _kind(code, address, size, counter)
        #: The bytes one value of the leaf takes, for the kinds that are a number or a row of
        #: them: what a fill adds up, without asking NumPy the size of every value it read.
        self.itemsize = self._itemsize()
        self.pending: list[Any] = []
        self.chunks: list[Any] = []
        #: ``TTree::Branch``'s split level and basket size, which a vector's branch keeps.
        self.split = 99
        self.basket_size: int | None = None

    def __repr__(self) -> str:
        return f"<Slot {self.name!r} of {self.typename} ({self.kind})>"

    @property
    def packed(self) -> bool:
        """Is this leaf a ``Float16_t`` or a ``Double32_t``, a float squeezed into 3 or 4
        bytes by the recipe after its type letter?"""
        return self.letter in ("f", "d")

    def _itemsize(self) -> int:
        """The bytes one value of the leaf takes on file: fewer for a packed float."""
        if self.members:
            return sum(_itemsize(member) for _member, member in self.members)
        if self.packed:
            from ...wpacking import packed_size

            return packed_size(FLOAT16 if self.letter == "f" else DOUBLE32, self.recipe)
        return _itemsize(self.code)

    @property
    def dtype(self) -> np.dtype[Any]:
        if self.kind in (ROWS, TEXTS):
            return np.dtype(object)
        return np.dtype(self.code)

    @property
    def typename(self) -> str:
        """What ``TLeaf::GetTypeName`` says: ``Float_t``, ``string``, or a container's own class."""
        if self.packed:
            return "Float16_t" if self.letter == "f" else "Double32_t"
        if self.kind == TEXT and not self.title.endswith("/C"):
            return "string"
        if self.kind in (ROWS, VECTOR, TEXTS):
            # A container's leaf is typed with the container's own class name, its nested
            # closing bracket spaced as ROOT's files space one.
            from ...wbranch import root_spelled

            return root_spelled(str(getattr(self.address, "type_name", "vector")))
        return TYPE_NAMES[self.code]

    @property
    def classname(self) -> str:
        """The leaf's class: ``TLeafF`` and its kin, ``TLeafElement`` for a vector, and
        ``TLeafF16`` or ``TLeafD32`` for a packed float, as ROOT's own leaves are."""
        if self.packed:
            return "TLeafF16" if self.letter == "f" else "TLeafD32"
        if self.kind in (VECTOR, ROWS, TEXTS):
            return "TLeafElement"
        return LEAF_CLASSES[self.code]

    def read(self, counts: Mapping[str, int]) -> Any:
        """This entry's value, from the address: a number, an array or a string."""
        if self.kind in (SCALAR, TEXT, VECTOR, ROWS, TEXTS):
            return self.address.get()
        count = self.size if self.counter is None else counts[self.counter] * self.size
        room = self.address.room
        if room is not None and count > room:
            raise ValueError(
                f"{self.name!r} is counted by {self.counter!r}, which says {count} this entry, "
                f"and its address has room for {room}"
            )
        return self.address.get(count)

    def keep(self, value: Any) -> None:
        """What one entry keeps, as ``TTree::Fill`` takes it: its snapshot.

        A container column's rows are the very objects the address holds, which the next
        entry's refills may change - cleared out, or objects inside it filled again -
        before this entry is written, so the fill copies them; everything else is read as
        something nothing can change, a number, a string, an array the address copied.
        """
        self.pending.append(_at_fill(value, self.kind))

    def takes(self, value: Any) -> int:
        """How many bytes of a basket one entry of this leaf takes."""
        if self.itemsize and self.kind == SCALAR:
            return self.itemsize  # one number, which every entry of a scalar leaf is
        if self.kind == TEXT:
            return len(str(value)) + 1
        if self.kind == TEXTS:
            return sum(len(str(one)) + 1 for one in value) + 10
        if self.members:
            # A row of members: so many of them, each the fixed bytes of its numbers. A member
            # that is an object adds a record of its own size, which this estimate leaves
            # out rather than measure every one - a basket's size is a target, not a limit.
            return len(value) * self.itemsize
        return int(np.size(value)) * self.itemsize

    def seal(self) -> None:
        """Turn what has been filled so far into a column, joined to what went before.

        The list the entries were kept in stays the same list, emptied: :meth:`Store.fill`
        holds that list's own ``append`` for the millions of entries a fill comes to, and one
        that kept a fresh list here would be appending to a list nothing reads.
        """
        pending = self.pending
        if pending:
            self.chunks.append(self._assembled(pending))
            pending.clear()  # nothing `_assembled` answers is the list itself

    def _assembled(self, values: list[Any]) -> Any:
        if self.kind == TEXT:
            return [str(value) for value in values]
        if self.kind in (ROWS, TEXTS):
            return [list(row) for row in values]
        if self.kind in (COUNTED, VECTOR):
            return _jagged(values, self.dtype)
        array = np.asarray(values, dtype=self.dtype)
        return array.reshape(len(values), self.size) if self.kind == FIXED else array

    def columns(self) -> dict[str, Any]:
        """Every entry filled, as the one column a leaf is."""
        return {self.name: self.column()}

    def column(self) -> Any:
        """Every entry filled, as one column."""
        self.seal()
        if not self.chunks:
            # A branch added after the tree had entries has nothing filled yet: it has one
            # column of no entries, which the store pads with the entries before it existed.
            return self._assembled([])
        if len(self.chunks) > 1:
            self.chunks = [concatenate(self.chunks)]
        return self.chunks[0]

    def newest(self, count: int) -> dict[str, Any]:
        """The last ``count`` entries, as the one column a leaf is: joined from the rows they
        were filled in and from no others. A tree written as it is filled asks for the
        entry just filled at every one, and :meth:`column` would join the whole fill again
        for each - every vector of every entry copied once an entry."""
        self.seal()
        kept: list[Any] = []
        held = 0
        for chunk in reversed(self.chunks):
            if held >= count:
                break
            kept.insert(0, chunk)
            held += len(chunk)
        tail = kept[0] if len(kept) == 1 else concatenate(kept)
        return {self.name: take(tail, np.arange(held - count, held))}

    def spec(self) -> Any:
        """What :meth:`xrdroot.WritableDirectory.tree` is told this column is."""
        if self.kind == TEXT:
            from ...wtree import FixedText

            return str if self.size <= 1 else FixedText(self.size)
        if self.kind == ROWS:
            from ...wbranch import Pairs

            return Pairs(self.members, classname=self.typename, split=self.split,
                         basket_size=self.basket_size)
        if self.kind == TEXTS:
            from ...wbranch import Texts

            return Texts(self.typename, split=self.split, basket_size=self.basket_size)
        if self.kind == VECTOR:
            return Vector(self.code, classname=self.typename, split=self.split,
                          basket_size=self.basket_size)
        if self.kind == COUNTED:
            return (self.code, self.counter)
        if self.packed and self.kind in (SCALAR, FIXED):
            from ...wtree import PackedFloat

            return PackedFloat(self.code, self.size, self.recipe)
        return (self.code, self.size) if self.kind == FIXED else self.code


def _at_fill(value: Any, kind: str) -> Any:
    """The value as the entry takes it: a container's rows are copied deeply, for its
    items may be objects that change, a histogram filled again."""
    if kind != ROWS:
        return value
    return [copy.deepcopy(one) for one in value]


def _kind(code: str, address: Address, size: int, counter: str | None) -> str:
    if getattr(address, "members", ()):  # a container of pairs, complex values or objects
        return ROWS
    if address.sized:  # a container of its own: numbers, or the strings a text one holds
        return TEXTS if address.text else VECTOR
    if code == "C" or address.text:
        return TEXT
    if counter is not None:
        return COUNTED
    return FIXED if size > 1 else SCALAR


def _newest(slot: Any, last: int | None) -> dict[str, Any]:
    """A slot's columns of its ``last`` entries - of every entry, told no number. A slot
    that cannot say which rows the newest are in is asked for all of them."""
    if last is None:
        return dict(slot.columns())
    own = getattr(slot, "newest", None)
    if own is not None:
        return dict(own(last))
    whole = slot.columns()
    return {key: take(values, np.arange(len(values) - last, len(values)))
            for key, values in whole.items()}  # fmt: skip


def _with_defaults(values: Any, short: int) -> Any:
    """A column with the ``short`` default rows of the entries before its branch existed.

    What a default-constructed value is follows from the column itself: no numbers for a
    numeric column, no character for text, no values for a row of them - which is what ROOT
    finds in the address of a branch before it was ever filled.
    """
    if isinstance(values, np.ndarray):
        empty = np.zeros((short, *values.shape[1:]), dtype=values.dtype)
        return np.concatenate([empty, values])
    if isinstance(values, Jagged):
        return Jagged(values.content, np.concatenate([np.zeros(short, np.int64), values.offsets]))
    if len(values) and isinstance(values[0], str):
        return [""] * short + list(values)
    return [[] for _ in range(short)] + list(values)


def _jagged(rows: list[Any], dtype: np.dtype[Any]) -> Jagged:
    lengths = np.fromiter((len(row) for row in rows), dtype=np.int64, count=len(rows))
    offsets = np.zeros(len(rows) + 1, dtype=np.int64)
    np.cumsum(lengths, out=offsets[1:])
    flat = [np.asarray(row, dtype=dtype).reshape(-1) for row in rows]
    content = np.concatenate(flat) if flat else np.zeros(0, dtype=dtype)
    return Jagged(content.astype(dtype, copy=False), offsets)


class Store:
    """Every slot of a tree being filled, and how many entries they hold."""

    def __init__(self) -> None:
        self.slots: dict[str, Slot] = {}
        #: The title of each branch of several leaves: the leaf list it was given.
        self.titles: dict[str, str] = {}
        self.entries = 0
        #: ``SetCircular``'s most entries kept; 0 for a tree that keeps every one.
        self.circular = 0
        #: ``TBranch::SetCompressionSettings``: a branch's own compression, by branch.
        self.compressions: dict[str, int] = {}
        #: The file each branch given one by ``TBranch::SetFile`` sends its baskets to.
        self.files: dict[str, str] = {}
        #: Where each cluster ``FlushBaskets`` closed ends: one past its last entry.
        self.clusters: list[int] = []
        #: Where ``FlushBaskets(false)`` sent the baskets out without ending a cluster there:
        #: ROOT's ``TTree::FlushBaskets`` writes the baskets either way and marks a cluster
        #: only when asked to, so a tree whose program flushes without clusters has its
        #: baskets close where it flushed and its clusters where the autoflush ends them.
        self.flushes: list[int] = []
        #: ``TTree::SetAutoFlush``: how many entries make a cluster, so the tree's baskets
        #: close where one ends; 0 or less leaves it to their size. ROOT's own default is
        #: the compressed bytes - thirty million - after which it chooses.
        self.auto_flush = AUTO_FLUSH
        #: ``fAutoSave``: the compressed bytes whose passing makes the tree save itself, or -
        #: once it has saved once - the entries between one save and the next. ROOT's default.
        self.auto_save = -AUTO_SAVE
        #: ``TTree::kOnlyFlushAtCluster``: baskets close only where a cluster ends.
        self.only_at_cluster = False
        #: ``TTree::SetIOFeatures``'s bits, which every basket written from then on carries - and
        #: which leave the table of entry offsets out of a counted column's basket when they say
        #: ``kGenerateOffsetMap``.
        self.io_features = 0
        #: The IO-feature bits a branch's baskets carry, by branch, when a program changed them on
        #: the basket ``GetBasket`` handed it and ``TBranch::FlushBaskets`` writes that basket out.
        self.basket_bits: dict[str, int] = {}
        #: The name the tree had when its branches were made, when it has been renamed since:
        #: what its baskets' keys are titled with. ``None`` for a tree never renamed.
        self.basket_tree: str | None = None
        #: ``TBranch::SetBasketSize``: a branch's own basket size, by branch - the last size
        #: told, which is what ``GetBasketSize`` answers.
        self.basket_sizes: dict[str, int] = {}
        #: Every ``SetBasketSize``, by branch, with the entry count it was told at: the size
        #: in force from that entry on. ROOT's baskets close where the size in force says, so
        #: a size told a hundred entries in changes where the baskets after it end, which is
        #: what ``TTreeClusterTest`` counts.
        self.basket_starts: dict[str, list[tuple[int, int]]] = {}
        #: What the entries have come to unpacked, summed as ``TTree::Fill`` sums it: the
        #: measure of whether the fill can have reached the autoflush's thirty million yet.
        self.raw = 0
        #: The tree this store's entries are being laid out in as they are filled, and the
        #: directory it is in - ROOT's own writing, baskets going out as they fill. ``None``
        #: until the fill comes near enough an autoflush for ROOT to have written anything.
        self.live: Any = None
        self.live_dir: Any = None
        #: How many entries ``live`` holds, and the entries the first autoflush came at -
        #: ``None`` until the tree's own baskets have been seen to pass the threshold.
        self.live_at = 0
        self.live_first: int | None = None
        #: The entries at which ``live`` next sends something to its file: until the fill
        #: comes to them there is nothing for it to be handed.
        self.live_next = 0
        #: Whether a ``Write`` finished the live tree, so that a later one is a new cycle.
        self.live_done = False
        #: How many entries the fill holds back from the live tree between feeds, once it is
        #: being fed at all: :meth:`_live_rows`, which is worked out where the tree is made -
        #: it asks the file how long a basket's key is, which is not a thing to ask every
        #: entry of a fill of millions.
        self._live_every = 1
        #: Every slot's ``append`` and what hands it a value, when each leaf is one number -
        #: the fill :meth:`Store.fill` takes without working out the kind of every leaf; and
        #: ``None`` until a branch is added, and while some leaf is not such a number.
        self._plain: list[tuple[Any, Any]] | None = None
        #: Whether :attr:`_plain`'s second half is the holder of an address - read off its
        #: ``.value`` - rather than the address itself, read with its own ``get``.
        self._held = False
        #: What one entry of a tree of plain numbers takes: the same bytes at every entry.
        self._plain_bytes = 0
        #: The first entry at which the fill has work other than reading the addresses - a
        #: circular tree's trimming, the tree in the file told what has been written - so
        #: that a fill of millions asks no question whose answer cannot have changed yet.
        self.stop = 0
        #: Where the fill is laid out as it goes, and how the tree is named there: what
        #: ``TTree`` tells when it is given a directory, and what ``advance`` is told.
        self._laid: tuple[Any, tuple[str, str, str]] | None = None

    def initial_basket_sizes(self) -> dict[str, int]:
        """The basket size each branch had before its first entry.

        A branch told a size while the tree was still empty is written with it from the
        start; one told a size part way through the fill keeps the default it was made with
        until then, which is where ROOT's own first basket stops being the size it was.
        """
        return {
            name: told[0][1] for name, told in self.basket_starts.items() if told[0][0] == 0
        }

    def add(self, slot: Slot) -> None:
        self.slots[slot.name] = slot
        self._plain = None
        self._rearm()  # an entry now takes other bytes: when an autoflush comes has moved

    def counters(self) -> dict[str, str]:
        """The leaves that count another's values, with the integer type each is."""
        named = {slot.counter for slot in self.slots.values() if slot.counter is not None}
        return {name: self.slots[name].code for name in named}

    def leaf_columns(self) -> dict[str, str]:
        """A compound branch shares one record while each member has its own column."""
        return {
            leaf.name: f"{branch}.{leaf.title.partition('[')[0]}"
            for branch, leaves in self.joined().items() for leaf in leaves
        }

    def current(self) -> Store | None:
        """A one-entry snapshot of live C++ branch buffers for Show before the first read."""
        from copy import copy

        if not any(type(slot) is Slot and slot.typed_member for slot in self.slots.values()):
            return None
        row = Store()
        row.titles = self.titles.copy()
        for slot in self.slots.values():
            fresh = copy(slot)
            fresh.pending, fresh.chunks = [], []
            row.add(fresh)
        row.fill()
        return row

    def fill(self) -> int:
        """Read every slot's address once, as one entry; the bytes it took come back.

        A tree whose every leaf is a single number - which is what a micro benchmark fills
        and what a ntuple of plain columns is - takes the fast path here: one ``append`` and
        one read of a holder for each leaf, no call working out which of the kinds it is, and
        no question about the file until :attr:`stop` says one is due. At ten million entries
        the calls that read the addresses, and the asks that found nothing to do, were most
        of the fill.
        """
        plain = self._plain
        if plain is None:
            plain = self._plain_slots()
            if plain is None:
                return self._fill_by_kind()
        if self._held:
            for append, holder in plain:
                append(holder.value)
        else:
            for append, address in plain:
                append(address.get())
        self.entries += 1
        self.raw += self._plain_bytes
        return self._plain_bytes

    def fill_bulk(self, columns: Mapping[str, Any]) -> int | None:
        """Fill one entry per value of every column, over lists the whole fill long.

        A translated loop that writes the same tree a turn at a time, every turn's values
        worked out by arithmetic on the turn rather than read off an address - a file's
        counters, which is what a micro benchmark writes - is handed over here as one array
        per branch: each leaf's values go into the list the entries are kept in without a
        call a value, and what a fill asks an entry (whether a look at the file is due) is
        asked at the entries that answer would be reached at, so the baskets ROOT's fill
        would have sent are the baskets this sends.

        The bytes the entries took come back, as :meth:`fill` answers. ``None``, before
        anything is kept, for a tree whose leaves are not every one a single number, whose
        values are read off addresses rather than out of holders, or a column that is not a
        name of one of its branches or not as long as the others.
        """
        plain = self._plain if self._plain is not None else self._plain_slots()
        if plain is None or not self._held or not columns:
            return None
        given = self._bulk_columns(columns)
        if given is None:
            return None
        count = len(next(iter(columns.values())))
        if count < 1 or any(len(values) != count for values in columns.values()):
            return None
        kept = [(slot, values) for slot, values in given]
        told = {id(slot) for slot, _ in kept}
        repeat = [(slot, holder.value)
                  for slot, (_, holder) in zip(self.slots.values(), plain, strict=False)
                  if id(slot) not in told]
        done = 0
        while done < count:
            step = self._bulk_step(count - done)
            for slot, values in kept:
                slot.pending.extend(_values_of(values, done, step))
            for slot, value in repeat:
                slot.pending.extend([value] * step)
            self.entries += step
            self.raw += step * self._plain_bytes
            done += step
            if self.entries >= self.stop:
                self.look()
        return count * self._plain_bytes

    def _bulk_columns(self, columns: Mapping[str, Any]) -> list[tuple[Slot, Any]] | None:
        """The slots a bulk fill's columns are, in the order given, or ``None`` when one is
        not a single number of this tree."""
        found: list[tuple[Slot, Any]] = []
        for name, values in columns.items():
            slot = self.slots.get(name)
            if slot is None or slot.kind != SCALAR or not hasattr(values, "__len__"):
                return None
            found.append((slot, values))
        return found

    def _bulk_step(self, left: int) -> int:
        """How many entries of a bulk fill may be kept before the next look at the file.

        A fill of one entry at a time looks when :attr:`stop` is reached and not before, so
        the entries kept in one go are the ones up to it - never past it, since what
        :meth:`look` does is part of the entry it is reached at. A fill that is due a look
        at the entry it is on takes that one entry and looks, as the fill of one entry at a
        time does, until what :meth:`look` works out has moved past it.
        """
        if self.stop > self.entries:
            return min(left, self.stop - self.entries)
        return 1

    def _plain_slots(self) -> list[tuple[Any, Any]] | None:
        """Each slot's ``append`` and what hands it a value, if each slot is one number.

        What is kept is read off the holder itself rather than through
        :meth:`~.addresses.Address.get`, which is a call per leaf per entry for a value
        nothing but the address's own kind can change: at ten million entries and seven
        leaves that difference is half a minute of a fill. An address that is not a holder -
        NumPy memory, whose ``get`` is nothing an attribute read can be - keeps its ``get``.
        """
        slots = list(self.slots.values())
        if not slots or any(slot.kind != SCALAR or not slot.itemsize for slot in slots):
            self._rearm()
            return None
        self._plain_bytes = sum(slot.itemsize for slot in slots)
        self._held = all(_read_off_holder(slot.address) for slot in slots)
        kept = (slot.address.holder if self._held else slot.address for slot in slots)
        self._plain = list(zip((slot.pending.append for slot in slots), kept, strict=True))
        self._rearm()
        return self._plain

    def _fill_by_kind(self) -> int:
        """One entry of a tree of leaves that are not all one number: worked out by kind.

        Nothing here can fail on one leaf after another has been read, so every address is
        read before any is kept, and the bytes the entry takes are what each leaf says of the
        value it was given.
        """
        counts: dict[str, int] = {}
        read: list[tuple[Slot, Any]] = []
        for slot in self.slots.values():
            value = slot.read(counts)
            if slot.kind == SCALAR and slot.code in INTEGERS:
                counts[slot.name] = int(value)
            read.append((slot, value))
        for slot, value in read:
            slot.keep(value)
        self.entries += 1
        taken = sum(slot.takes(value) for slot, value in read)
        self.raw += taken
        return taken

    def look(self) -> None:
        """What a fill does once it is due: a circular tree's trimming, then the file.

        ``TTree::Fill`` sends a basket as soon as it is full and saves the tree at its first
        autoflush, so what :meth:`advance` does is part of the entry - but only from the
        entry the last look worked out nothing can have changed before, which is why a fill
        of a tree in no file, or of one that has not come near its autoflush, costs a
        comparison an entry rather than an answer that is the same at every one.
        """
        if self.circular and self.entries > self.circular:
            self._keep_last(self.circular - self.circular // 10)
        laid = self._laid
        if laid is not None and self._watched():
            self.advance(laid[0], laid[1])
        self._rearm()

    def laying_out(self, directory: Any, named: tuple[str, str, str]) -> None:
        """Tell the fill where a tree stands in a file, so that it is written as it fills."""
        self._laid = None if directory is None else (directory, named)
        self._rearm()

    def _watched(self) -> bool:
        """Whether ROOT writes any part of this tree before its ``Write`` - see ``advance``."""
        if self.live_done or self.only_at_cluster or self.clusters or self.flushes:
            return False
        return self.auto_flush != 0 and not self.circular

    def _rearm(self) -> None:
        """Work out the next entry at which the fill has anything to look at.

        Never later than the entry ROOT would first write one: the bytes a plain entry takes
        are the same at every entry, so how many more of them come to the autoflush's share
        is arithmetic - and a tree whose entries differ in size is left to say so at every
        entry rather than have it guessed.
        """
        if self._plain is None:
            self.stop = 0  # not the fast path: what the fill has to ask, it asks every entry
            return
        stop = self.circular + 1 if self.circular else _NEVER
        if self._watched():
            stop = min(stop, self._next_write)
        self.stop = stop

    @property
    def _next_write(self) -> int:
        """The first entry at which ROOT can write part of the tree: its autoflush's, or the
        one the entries pass it at, which for a tree of plain entries is arithmetic."""
        if self.live is not None:
            return self.live_at + self._live_every
        if self.auto_flush > 0:
            return int(self.auto_flush)
        wanted = -self.auto_flush / RAW_MARGIN - self.raw  # the bytes still to come
        return self.entries + max(0, int(wanted)) // max(1, self._plain_bytes)

    def _keep_last(self, count: int) -> None:
        """``TTree::KeepCircular``: only the newest ``count`` entries stay.

        ROOT lets a circular tree pass its most entries by one, then moves
        its baskets' oldest entries out until nine tenths of the most are left.
        """
        for slot in self.slots.values():
            column = slot.column()
            slot.chunks = [column[len(column) - count :]]
        self.entries = count
        self.clusters = []

    def flush(self, create_cluster: bool = True) -> None:
        """``FlushBaskets``: the entries filled since the last end one here.

        ``create_cluster`` is ROOT's own - the argument ``TTree::FlushBaskets(bool)`` takes,
        which flushes every basket part filled either way and marks the event cluster only
        when it is true.
        """
        if self.live is not None:
            self._live_feed()  # so that the tree in the file holds every entry
        if self.entries <= (self.clusters[-1] if self.clusters else 0):
            return  # nothing filled since the last cluster: no empty one
        (self.clusters if create_cluster else self.flushes).append(self.entries)
        if self.live is not None:
            self.live.flush()  # TTree::MarkEventCluster: a cluster of its own
        self._rearm()  # a cluster of its own: the fill lays nothing out as it fills any more

    def _autoflushed(self, every: int) -> set[int]:
        """Where the autoflush's every ``every`` entries ended a cluster: none without one.

        ``SetAutoFlush(500)`` makes every 500th entry end a cluster, as ROOT's ``TTree::Fill``
        flushes at each boundary; an explicit ``FlushBaskets`` may have ended one sooner, and a
        boundary it already ended is not a second one.
        """
        if every <= 0:
            return set()
        return set(range(every, self.entries + 1, every))

    def extend(self, columns: Mapping[str, Any], count: int) -> None:
        """Take in many entries at once, a column for every slot, as a copy of a tree does."""
        for slot in self.slots.values():
            slot.seal()
            slot.chunks.append(columns[slot.name])
        self.entries += count
        self._rearm()

    def joined(self) -> dict[str, list[Slot]]:
        """Each branch a leaf list of several leaves made, with the leaves it holds.

        ROOT writes ``Branch(name, &obj, "a/I:b/I")`` as **one** ``TBranch`` whose single basket
        holds one row per entry, each leaf at its own ``fOffset`` in it - not as a branch per leaf.
        A leaf list's slots are the only ones whose ``branch`` is not their own name, so they group
        by it. Mixed numeric leaves can share a record when their layout is known
        from a tree on disk or from matching C++ members.
        """
        groups: dict[str, list[Slot]] = {}
        for slot in self.slots.values():
            if slot.branch != slot.name:
                groups.setdefault(slot.branch, []).append(slot)
        return {name: group for name, group in groups.items() if self._joinable(group)}

    @staticmethod
    def _joinable(group: list[Slot]) -> bool:
        """Only numeric leaves with a fixed width have constant byte offsets."""
        if len(group) < 2 or any(slot.kind not in (SCALAR, FIXED) for slot in group):
            return False
        return len({slot.code for slot in group}) == 1 or all(slot.typed_member for slot in group)

    @staticmethod
    def _record(group: list[Slot], last: int | None) -> Any:
        values = [_newest(leaf, last)[leaf.name] for leaf in group]
        if len({slot.code for slot in group}) == 1:
            return np.column_stack(values)
        fields = [(s.title.partition("[")[0], s.dtype, (s.size,)) for s in group]
        rows = np.empty(len(values[0]), dtype=fields)
        for (name, _, shape), col in zip(fields, values, strict=True):
            rows[name] = np.asarray(col).reshape(len(rows), *shape)
        return rows

    def columns(self, last: int | None = None) -> dict[str, Any]:
        """Every column to write: all but the counters, which are written from the rows -
        of the ``last`` entries alone, for a tree that is written as it is filled."""
        counted = self.counters()
        joined = self.joined()
        found: dict[str, Any] = {}
        for name, group in joined.items():  # one column for a leaf list: a row of its leaves
            found[name] = self._record(group, last)
        for name, slot in self.slots.items():
            if name in counted or (slot.branch in joined and name != slot.branch):
                continue  # a leaf of a leaf list is in that list's own column
            found.update(_newest(slot, last))
        return self._padded(found, last)

    def _padded(self, found: dict[str, Any], last: int | None) -> dict[str, Any]:
        """Every column as long as the entries it is written over.

        A branch made after the tree was filled has no values for the entries before it, and
        ROOT writes every branch's baskets across the whole tree: the entries a branch was
        not there for are the default-constructed value - a zero, an empty string, an empty
        row - so its column is padded at the front with them. A tree whose branches were all
        made before the first ``Fill`` needs nothing, which is every other tree of the suite.
        """
        count = self.entries if last is None else min(int(last), self.entries)
        for name, values in found.items():
            short = count - len(values)
            if short > 0:
                self._refuse_defaults(name)
                found[name] = _with_defaults(values, short)
        return found

    def _refuse_defaults(self, name: str) -> None:
        """Refuse to make the default rows of a branch of objects added after the first entry.

        A number's default rows are zeros and a text leaf's are empty, which this writer can
        make; a class's would have to be a default-constructed object of a class the writer
        is not given, so a branch of objects is refused rather than written as bytes that
        mean something else - and a branch declared before the first ``Fill`` needs none.
        """
        for slot in self.slots.values():
            if slot.kind == OBJECT and name in getattr(slot, "keys", ()):
                raise UnsupportedFeatureError(
                    f"the branch {name!r} holds objects and was added after the tree had "
                    f"entries, so the entries before it would be a default-constructed "
                    f"object this writer cannot make; declare its branch before the first "
                    f"Fill"
                )

    def specs(self) -> dict[str, Any]:
        counted = self.counters()
        joined = self.joined()
        found = {
            name: slot.spec()
            for name, slot in self.slots.items()
            if name not in counted and (name in joined or slot.branch not in joined)
        }
        for name, group in joined.items():  # one branch of leaves, as ROOT makes it
            from ...wtree import LeafList

            parts = tuple((leaf.title.partition("[")[0], leaf.title, leaf.size) for leaf in group)
            found[name] = LeafList(group[0].code, parts, tuple(leaf.code for leaf in group))
        return found

    def leaf_parts(self) -> dict[str, tuple[str, str]]:
        """Each column whose leaf is named by the leaf list it was declared with, and that name
        and title - the two strings ROOT writes into the ``TLeaf``; see :attr:`Slot.own`.

        A branch of objects and a branch of clones answer no ``own`` at all: neither is given a
        leaf list, and each writes the leaf it does have under the branch's own name. Neither does
        a list of several leaves, which is one branch of leaves and not one leaf of a branch.
        """
        joined = self.joined()
        found = ((name, getattr(slot, "own", None)) for name, slot in self.slots.items())
        return {name: own for name, own in found if own is not None and name not in joined}

    def write(
        self,
        directory: Any,
        name: str,
        title: str,
        classname: str = "TTree",
        empty: bool = False,
        finish: bool = True,
    ) -> Any:
        """Write every entry into ``directory``, as a tree of this name, title and class - a
        cluster ending wherever ``FlushBaskets`` ended one; ``empty`` writes a tree of no
        branches, which is otherwise refused. Without ``finish`` the baskets ROOT would still
        be filling are left so, as they are in a tree being filled: see
        :meth:`xrdroot.wtree.WritableTree.filling`."""
        live = self.live is not None and self.live_dir is _bare(directory)
        live = live and name == self.live.name
        if live:
            self._live_feed()  # every entry filled, and whatever autosave that brings
            tree, self.live, self.live_done = self.live, None, True
        else:
            tree = self._made(directory, name, title, classname, empty)
            tree.divert(self.files)
        if self.entries and not live:  # a tree fed as it was filled holds every entry already
            columns = self.columns()
            if columns:
                first = self._first_flush(directory, (name, title, classname), columns)
                self._clustered(tree, columns, finish, first)
            else:
                tree._entries = self.entries
        tree.settle_basket_sizes(self.basket_sizes)
        return tree

    def _made(self, directory: Any, name: str, title: str, classname: str, empty: bool) -> Any:
        """The tree, branches and all, made in ``directory`` with nothing in it yet."""
        tree = directory.tree(
            name, self.specs(), title=title, counters=self.counters(), classname=classname,
            empty=empty, basket_sizes=self.initial_basket_sizes(), leaf_parts=self.leaf_parts(),
            allow_dots=True,
        )  # fmt: skip
        tree.only_at_cluster = self.only_at_cluster
        tree.auto_flush, tree.auto_save = self.auto_flush, self.auto_save
        tree.io_features = int(self.io_features)
        self._hand_basket_bits(tree)
        tree.basket_resizes = {name: list(told) for name, told in self.basket_starts.items()}
        tree.basket_tree = self.basket_tree or tree.name
        for slot in self.slots.values():
            codes = self.compressions.get(slot.branch)
            if codes is not None and slot.kind != OBJECT:
                tree.compress(slot.name, codes)
        for joined in self.joined().keys() & self.titles.keys():
            tree.title_leaves(joined, self.titles[joined])
        return tree

    def _hand_basket_bits(self, tree: Any) -> None:
        """Tell the writer the IO-feature bits each branch's baskets carry, where a program
        changed them on the basket ``GetBasket`` handed it - ROOT writes that basket out as it is.
        """
        for branch, bits in self.basket_bits.items():
            column = tree._columns.get(branch)
            if column is not None:  # a branch of objects keeps its baskets in its columns
                column.io_bits = bits

    def advance(self, directory: Any, named: tuple[str, str, str]) -> None:
        """Lay out what the fill has come to in ``directory``, as ROOT's ``TTree::Fill`` does.

        ROOT sends a basket as soon as it is full and saves the tree at its first autoflush,
        so a program that asks the file mid-fill what it has written is told of the baskets
        and the record already there. This does the same: once the entries come near the
        autoflush's threshold a tree is laid out in the file and fed what the fill passes it
        after that, so that the file says what ROOT's says at every entry.
        """
        live = self.live
        if live is None:
            # The gate :meth:`_live_off` and :meth:`_live_now` make, as one test: a fill of
            # millions comes here for every entry that has not reached the autoflush.
            if (self.live_done or self.circular or self.only_at_cluster or self.clusters
                    or self.flushes or self.auto_flush == 0):
                return
            reached = (self.entries >= self.auto_flush if self.auto_flush > 0
                       else self.raw * RAW_MARGIN >= -self.auto_flush)
            if not reached:
                return
            self._born(directory, named)
        elif self.live_done or self._live_off():
            return
        if self.entries - self.live_at >= self._live_every:
            self._live_feed()
            self.live_next = self.live_at + self._live_quiet()

    def _live_quiet(self) -> int:
        """How many more entries bring the live tree to its file again: those that fill its
        next basket, or those that end the cluster or come to the save before that."""
        ends: list[int] = [self.live.next_basket()]
        if self.live_first is not None:
            every = (self.live_first, self.live.auto_save)
            ends += [count - self.live_at % count for count in every if count > 0]
        return min(ends)

    def _born(self, directory: Any, named: tuple[str, str, str]) -> None:
        """Make the tree the fill goes on writing into ``directory``.

        Told how many entries to flush at, the tree knows from its first entry; left to ROOT's
        own thirty million compressed bytes, it says itself at which entry they passed -
        :attr:`xrdroot.wtree.WritableTree.crossed` - so nothing has to be laid out twice to
        find out. Which also means the feed may hand over a basket's entries at a time
        (:meth:`_live_rows`) rather than one, a basket's flush being the same wherever in the
        batch of entries given it falls.
        """
        self.live = self._made(directory, *named, False)
        self.live.divert(self.files)
        self.live_dir = _bare(directory)
        self._live_every = self._live_rows()
        if self.auto_flush > 0:
            self.live_first = self.live.auto_flush = int(self.auto_flush)
        else:
            self.live.watched = -self.auto_flush

    def _live_off(self) -> bool:
        """Whether ROOT writes no part of this tree before its ``Write``: one flushing only
        where a cluster ends, one whose ``FlushBaskets`` already ended one, one that drops
        entries as it goes, and one told to flush at nothing at all."""
        return bool(
            self.circular or self.only_at_cluster or self.clusters or self.flushes
            or self.auto_flush == 0
        )

    def _live_now(self) -> bool:
        """Whether the fill has come near enough the first autoflush for ROOT to write it.

        Told how many entries to flush at, ROOT flushes at that entry and no sooner. Left to
        its own thirty million compressed bytes it cannot have reached them until the entries
        come to about that many unpacked, which is what ``Fill`` sums; the quarter more keeps
        the entry the flush comes at ahead of this, since a basket is stored no larger than
        the entries it holds.
        """
        if self.auto_flush > 0:
            return self.entries >= self.auto_flush
        return self.raw * RAW_MARGIN >= -self.auto_flush

    def _live_rows(self) -> int:
        """How many entries the fill may hold back from the tree in the file between feeds.

        A basket goes out when it is full, which for entries all of one size is a fixed number
        of them - so handing the live tree exactly that many entries at a time ends every feed
        on a basket's last entry, and the basket goes out at the entry the file says it did
        while a feed per entry would cost every entry a fresh column and a fresh basket check.
        Once the autoflush has come the feeds are the clusters' own ends, which the tree in the
        file splits for itself; a basket of entries that differ in size fills by bytes rather
        than by count, and a cluster the program marked ends where it said, so those trees are
        still fed an entry at a time.
        """
        if self.live is None or self.clusters or self.flushes:
            return 1
        rows = int(self.auto_flush) if self.auto_flush > 0 else 0
        counted = self.counters()
        sizes: dict[str, int] = {}
        for slot in self.slots.values():
            if slot.kind not in (SCALAR, FIXED) or slot.counter is not None:
                return 1  # entries of no fixed size: a basket fills by its bytes
            if slot.name in counted:
                continue  # the counter is a column of the row, not a branch of its own
            sizes[slot.branch] = sizes.get(slot.branch, 0) + max(1, slot.itemsize * slot.size)
        for branch, size in sizes.items():
            given = self.basket_sizes.get(branch)
            room = int(given if given is not None else 32000) - self.live._basket_key(branch)
            per = max(1, -(-(room - size) // size))
            rows = per if not rows else min(rows, per)
        return max(1, rows)

    def _live_feed(self) -> None:
        """Hand the entries the fill has held back to the tree in the file, saving it where
        ROOT saves it.

        Only those entries' columns are made: the tree holds the ones before them already.
        """
        base = self.live_at
        if base >= self.entries:
            return  # nothing filled since the tree was last fed
        columns = self.columns(self.entries - base)
        self._clustered(self.live, columns, False, self.live_first, base, base)
        self.live_at = self.entries
        if self.live_first is None:
            self._live_crossed()

    def _live_crossed(self) -> None:
        """Note the entry the live tree's own baskets passed the autoflush at, and save it.

        A basket that went out full says the entry it went out at however many entries came
        with it, so the crossing ROOT finds after every ``Fill`` is the same one a batch of
        entries finds when it comes to the basket that crossed.
        """
        crossed = self.live.crossed
        if crossed is None:
            return
        self.live_first = self.live.auto_flush = int(crossed)
        self.live._flush_all()  # TTree::Fill flushes every basket before it resizes them
        self._saved(self.live, self.live_first, self.live_first, self.live_first)

    def _first_flush(
        self, directory: Any, named: tuple[str, str, str], columns: dict[str, Any]
    ) -> int | None:
        """How many entries the tree held when ``TTree::Fill`` first flushed it, if it did.

        ``SetAutoFlush(n)`` flushes first at ``n`` and ``SetAutoSave(n)`` saves first at
        ``n`` - and either of them flushes every basket when it comes, which is what makes
        the first flush: a tree told to save every ten entries settles its clusters at ten
        entries, its ``fAutoFlush`` set to that count. ROOT's default flushes first once the
        baskets on file pass thirty million compressed bytes, which only writing them says -
        so the tree is tried in a file in memory, compressed as this one, until they do. A
        tree whose entries could not come to that many bytes is not tried, and one with a
        ``FlushBaskets`` of its own or flushing only at clusters is left as it was filled.
        """
        if self.only_at_cluster or self.clusters or self.auto_flush == 0:
            return None
        asked = [every for every in (self.auto_flush, self.auto_save) if every > 0]
        if asked:
            first = min(asked)
            return first if first <= self.entries else None
        if _raw_bytes(columns) * RAW_MARGIN < -self.auto_flush:
            return None
        return self._tried(directory, named, columns)

    def _tried(
        self, directory: Any, named: tuple[str, str, str], columns: dict[str, Any]
    ) -> int | None:
        """The entries a tree held when its baskets passed the autoflush's bytes, found by
        writing it, a thousand entries at a time, into a file in memory like ``directory``'s."""
        with directory.scratch() as scratch:
            trial = self._made(scratch, *named, False)
            trial.watched = -self.auto_flush
            for start in range(0, self.entries, TRIAL_STEP):
                rows = np.arange(start, min(start + TRIAL_STEP, self.entries))
                trial.extend({key: take(values, rows) for key, values in columns.items()})
                if trial.crossed is not None:
                    break
            crossed: int | None = trial.crossed
        return crossed

    def _clustered(
        self,
        tree: Any,
        columns: dict[str, Any],
        finish: bool,
        first: int | None,
        start: int = 0,
        base: int = 0,
    ) -> None:
        """The entries written cluster by cluster, each ended where a cluster does.

        A cluster ends where ``FlushBaskets`` ended one or where the tree's autoflush says -
        every ``SetAutoFlush``-th entry - and the baskets part filled go out there. Only an
        explicit ``FlushBaskets`` is a range of its own in the record
        (``TTree::MarkEventCluster``): the autoflush's are the tree's ``fAutoFlush``, and
        ``Write`` sends the last baskets out without marking anything - which, for a tree not
        to be ``finish``-ed, nothing does: those baskets are still filling. At the ``first``
        autoflush ``TTree::OptimizeBaskets`` resizes the baskets, and from there the tree
        flushes every as many entries again. The first ``start`` entries are already in the
        tree - the fill handed them over as they came - so only what ends after them is done;
        ``columns`` hold the entries from ``base`` on, which a tree fed as it is filled is
        given no more than.
        """
        every = self.auto_flush if first is None else first
        if every > 0:
            tree.auto_flush = every
        ended = set(self.clusters) | self._autoflushed(every)
        stops = sorted(stop for stop in {*ended, *self.flushes, self.entries} if stop > 0)
        for low, stop in zip([0, *stops[:-1]], stops, strict=True):
            if stop <= start:
                continue  # already in the tree, flush and save done with it
            rows = np.arange(max(low, start), stop) - base
            tree.extend({key: take(values, rows) for key, values in columns.items()})
            self._ended(tree, stop, finish or stop in ended)
            self._saved(tree, stop, first, every)

    def _saved(self, tree: Any, stop: int, first: int | None, every: int) -> None:
        """The auto-save a cluster ending at ``stop`` makes, if it makes one.

        The first autoflush sets ``fAutoSave`` to the entries it flushed at, and ``TTree::Fill``
        saves the tree at every entry count divisible by it - the flush it set it at, and each
        later one. ROOT sets it whether the flush came from its own thirty-million-byte rule or
        from ``SetAutoFlush(n)``, and the multiple it works out is what decides: a tree flushed
        every eight thousand entries at a few kilobytes apiece is told to save every twenty-four
        thousand, so its first flush saves nothing and only its ``Write`` is in the file. The
        oracle, measured both ways: ``SetAutoFlush(-4000)`` over 20000 ``Int_t`` entries saves
        at 7983 and 15966 uncompressed and only ever at 7983 compressed - ``fAutoSave`` 23949
        there - and ``SetAutoFlush(500)`` over 2000 entries writes one key, ``fAutoSave`` 145000.
        ``fAutoSave`` itself holds that count, at ROOT's own three hundred million until the
        first autoflush comes, which no entry count is a multiple of.
        """
        if stop == first:
            tree.optimise_baskets(every)
            before = tree.zipped_before or tree.tot_bytes()
            tree.auto_save = self.auto_save = _autosave(self.auto_save, first or 0, before)
        if tree.auto_save and stop % tree.auto_save == 0:
            tree.autosave()


    def _ended(self, tree: Any, stop: int, flushed: bool) -> None:
        """What ends at ``stop``: a cluster ``FlushBaskets`` marked, or - when the baskets go
        out there at all - one the autoflush or ``Write`` sends out unmarked."""
        if stop in self.clusters:
            tree.flush()
        elif flushed:
            tree._flush_all()  # TTree::Write sends every basket out, the last ones with it

    def reset(self) -> None:
        """Forget every entry, keeping the branches: ``TTree::Reset``."""
        for slot in self.slots.values():
            slot.pending, slot.chunks = [], []  # the branches and their titles stay
        self.entries = self.raw = 0
        self.clusters = []
        self.flushes = []
        # A tree already laid out in the file cannot be rewound: what it wrote stays there,
        # as ROOT's own baskets stay, and the entries filled from here are a tree of their own.
        self.live, self.live_done = None, True


def _autosave(given: int, first: int, taken: int) -> int:
    """``fAutoSave`` as ``TTree::Fill`` sets it at the first autoflush, ``first`` entries in.

    ``given`` is what it was: so many bytes, negated - ROOT's default is three hundred million
    - which become the most whole clusters that stay within them, at least one, so the tree is
    saved there and then when a cluster already passes them; or so many entries, which become
    whole clusters too. A cluster is ``taken`` to be the compressed bytes of the baskets that
    had filled by then, the rest of them not - or, where none had, every byte unpacked.
    """
    if given >= 0:
        return first * (given // first)
    return max(first, first * ((-given // max(taken, 1)) // first))


def _told(every: int, auto_save: int, zipped: int) -> int:
    """``fAutoSave`` at the first autoflush for a tree the program told when to save.

    ``TTree::SetAutoSave(n)`` with a positive ``n`` is kept as the largest multiple of the
    entries the tree now flushes at that is no greater than ``n`` - ``fAutoFlush *
    (fAutoSave / fAutoFlush)`` - so a tree told to save every ten entries and flushing at
    ten saves at every ten. Left to ROOT's own default, the count is :func:`_autosave`'s.
    """
    if auto_save <= 0:
        return _autosave(every, zipped)
    return max(1, every * (auto_save // every))


def _bare(directory: Any) -> Any:
    """The writable directory itself, with no key-noting wrapper in front of it.

    A pyroot directory hands out a new wrapper each time one asks where a tree goes - one
    that notes the key in the directory's own list - so what says whether two of them are
    the same place is the directory both wrap.
    """
    return getattr(directory, "_writable", directory)


def _raw_bytes(columns: Mapping[str, Any]) -> float:
    """Most of what the entries come to unpacked, or infinity for a column of objects, whose
    size only writing them says: the bytes a tree's baskets hold, less their keys and tables."""
    total = 0.0
    for values in columns.values():
        flat = values if isinstance(values, np.ndarray) else getattr(values, "flat", None)
        if not isinstance(flat, np.ndarray) or flat.dtype == object:
            return math.inf
        total += flat.nbytes + ROW_TABLE * len(values)
    return total


def _itemsize(code: str) -> int:
    """The bytes one value of a leaf of the type ``code`` takes, or zero for a leaf that is
    not a number of that size - text, a class, or a container, all of which are measured
    as they come."""
    try:
        return int(np.dtype(code).itemsize)
    except (TypeError, ValueError):
        return 0


def memory_tree(name: str, write: Any, compression: tuple[str | None, int | None] = ZLIB) -> Any:
    """A tree written by ``write(directory)`` into a ROOT file in memory, and read back.

    This is how anything here that is not in a file yet - a tree being
    filled, the entries an entry list picks - is read by the same reader as
    everything that is. It is compressed as the file it would go to would
    compress it - ROOT's zlib at level 1 unless that file says otherwise - so
    what its baskets took on file is what they will take.
    """
    from ...file import open_root

    return open_root(io.BytesIO(in_memory(write, compression)))[name]


def in_memory(write: Any, compression: tuple[str | None, int | None] = ZLIB) -> bytes:
    """The bytes of a ROOT file in memory that ``write(directory)`` wrote into, compressed
    as ``compression`` says."""
    from ...writer import create

    algorithm, level = compression
    buffer = io.BytesIO()
    with create(buffer, compression=algorithm, level=level) as out:
        write(out)
    return buffer.getvalue()
