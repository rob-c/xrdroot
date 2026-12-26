"""What a tree looks like once it has been read: columns you can ask for.

The unit of I/O is the basket - a compressed block of consecutive entries for
one branch - and everything here is arranged around that. Asking for entries
100 to 200 reads the baskets that hold them and nothing else, which is what
makes it reasonable to iterate a hundred-gigabyte tree over the network from a
laptop: the bytes that cross the wire are the ones asked for.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from .buffer import Buffer, gather
from .compression import decompress
from .drawable import Drawable
from .errors import ROOTError, UnsupportedFeatureError
from .interp import (
    Arrays,
    Column,
    Each,
    Flat,
    Members,
    Refused,
    Rows,
    Values,
    build,
    element_named,
)
from .jagged import Jagged as Jagged
from .jagged import _bounds as _bounds
from .jagged import concatenate as concatenate
from .jagged import scattered as scattered
from .jagged import take as take
from .leaflist import walkable, walked
from .objects import Clustering

if TYPE_CHECKING:
    from .file import Source
    from .objects import BranchRecord, FriendRecord, LeafRecord

__all__ = ["Jagged", "Branch", "Group", "TTree", "AHEAD"]

#: Entries per step when iterating, if nobody says otherwise.
DEFAULT_STEP = 10_000

#: How many bytes of one branch's baskets are read in a single request.
AHEAD = 1 << 20

#: How wide the read-ahead window a network read is served from is: four times the run it
#: brings back, so a request never straddles two windows and every branch of a tree shares one.
WINDOW = 4 * AHEAD

#: How many entries of whole objects one branch decodes for a formula and keeps: a draw
#: asks for a tree's entries once per expression, at most this many at a time.
REMEMBERED = 100_000

#: The decoded size of a basket that is small enough to keep however little of it was read. A
#: basket of a hundred thousand entries decodes to megabytes and a page of rows asks for a
#: hundred of them, so a branch that keeps what such a read used is the whole tree's first basket
#: held for a page nobody scrolled; a basket of a few hundred kilobytes costs little either way.
SMALL_BASKET = 1 << 18

#: ``TBasket::EIOBits::kGenerateOffsetMap``: the one IO feature ROOT 6.40 defines, which says a
#: basket's writer left out the table of where each entry begins and left it to be worked out.
GENERATE_OFFSET_MAP = 1

#: What ``TBasket``'s flag byte adds to itself for a basket that holds no such table: ROOT's own
#: ``flag += 80``, the rest of the byte saying what else the basket carries.
_GENERATED = 80


class BasketIOFeatures(ROOTError):
    """A basket written with an IO feature this release does not have.

    ROOT refuses such a basket rather than guess: the bits say how its entries are laid out, and
    reading it as though they were absent would be a misreading of the data rather than a
    missing feature. The seek point of the record comes along, because the message ROOT prints
    names the byte it was found at.
    """

    def __init__(self, bits: int, seek: int = 0) -> None:
        super().__init__(
            f"the basket at byte {seek} carries the IO-feature bits {bits:08b}, and only "
            f"{GENERATE_OFFSET_MAP:08b} - kGenerateOffsetMap - is a feature this release knows, "
            f"so its entries cannot be read"
        )
        #: What ``fIOBits`` said, and where the basket's record begins.
        self.bits = bits
        self.seek = seek


def _checked_bits(bits: int, seek: int) -> int:
    """The bits a basket was written with, refused if any of them is one this release lacks."""
    if bits & ~GENERATE_OFFSET_MAP:
        raise BasketIOFeatures(bits, seek)
    return bits


def _ahead_run(
    seeks: Sequence[int], sizes: Sequence[int], index: int, count: int, span: int
) -> list[int]:
    """The baskets one read can bring back with basket ``index``: those after it, in order.

    A basket stops the run when it does not lie after the bytes already taken
    - a tree that flushed more than once writes its baskets out of order - or
    when bringing it would pass ``span``. Baskets kept inside the branch
    itself have no seek point, so a run ends where those begin. A ``span`` of
    zero asks for nothing but the basket itself.
    """
    start = seeks[index]
    end = start + sizes[index]
    run = [index]
    for other in range(index + 1, min(count, len(seeks))):
        if seeks[other] < end or seeks[other] + sizes[other] - start > span:
            break
        end = seeks[other] + sizes[other]
        run.append(other)
    return run


def _remote(source: Source) -> int:
    """How many bytes of a branch read ahead: :data:`AHEAD` over a network, nothing locally."""
    return AHEAD if "://" in str(source.name) else 0


class Basket:
    """One compressed block of entries, decompressed and ready to slice.

    Nearly always a record of its own somewhere else in the file, which is
    what makes reading a range of entries cheap. A tree small enough never to
    have flushed one keeps its baskets inside the branch instead, and those
    arrive with their bytes already in hand.
    """

    __slots__ = ("keylen", "nevsize", "nevbuf", "last", "data", "offsets",
                 "io_bits", "generated", "read_offsets")  # fmt: skip

    def __init__(
        self,
        keylen: int,
        nevsize: int,
        nevbuf: int,
        last: int,
        data: bytes,
        offsets: np.ndarray[Any, Any],
        io_bits: int = 0,
        generated: bool = False,
        read_offsets: bool = False,
    ) -> None:
        self.keylen = keylen
        self.nevsize = nevsize
        self.nevbuf = nevbuf
        self.last = last
        self.data = data
        #: Where each entry's run begins in the payload, as one table of ``int32`` - the width the
        #: file wrote it in - and empty when the entries are all the same length. An array and not
        #: a list of ints: a basket of ninety thousand entries is ninety thousand Python objects as
        #: a list, three megabytes for a table the file wrote in four bytes each, and a tree keeps
        #: one basket per branch for the rest of the session.
        self.offsets = offsets
        #: ``fIOBits``: the IO features the basket's writer used, which is one bit in ROOT 6.40 -
        #: ``kGenerateOffsetMap``, saying the table of where each entry begins was left to the
        #: reader to work out.
        self.io_bits = io_bits
        #: Whether the file left that table out, so that one has to be worked out from the entries
        #: themselves - which a :class:`Branch` does once it knows the leaf counting them.
        self.generated = generated
        #: Whether the file wrote the table of where each entry begins and this read took it:
        #: ROOT's ``fReadEntryOffset``, false for a basket whose offsets were left to be worked
        #: out and for one whose entries are all one size.
        self.read_offsets = read_offsets

    @classmethod
    def keyed(cls, source: Source, seek: int, nbytes: int, has_offsets: bool) -> Basket:
        """The usual kind: a record of its own, read from where the branch says."""
        return cls.parsed(source.read(seek, nbytes), has_offsets)

    @classmethod
    def parsed(cls, raw: bytes, has_offsets: bool) -> Basket:
        """One basket, out of the bytes a read brought - which may hold others after it."""
        from .file import Key, _check_key_blocks

        head = Buffer(raw)
        key = Key(head)
        head.i16()  # the basket's own version, which adds nothing we use
        head.i32()  # the buffer size it was built with
        nevsize = head.i32()
        io_bits = 0
        if nevsize < 0:  # a negative size means a byte of IO-feature bits follows it
            nevsize = -nevsize
            io_bits = _checked_bits(head.u8(), key.seek_key)
        nevbuf, last = head.i32(), head.i32()
        flag = head.u8()
        generated = flag >= _GENERATED
        kept = has_offsets and not generated and flag % 10 != 2

        payload = raw[key.keylen : key.nbytes]
        if key.compressed:
            _check_key_blocks(payload, key.objlen)
            data = decompress(payload, key.objlen)
        else:
            data = payload
        offsets = np.zeros(0, dtype=np.int32)
        if kept:
            at = Buffer(data, key.keylen)
            at.pos = last
            offsets = at.run(at.i32(), "int32")
        return cls(key.keylen, nevsize, nevbuf, last, data, offsets, io_bits, generated, kept)

    @classmethod
    def inline(cls, buf: Buffer) -> Basket | None:
        """A basket written into the branch record, bytes and all.

        ``None`` says this one kept no bytes and the branch's seek point is
        where they are, which is how a tree that was flushed writes the
        placeholders it has already emptied.
        """
        from .file import Key

        key = Key(buf)
        version = buf.i16()
        buf.i32()  # the buffer size it was built with
        nevsize = buf.i32()
        io_bits = 0
        if nevsize < 0:
            nevsize = -nevsize
            io_bits = _checked_bits(buf.u8(), key.seek_key)
        nevbuf, last = buf.i32(), buf.i32()
        written = buf.u8()
        generated = bool(written >= _GENERATED)
        flag, offsets = _inline_offsets(buf, written, nevbuf)
        if flag != 1 and flag <= 10:
            return None
        size = last if version > 1 else buf.i32()
        payload = buf.take(size)
        return cls(key.keylen, nevsize, nevbuf, last, payload[key.keylen :], offsets,
                   io_bits, generated, bool(len(offsets)))  # fmt: skip

    def start_of(self, entry: int, offset: int) -> int:
        """Where a leaf's bytes for one entry begin, in the payload."""
        if len(self.offsets):
            return int(self.offsets[entry]) - self.keylen + offset
        return entry * self.nevsize + offset

    def end_of(self, entry: int) -> int:
        """Where the entry after this one begins, for a row of unknown length."""
        boundary = self.offsets[entry + 1] if entry + 1 < self.nevbuf else self.last
        return boundary - self.keylen

    def starts(self, low: int, high: int, offset: int) -> np.ndarray[Any, Any]:
        """:meth:`start_of` for every entry from ``low`` up to ``high``, at once."""
        if len(self.offsets):
            return np.asarray(self.offsets[low:high], dtype=np.int64) - self.keylen + offset
        return np.arange(low, high, dtype=np.int64) * self.nevsize + offset

    def ends(self, low: int, high: int) -> np.ndarray[Any, Any]:
        """:meth:`end_of` for every entry from ``low`` up to ``high``, at once."""
        table = np.append(np.asarray(self.offsets[: self.nevbuf], dtype=np.int32), self.last)
        return table[low + 1 : high + 1].astype(np.int64) - self.keylen


def _leaf_names(title: str) -> set[str]:
    """The names a leaf's title spells: its own, and those of a list of leaves.

    A branch's title is the leaf list it was given - ``x[3]/D``, ``ny/i:y[ny]/I``, ``z`` - and
    each name in it is one a ``branch.leaf`` name may use.
    """
    found: set[str] = set()
    for part in str(title).split(":"):
        name = part.split("[")[0].split("/")[0].strip()
        if name:
            found.add(name)
    return found


def _held_on(basket: Basket, taken: int) -> bool:
    """Whether a basket is worth keeping after a read took ``taken`` of its entries, as
    :func:`_share_of` counts them.

    A page of rows is a hundred entries of a basket that may hold a hundred thousand, and what it
    takes out of the megabytes the basket decoded to is a few bytes each: keeping one of those per
    branch is a page of rows costing the whole tree's first basket, every variable-length branch
    of it. A basket read nearly whole is the one the next step asks the rest of, and a small one
    is worth little either way. A read of :data:`DEFAULT_STEP` entries or more is no page: it is
    a step of a loop, and a basket of a million entries dropped after each step of it would be
    fetched and decoded ten times over.
    """
    large = taken * 4 >= basket.nevbuf or taken >= DEFAULT_STEP
    return large or len(basket.data) <= SMALL_BASKET


def _share_of(read: int, taken: int) -> int:
    """What a read of ``read`` entries counts as having taken from a basket it took ``taken`` of.

    A step of a loop may end a few entries into a basket, and the next step wants the rest of
    it: however thin the slice, the basket is worth what the whole step is.
    """
    return read if read >= DEFAULT_STEP else taken


def _inline_offsets(buf: Buffer, flag: int, entries: int) -> tuple[int, np.ndarray[Any, Any]]:
    """Where each entry's run begins inside a basket held in the branch, as one table of offsets.

    An array and not a list of ints: a basket of ninety thousand entries is ninety thousand
    Python objects when it is a list - three megabytes for a table of numbers the file wrote in
    four bytes each - and a tree keeps one such basket per branch for the rest of the session.
    """
    empty = np.zeros(0, dtype=np.int32)
    if flag >= 80:
        return flag - 80, empty  # offsets dropped; derive them from entry size
    if flag % 10 != 1 or not entries:
        return flag, empty
    offsets = buf.run(buf.i32(), "int32")
    if 20 < flag < 40:  # the top byte is a displacement, not a place
        offsets = offsets & 0xFFFFFF
    if flag > 40:
        buf.run(buf.i32(), "int32")  # displacements into a tree of objects
    return flag, offsets


class Branch:
    """One column of a tree: a name, a type, and the entries under it.

        >>> tree["pt"].array(0, 1000)              # doctest: +SKIP
        array([22.5, 19. , ...], dtype=float32)

    A branch holding several leaves appears once per leaf, named
    ``branch.leaf``, which is how ROOT itself writes such a name.
    """

    __slots__ = ("name", "record", "leaf", "column", "counter", "_source", "_cached",
                 "_ahead", "_whole", "_share")  # fmt: skip

    def __init__(
        self,
        name: str,
        record: BranchRecord,
        leaf: LeafRecord,
        column: Column,
        source: Source,
    ) -> None:
        self.name = name
        self.record = record
        self.leaf = leaf
        #: How this column's bytes turn into values.
        self.column = column
        #: The branch whose leaf counts this one's rows, which a basket with no table of entry
        #: offsets is read with; ``None`` for a column no counter sizes. The tree wires it up.
        self.counter: Branch | None = None
        self._source = source
        self._cached: tuple[int, Basket] | None = None
        #: The baskets the last read brought along with the one asked for.
        self._ahead: dict[int, Basket] = {}
        #: The whole objects of the last range read for a formula: its ends, and its objects.
        self._whole: tuple[int, int, list[Any]] | None = None
        #: How many entries of the basket being read this read wants, set by :meth:`_spans`.
        self._share = 0

    def __repr__(self) -> str:
        return f"<Branch {self.name!r} of {self.typename or self.leaf.classname}>"

    def __len__(self) -> int:
        return self.num_entries

    @property
    def title(self) -> str:
        return self.leaf.title

    @property
    def num_entries(self) -> int:
        return self.record.entries

    @property
    def typename(self) -> str | None:
        """``'float32'``, ``'list[str]'``, or ``None`` if it cannot be decoded."""
        return self.column.typename

    @property
    def length(self) -> int:
        """How many values each entry holds, for a column of fixed-size arrays.

        ``1`` for a plain number, ``10`` for ``x[10]``, which a fixed column
        gives back as an array of shape ``(entries, 10)``. A variable column
        says ``1`` here and means the lengths in :class:`Jagged` instead.
        """
        return self.column.length if isinstance(self.column, Flat) else 1

    @property
    def is_jagged(self) -> bool:
        """Does the number of values per entry change from entry to entry?"""
        return isinstance(self.column, Rows)

    @property
    def whole(self) -> bool:
        """Does it hold one whole object per entry, an unsplit class the file streams?"""
        return bool(self.record.whole)

    @property
    def num_baskets(self) -> int:
        return max(len(self.record.basket_seek), len(self.record.baskets))

    def _refuse_if_unreadable(self) -> None:
        if isinstance(self.column, Refused):
            raise UnsupportedFeatureError(
                f"{self.name!r} holds {self.column.reason}; tree.unreadable lists every "
                f"column this file has that cannot be read, each with its reason"
            )
        if self.is_jagged and len(self.record.leaves) > 1 and not walkable(self.record):
            raise UnsupportedFeatureError(
                f"{self.name!r} is a variable-length leaf sharing a branch with "
                f"{len(self.record.leaves) - 1} others, where the file does not say alone how "
                f"long each row is; write it as its own branch and it reads"
            )

    def _bounds(self, entry_start: int, entry_stop: int | None) -> tuple[int, int]:
        return _bounds(self.num_entries, entry_start, entry_stop)

    def _spans(self, start: int, stop: int) -> Iterator[tuple[int, int, int]]:
        """Which baskets hold ``[start, stop)``, and the part of each to take.

        Each span leaves in :attr:`_share` how many of the basket's entries this read wants, which
        is what :meth:`basket` decides whether the decoded basket is worth keeping by.
        """
        bounds = self.record.basket_entry
        for index in range(self.num_baskets):
            low, high = bounds[index], bounds[index + 1]
            if high <= start or low >= stop:
                continue
            self._share = _share_of(stop - start, min(stop, high) - max(start, low))
            yield index, max(start, low) - low, min(stop, high) - low

    def basket(self, index: int) -> Basket:
        """Read one basket, remembering the last so a small step is not a reread.

        What is remembered is decided by :func:`_held_on` from the part of the basket the read
        asked for - :attr:`_share`, which :meth:`_spans` left there - because a basket of a
        hundred thousand entries decoded for a page of a hundred rows is a page of rows costing
        the tree's whole first basket.
        """
        held = self.record.baskets[index] if index < len(self.record.baskets) else None
        if held is not None:
            return held  # already here, and never on its own
        if self._cached is not None and self._cached[0] == index:
            return self._cached[1]
        basket = self._ahead.get(index)
        if basket is None:
            basket = self._read_ahead(index)
        self._cached = (index, basket) if _held_on(basket, self._share) else None
        return basket

    def _read_ahead(self, index: int) -> Basket:
        """Read this basket, and the ones one request can bring with it.

        A branch's baskets are spread through the file, interleaved with every
        other branch's, and a file on a network pays a round trip per read: a
        megabyte at a time is what turns a whole tree's baskets into a few
        hundred reads instead of thousands. The bytes between them are the
        other branches' baskets, which a walk over every column reads anyway;
        a branch read for a few entries at a time over-reads by at most
        :data:`AHEAD` bytes. A local file pays no round trip, so it is read a
        basket at a time as it always was.
        """
        source = self._source
        if self.record.file_name:
            from .friends import basket_source

            source = basket_source(self.record.file_name, source)
        streamed = source.stream()
        if streamed is not None:
            found = streamed.take(self.record, index)
            if found is not None:
                self._ahead = {}
                return self._mapped(cast(Basket, found), index)
        basket = self._read_run(source, index)
        if streamed is not None:
            streamed.served(self.record, max(self._ahead, default=index))
        return basket

    def _mapped(self, basket: Basket, index: int) -> Basket:
        """A basket with its table of where each entry begins filled in, if the file left it out.

        ``TBasket::EIOBits::kGenerateOffsetMap`` says a basket carries no such table because one
        can be worked out: each entry is as long as the leaf counting it says, and the counter is
        a branch of the same tree, whose values are read as any other's are.
        """
        column, counter = self.column, self.counter
        if not basket.generated or not isinstance(column, Rows) or counter is None:
            return basket
        start, stop = self.record.basket_entry[index], self.record.basket_entry[index + 1]
        counts = np.asarray(counter.array(start, stop), dtype=np.int64).reshape(-1)
        lengths = counts[: stop - start - 1] * column.itemsize + column.header
        offsets = np.empty(stop - start, dtype=np.int32)
        offsets[0] = basket.keylen
        offsets[1:] = basket.keylen + np.cumsum(lengths)
        basket.offsets = offsets
        return basket

    def _read_run(self, source: Source, index: int) -> Basket:
        """This basket, in one read with the ones after it that are near enough."""
        seeks, sizes = self.record.basket_seek, self.record.basket_bytes
        has_offsets = self.record.entry_offset_len > 0
        run = _ahead_run(seeks, sizes, index, self.num_baskets, _remote(source))
        self._ahead = {}
        if len(run) == 1:
            return self._mapped(
                Basket.keyed(source, seeks[index], sizes[index], has_offsets), index
            )
        start, end = seeks[index], seeks[run[-1]] + sizes[run[-1]]
        raw = source.window(start, end - start, WINDOW)
        self._ahead = {
            other: self._mapped(
                Basket.parsed(raw[seeks[other] - start : seeks[other] - start + sizes[other]],
                              has_offsets),
                other,
            )
            for other in run
        }
        return self._ahead[index]

    def array(
        self, entry_start: int = 0, entry_stop: int | None = None, *, entries: Any = None
    ) -> Any:
        """The values for a range of entries, or for the entries named.

        Fixed-size columns come back as a NumPy array - one value per entry, or
        ``length`` of them one after another - variable ones as
        :class:`Jagged`, and anything that is neither - strings, lists of
        lists, maps - as a list with one Python value per entry.

        ``entries`` picks entries rather than a range of them: an array of
        entry numbers, a mask of one bool per entry, or an
        :class:`~.entries.EntryList`. Only the baskets holding one of them
        are read, and the values come back in the order the entries were asked
        for in.
        """
        if entries is not None:
            from .entries import selected

            return self.pick(selected(entries, self.num_entries))
        self._refuse_if_unreadable()
        start, stop = self._bounds(entry_start, entry_stop)
        column = self.column
        if walkable(self.record):
            return walked(self, start, stop)
        if isinstance(column, Values):
            return self._objects(column, start, stop)
        if isinstance(column, Rows):
            return self._rows(column, start, stop)
        assert isinstance(column, Flat)
        return self._flat(column, start, stop)

    def pick(self, rows: np.ndarray[Any, Any]) -> Any:
        """The values of the entries numbered in ``rows``, reading only their baskets.

        The entries are sorted into the baskets that hold them, each basket
        is read once for the span from its first wanted entry to its last,
        and what is wanted of that span is taken; the pieces are put back in
        the order ``rows`` asked for them in.
        """
        bounds = self.record.basket_entry[: self.num_baskets + 1]

        def read(_home: int, inside: np.ndarray[Any, Any]) -> Any:
            low = int(inside[0])
            return take(self.array(low, int(inside[-1]) + 1), inside - low)

        return scattered(rows, bounds, read, lambda: self.array(0, 0))

    def _flat(self, column: Flat, start: int, stop: int) -> Any:
        size = column.length * column.itemsize
        offset = self.leaf.offset
        pieces = []
        for index, low, high in self._spans(start, stop):
            basket = self.basket(index)
            if not len(basket.offsets) and offset == 0 and basket.nevsize == size:
                pieces.append(basket.data[low * size : high * size])  # the whole run at once
            else:
                starts = basket.starts(low, high, offset)
                pieces.append(gather(basket.data, starts, np.full(len(starts), size)))
        values = column.decode(b"".join(pieces))
        return values.reshape(-1, column.length) if column.length > 1 else values

    def _rows(self, column: Rows, start: int, stop: int) -> Jagged:
        pieces = []
        counts = [np.zeros(0, np.int64)]
        for index, low, high in self._spans(start, stop):
            basket = self.basket(index)
            at, end = column.spans(basket, low, high, self.leaf.offset)
            # An entry holding no objects keeps no bytes at all - ROOT writes neither a
            # marker nor a count for it - so its row starts past its own end, which is
            # no values rather than a row of negative length.
            at = np.minimum(at, end)
            count, piece = column.taken(basket.data, at, end)
            counts.append(count)
            pieces.append(piece)
        values = column.decode(b"".join(pieces))
        lengths = np.concatenate(counts)
        offsets = np.zeros(len(lengths) + 1, np.int64)
        np.cumsum(lengths, out=offsets[1:])
        return Jagged(values, offsets)

    def objects(self, entry_start: int = 0, entry_stop: int | None = None) -> list[Any]:
        """The whole objects of a range of entries, kept where a formula cannot change them.

        A tree whose objects are not split into branches is read an object at a
        time, each walk over its members costing what the whole class costs - and
        ``TTree::Draw`` asks for the same entries once per expression, so sixty
        draws of one tree decode its objects sixty times over. A formula takes
        one member out of each object and drops it, so nothing it can reach is
        the object itself, and the last range read is kept for the next reader.
        What is handed back is then the same dictionaries twice, which is why
        only a reader that keeps them to itself asks for them this way:
        :meth:`array` decodes afresh.
        """
        if not isinstance(self.column, Values) or walkable(self.record):
            return cast(list[Any], self.array(entry_start, entry_stop))
        self._refuse_if_unreadable()
        start, stop = self._bounds(entry_start, entry_stop)
        if self._whole is not None and self._whole[:2] == (start, stop):
            return self._whole[2]
        objects = self._objects(self.column, start, stop)
        if stop - start <= REMEMBERED:
            self._whole = (start, stop, objects)
        return objects

    def _objects(self, column: Values, start: int, stop: int) -> list[Any]:
        if isinstance(column, Arrays):
            return self._arrays(column, start, stop)
        out: list[Any] = []
        for index, low, high in self._spans(start, stop):
            basket = self.basket(index)
            reader = Buffer(basket.data, basket.keylen)
            for entry in range(low, high):
                at = basket.start_of(entry, self.leaf.offset) + basket.keylen
                out.append(self._object(column, reader, basket, entry, at))
        return out

    def _arrays(self, column: Arrays, start: int, stop: int) -> list[Any]:
        """The arrays of every object of a collection, as long as the branch beside says."""
        assert column.counts is not None  # the tree gives it, or refuses the column
        counts = column.counts(start, stop)
        out: list[Any] = []
        for index, low, high in self._spans(start, stop):
            basket = self.basket(index)
            reader = Buffer(basket.data, basket.keylen)
            for entry in range(low, high):
                at = basket.start_of(entry, self.leaf.offset) + basket.keylen
                out.append(column.arrays(reader, at, counts[len(out)]))
        return out

    @staticmethod
    def _object(column: Values, reader: Buffer, basket: Basket, entry: int, at: int) -> Any:
        """One entry's value; for each object of a split collection, the entry's list of them."""
        if isinstance(column, Each):
            return column.items(reader, at, basket.end_of(entry) + basket.keylen)
        return column.value(reader, at)


class _MemberColumn:
    """Project an unsplit record without losing its stored precision or collection shape."""

    record = None
    length = 1
    projected = True

    def __init__(self, parent: Branch, path: tuple[str, ...], typename: str,
                 many: bool, vector: bool) -> None:
        self._parent, self._path = parent, path
        self.name = ".".join((parent.name, *path))
        self.typename = typename
        self.leaf = parent.leaf
        self.is_jagged = many or vector
        self._many = many

    def __len__(self) -> int:
        return len(self._parent)

    def array(self, entry_start: int = 0, entry_stop: int | None = None,
              *, entries: Any = None) -> Any:
        return self._column(self._parent.array(entry_start, entry_stop, entries=entries))

    def pick(self, rows: np.ndarray[Any, Any]) -> Any:
        return self._column(self._parent.pick(rows))

    def _get(self, row: Any) -> Any:
        for step in self._path:
            row = row[step]
        return row

    def _column(self, rows: Any) -> Any:
        if self._many:
            values = [[self._get(item) for item in row] for row in rows]
        else:
            values = [self._get(row) for row in rows]
        if not self.is_jagged:
            return values if self.typename == "str" else np.asarray(values, dtype=self.typename)
        offsets = np.zeros(len(values) + 1, dtype=np.int64)
        np.cumsum([len(row) for row in values], out=offsets[1:])
        flat = np.fromiter((item for row in values for item in row),
                           dtype=self.typename, count=int(offsets[-1]))
        return Jagged(flat, offsets)


def _member_path(layouts: Any, classname: str, path: tuple[str, ...]) -> Any:
    for step in path:
        field = layouts.get(classname, {}).get(step)
        if field is None or field.count or field.dims:
            return None
        classname = field.typename
    return classname


def _embedded_column(branch: Branch, member: str) -> _MemberColumn | None:
    spelling = branch.record.classname.removeprefix("std::")
    many = spelling.startswith("vector<")
    classname = spelling[7:-1].strip() if many else spelling
    layouts = branch._source.streamers()
    path = tuple(member.split("."))
    name = _member_path(layouts, classname, path)
    if name is None:
        # Whole-object expressions also offer a member of a nested object by its short name.
        paths = [(key, *path) for key in layouts.get(classname, {})]
        matches = [(p, t) for p in paths if (t := _member_path(layouts, classname, p))]
        if len(matches) != 1:
            return None
        path, name = matches[0]
    return _typed_column(branch, path, name, many)


def _typed_column(
    branch: Branch, path: tuple[str, ...], name: str, many: bool
) -> _MemberColumn | None:
    from .cxx import Prim, Seq, Str, parse

    kind = parse(name)
    if isinstance(kind, Str) and not many:
        return _MemberColumn(branch, path, "str", False, False)
    if isinstance(kind, Seq) and not many and isinstance(kind.item, Prim):
        return _MemberColumn(branch, path, kind.item.typename, False, True)
    if isinstance(kind, Prim):
        return _MemberColumn(branch, path, kind.typename, many, False)
    return None


class Group(Branch):
    """A split C++ object, put back together from the branches under it.

        >>> tree["evt"].array(0, 1)                # doctest: +SKIP
        [{'I32': -1, 'Str': 'evt-000', 'P3': {'Px': -1, 'Py': -1.0, 'Pz': -1}}]

    ROOT splits an object into one branch per member and leaves the object
    itself holding nothing at all. Every member is readable on its own - and
    reading them on their own is what makes a large file cheap to walk - so
    this is a convenience rather than the only way in: it reads the same
    baskets and pays the same price, and gives back the object per entry
    instead of the columns across entries.

    A member this reader will not decode is left out of the dictionary and
    named in :attr:`unreadable`, which is the same sentence ``tree.unreadable``
    gives for it under its own name.
    """

    __slots__ = ("members", "_branches")

    def __init__(
        self,
        name: str,
        record: BranchRecord,
        leaf: LeafRecord,
        source: Source,
    ) -> None:
        super().__init__(name, record, leaf, Members(), source)
        #: The member's own name, against the branch name it is kept under.
        self.members: dict[str, str] = {}
        #: The branches of its own members only: the tree's full map would point back at
        #: this group, keeping the tree and its file alive in a reference cycle.
        self._branches: dict[str, Branch] = {}

    def __repr__(self) -> str:
        return f"<Group {self.name!r} of {len(self.members)} members>"

    @property
    def unreadable(self) -> dict[str, str]:
        """The members left out of each dictionary, and why."""
        return {
            member: column.reason
            for member, label in self.members.items()
            if isinstance(column := self._branches[label].column, Refused)
        }

    def array(
        self, entry_start: int = 0, entry_stop: int | None = None, *, entries: Any = None
    ) -> list[dict[str, Any]]:
        """One dictionary per entry, a key for each member that reads."""
        if entries is not None:
            return list(super().array(entries=entries))
        start, stop = self._bounds(entry_start, entry_stop)
        return self._assemble(max(stop - start, 0), lambda branch: branch.array(start, stop))

    def pick(self, rows: np.ndarray[Any, Any]) -> list[dict[str, Any]]:
        """One dictionary for each entry numbered in ``rows``, read member by member."""
        return self._assemble(len(rows), lambda branch: branch.pick(rows))

    def _assemble(self, count: int, read: Any) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = [{} for _ in range(count)]
        for member, label in self.members.items():
            branch = self._branches[label]
            if isinstance(branch.column, Refused):
                continue
            values = read(branch)
            plain = isinstance(values, np.ndarray) and values.ndim == 1
            for index, row in enumerate(rows):
                row[member] = values[index].item() if plain else values[index]
        return rows


class TTree(Drawable):
    """A tree, and the columns in it.

        >>> tree                                   # doctest: +SKIP
        <TTree 'events' with 4 branches and 1000 entries>
        >>> for batch in tree.iterate(["pt", "eta"], step=1000):   # doctest: +SKIP
        ...     train(batch["pt"], batch["eta"])

    ``len(tree)`` is the number of entries, because that is what a tree is a
    lot of; the number of columns is ``len(tree.branches)``.

    A tree can have friends - other trees of the same entries, read beside
    it, whether ROOT recorded them in the file or :meth:`add_friend` adds
    them - and a friend's column is asked for by name like one of the tree's
    own: ``tree["alias.branch"]``, or ``tree["branch"]`` when no other tree
    has one of that name.
    """

    __slots__ = (
        "name",
        "title",
        "path",
        "num_entries",
        "branches",
        "unreadable",
        "_source",
        "_friends",
        "_friend_entries",
        "first_friend",
        "missing_friends",
        "_recorded",
        "records",
        "clustering",
        "stream_version",
        "index",
        "aliases",
        "user_info",
        "regrown",
        "_own_names",
        "_top_names",
        "qualified",
        # What formulas learn of the objects the tree holds whole is kept against the
        # tree itself, so a tree has to be pointable at: a table of names lives as long
        # as the tree it was learned from and no longer, and the file goes with it.
        "__weakref__",
    )

    def __init__(
        self,
        name: str,
        title: str,
        num_entries: int,
        records: list[BranchRecord],
        source: Source,
        friends: Sequence[FriendRecord] = (),
    ) -> None:
        self.name = name
        self.title = title
        #: Where in the file it was read from - ``folder/name`` - and empty for a tree made
        #: here: what a window or a saved session needs to open the same tree again, since a
        #: name alone is not unique in a file that keeps its trees in folders.
        self.path = ""
        self.num_entries = num_entries
        self.stream_version = 0
        self._source = source
        self.branches: dict[str, Branch] = {}
        self.unreadable: dict[str, str] = {}
        self._friends: dict[str, Any] = {}
        #: How many entries the longest friend holds: what a tree with none of its own reads.
        self._friend_entries = 0
        #: Whether a bare name several friends have is the first one's, as it is to ROOT's
        #: ``GetBranch``, rather than refused for being no one friend's: what reads the tree
        #: for a ROOT program says so.
        self.first_friend = False
        self.missing_friends: dict[str, Any] = {}
        #: The friends the file recorded, found and opened the first time a
        #: friend is asked for rather than every time a tree is opened.
        self._recorded = list(friends)
        #: The branches at the top of the tree, each with the branches under it.
        self.records = list(records)
        #: How the file says the entries are grouped into clusters.
        self.clustering = Clustering(num_entries)
        #: The ``TTreeIndex`` the file keeps with the tree, if ``BuildIndex`` made one.
        self.index: Any = None
        #: The names the file keeps for expressions - ROOT's ``SetAlias`` - which
        #: :meth:`arrays` takes as its ``aliases``.
        self.aliases: dict[str, str] = {}
        #: The objects the file keeps with the tree, in ROOT's ``GetUserInfo`` list; ``None``
        #: where it has no list.
        self.user_info: Any = None
        #: How many bytes more than its record in the file ROOT 6.40 would write the tree in.
        self.regrown = 0
        #: The name each branch has of its own, by the name it is kept under where the two
        #: differ: a member's branch named as another object's already is, kept under both.
        self._own_names: dict[str, str] = {}
        #: A split member can also be read by its path from the top branch.
        self.qualified: dict[str, str] = {}
        #: Reserve every top-level name before split children can claim it.
        self._top_names = {record.name for record in records}
        for top in records:
            self._add(top, source)
        self._wire_counters()

    def _wire_counters(self) -> None:
        """Give every branch whose rows a counter sizes the branch holding that counter.

        A basket that carries no table of where each entry begins has its offsets worked out from
        the counter's own values, and the counter is a leaf and so a branch of this same tree - a
        bare name for a leaf of its own branch, ``sample.d`` counted by ``sample.i`` for one split
        out of an object. ROOT relinks the two leaves by name when it reads the tree; the leaf
        the file writes inside each member is the same object the counter's branch holds, so the
        two are matched up here by that identity.
        """
        counters = {
            id(branch.leaf): branch
            for branch in self.branches.values()
            if not isinstance(branch, Group)
        }
        for branch in self.branches.values():
            counted = branch.leaf.count
            if counted is not None:
                branch.counter = counters.get(id(counted))

    def _label(self, name: str, top: str) -> str:
        """What a branch named ``name`` under the top branch ``top`` is kept under: its name,
        or - when a branch of another object already has it, as two objects of a class with
        members ``fMer`` both do - the top branch's name and its own, ``top2.fMer``, which is
        what ROOT's ``TTree::GetBranch`` finds the second one by too. So is a base of an object
        whose name has a dot in it, which ROOT's branch of it gives the object's own name."""
        if not top or (name not in self.branches and name not in self._top_names):
            return name
        label = f"{top.rstrip('.')}.{name}"
        self._own_names[label] = name
        return label

    def _add(self, record: BranchRecord, source: Source, top: str = "") -> list[str]:
        """Take in one branch and everything below it; say what it is called.

        A branch that holds no baskets but has branches under it is ROOT's
        way of writing a split object: nothing of it is in the file except
        its members, so it becomes a :class:`Group` over them rather than a
        column that cannot be read. So is the branch a split ``TClonesArray``
        or vector of a class hangs from, whose baskets hold only how many
        objects each entry has.
        """
        from .objects import LeafRecord

        many = len(record.leaves) > 1
        labels = self._add_leaves(record, source, many, top)
        empty = not record.basket_seek or record.collection
        split = record.branches and empty and not many
        below = top or record.name
        if not split:
            self._add_children(record, source, below)
            return labels
        leaf = record.leaves[0] if record.leaves else LeafRecord("TLeafElement")
        name = labels[0] if labels and not many else self._label(record.name, top)
        group = Group(name, record, leaf, source)
        self.branches[name] = group  # in place, where its own leaf was
        self.unreadable.pop(name, None)
        self._add_group_children(record, source, group, below)
        return [name]

    def _add_leaves(
        self, record: BranchRecord, source: Source, many: bool, top: str = ""
    ) -> list[str]:
        labels = []
        for leaf in record.leaves:
            label = self._label(f"{record.name}.{leaf.name}" if many else record.name, top)
            column = self._with_counts(build(record, leaf, source), record.name, top)
            self.branches[label] = Branch(label, record, leaf, column, source)
            # A standalone column already named for a leaf takes precedence in the schema.
            if not many and not top and not record.classname and leaf.name not in self._top_names:
                self.qualified[f"{record.name}.{leaf.name}"] = label
            if isinstance(column, Refused):
                self.unreadable[label] = column.reason
            labels.append(label)
        return labels

    def _with_counts(self, column: Column, name: str, top: str) -> Column:
        """``column`` given what counts its arrays, when it is of those: the member beside it
        that its objects hold the lengths in, whose branch ROOT writes before."""
        if not isinstance(column, Arrays):
            return column
        beside = f"{name.rpartition('.')[0]}.{column.counter}"
        for label in (f"{top}.{beside}", beside):
            if label in self.branches:
                column.counts = self.branches[label].array
                return column
        return Refused(f"an array in each object of a collection counted by {beside}, which "
                       f"is no branch of this tree")  # fmt: skip

    def _add_children(self, record: BranchRecord, source: Source, top: str = "") -> None:
        for child in record.branches:
            self._add(child, source, top)

    def _add_group_children(
        self, record: BranchRecord, source: Source, group: Group, top: str = ""
    ) -> None:
        prefix = f"{record.name}."
        for child in record.branches:
            for label in self._add(child, source, top):
                member = self._own_names.get(label, label).removeprefix(prefix)
                if member == record.name:  # a base named for the object: the class's own name
                    member = element_named(child, source) or member
                group.members[member] = label
                group._branches[label] = self.branches[label]
                self._qualify(top, label)

    def _qualify(self, top: str, label: str) -> None:
        prefix = top.rstrip(".") + "."
        if not label.startswith(prefix):
            self.qualified[prefix + label] = label

    def __repr__(self) -> str:
        return (
            f"<TTree {self.name!r} with {len(self.branches)} branches "
            f"and {self.num_entries} entries>"
        )

    def _repr_html_(self) -> str:
        """A notebook's table of the branches, read from the tree's header alone."""
        from .notebook import tree_table

        return tree_table(self)

    def __len__(self) -> int:
        return self.num_entries

    def __iter__(self) -> Iterator[str]:
        return iter(self.branches)

    def __contains__(self, name: object) -> bool:
        if name in self.branches:
            return True
        if not isinstance(name, str):
            return False
        try:
            return self._befriended(name) is not None or self.leaf_column(name) is not None
        except KeyError:
            return False

    def leaf_column(self, name: str) -> str | None:
        """The column a ``branch.leaf`` name leads to, or ``None``: ``one.x`` for ``one``.

        ROOT names a leaf of a branch after the leaf list the branch was given - ``x`` of
        ``Branch("one", &x, "x[3]/D")`` - and ``TTree::SearchBranchWithCompositeName`` asks the
        branch for that leaf. This kit names the column after the branch and keeps the list's
        name in the leaf's title, so the name with the leaf's own on it finds that column.
        """
        head, _, tail = name.rpartition(".")
        if not head or head not in self.branches:
            return None
        leaf = getattr(self.branches[head], "leaf", None)
        return head if tail in _leaf_names(str(getattr(leaf, "title", ""))) else None

    def __getitem__(self, name: str) -> Any:
        found = self.branches.get(name)
        if found is None:
            found = self._befriended(name)
        if found is None:
            column = self.leaf_column(name)
            found = None if column is None else self.branches[column]
        if found is None:
            raise KeyError(
                f"{name!r} is not a branch of {self.name!r} or of any of its friends; "
                f"there is " + ", ".join(self.branches)
            )
        return found

    @property
    def friends(self) -> dict[str, Any]:
        """The trees read beside this one, by the name each is asked for under.

        Those ROOT recorded in the file are found the first time this is
        asked: a friend in another file is looked for beside this one when
        the file is local, and at the same place on the same server when it
        is not, and is opened then - and closed when this tree's file is.
        """
        while self._recorded:
            from .friends import open_friend

            record = self._recorded[0]
            self.add_friend(open_friend(record, self._source), record.alias)
            self._recorded.pop(0)  # only once found, so a friend not found stays missed
        return dict(self._friends)

    def add_friend(self, other: Any, alias: str | None = None) -> None:
        """Read ``other`` beside this tree, entry for entry, as ROOT's ``AddFriend`` does.

            >>> events.add_friend(f2["weights"], "w")          # doctest: +SKIP
            >>> events["w.nominal"].array(0, 10)

        ``other`` is a :class:`TTree` or a :class:`~.chain.Chain`, and entry
        ``i`` of it is read as entry ``i`` of this tree, as ROOT reads one. A
        friend with fewer entries than this tree is what ROOT warns about and
        does not refuse, so neither does this; a tree with no entries of its
        own - one made only to hold friends, ``new TTree("T","Base of
        friendship"); tree->AddFriend("T",file)`` - reads as many entries as
        its friends hold, though it still says it has none, as ROOT's does.
        Its columns are then here as ``alias.branch`` - the alias is the
        friend's own name unless given - and by their bare names too, when
        neither this tree nor another friend has one of the same name.
        """
        alias = str(alias or other.name)
        if self.num_entries and len(other) != self.num_entries:
            raise ValueError(
                f"{alias!r} has {len(other)} entries and {self.name!r} has "
                f"{self.num_entries}: a friend is read entry for entry, so the two "
                f"have to be the same length"
            )
        if alias in self._friends:
            raise ValueError(f"{self.name!r} already has a friend called {alias!r}; give an alias")
        self._friends[alias] = other
        self._friend_entries = max(self._friend_entries, len(other))
        if self.num_entries == 0:
            # A tree made only to hold friends reads as far as they go, and still says it has
            # no entries of its own - ROOT's GetEntries() is 0 and its Draw walks the friend's.
            self.num_entries = self._friend_entries

    def _befriended(self, name: str) -> Any:
        """A friend's column: ``alias.branch``, or a bare name only one friend has - or,
        with :attr:`first_friend`, the first friend that has it."""
        friends = self.friends
        alias, dot, rest = name.partition(".")
        if dot and alias in friends and rest in friends[alias].keys():
            return friends[alias][rest]
        holders = [alias for alias, tree in friends.items() if name in tree.keys()]
        if len(holders) > 1 and not self.first_friend:
            raise KeyError(
                f"{name!r} is a branch of {len(holders)} friends of {self.name!r} "
                f"({', '.join(holders)}); ask for it as alias.{name}"
            )
        return friends[holders[0]][name] if holders else self._projected(name)

    def _projected(self, name: str) -> Branch | _MemberColumn | None:
        if name in self.qualified:
            return self.branches[self.qualified[name]]
        alias, dot, rest = name.partition(".")
        branch = self.branches.get(alias)
        if dot and branch is not None:
            return _embedded_column(branch, rest) if branch.record.whole else None
        for candidate in self.branches.values():
            if candidate.record.whole:
                column = _embedded_column(candidate, name)
                if column is not None:
                    return column
        return None

    def expect(self, names: Sequence[str], entry: int) -> None:
        """A loop is about to read these columns in order, from ``entry`` on.

        Of a file on a network their first baskets are sent for now, all together. Nothing
        is done for a file that is here, nor for a branch whose baskets are in another file.
        """
        streamed = self._source.stream()
        if streamed is not None:
            found = [self.branches[name].record for name in names if name in self.branches]
            streamed.expect([record for record in found if not record.file_name], entry)

    def keys(self) -> list[str]:
        """Every column, readable here or not."""
        return list(self.branches)

    def readable(self) -> list[str]:
        """The columns this reader can decode, which is what ``arrays`` defaults to.

        A split object is not one of them: its members are already here under
        their own names, and taking both would read every basket twice.
        """
        return [
            name
            for name, branch in self.branches.items()
            if name not in self.unreadable and not isinstance(branch, Group)
        ]

    def groups(self) -> list[str]:
        """The split objects: branches whose members are the branches under them."""
        return [name for name, branch in self.branches.items() if isinstance(branch, Group)]

    def typenames(self) -> dict[str, str]:
        """What each column holds, in Python's words."""
        return {
            name: branch.typename or f"? ({branch.leaf.classname})"
            for name, branch in self.branches.items()
        }

    def show(self) -> str:
        """A one-line-per-column summary, for looking before leaping.

        >>> print(tree.show())                 # doctest: +SKIP
        pt        float32   variable
        nmuon     int32
        """
        lines = []
        for name, branch in self.branches.items():
            kind = branch.typename or f"? ({branch.leaf.classname})"
            lines.append(f"{name:<24} {kind:<10}{' variable' if branch.is_jagged else ''}".rstrip())
        return "\n".join(lines)

    def arrays(
        self,
        names: Sequence[str] | None = None,
        entry_start: int = 0,
        entry_stop: int | None = None,
        *,
        library: str = "np",
        entries: Any = None,
        cut: str | None = None,
        aliases: Mapping[str, str] | None = None,
    ) -> Any:
        """Several columns at once, over the same range of entries.

            >>> tree.arrays(["pt", "eta"], library="pd")      # doctest: +SKIP
            >>> tree.arrays(["pt"], entries=f["selected"])    # doctest: +SKIP
            >>> tree.arrays(["Sum$(jet_pt > 30)"], cut="nJet >= 2")   # doctest: +SKIP

        With no names, every column this reader can decode; the ones it cannot
        are in :attr:`unreadable` with the reason, rather than quietly missing.
        ``library`` says what to hand them back as: ``np``, the default, is a
        dict of NumPy arrays; ``pd``, ``ak``, ``pa`` and ``pl`` are a pandas
        DataFrame, an Awkward Array, an Arrow table and a Polars DataFrame.

        ``entries`` reads the entries named instead of a range: an
        :class:`~.entries.EntryList` - the list for this tree, if it keeps one
        per tree - an array of entry numbers, or a mask of one bool per entry.
        Only the baskets holding them are read.

        A name that is not a branch is a ``TTree::Draw`` expression, given
        back under its own text, and ``cut`` is a selection in the same
        language; ``aliases`` are names standing for expressions, as ROOT's
        ``SetAlias`` makes them. Only the branches they need are read. See
        :mod:`xrdroot.formula.select` for how a cut over a collection applies.
        """
        from .formula.select import select

        return select(
            self,
            names,
            entry_start,
            entry_stop,
            library=library,
            entries=entries,
            cut=cut,
            aliases=aliases,
        )

    def _selected(self, entries: Any) -> np.ndarray[Any, Any]:
        from .entries import selected

        return selected(entries, self.num_entries, self.name, self._source.name)

    def iterate(
        self,
        names: Sequence[str] | None = None,
        *,
        step: int = DEFAULT_STEP,
        entry_start: int = 0,
        entry_stop: int | None = None,
        library: str = "np",
        entries: Any = None,
        cut: str | None = None,
        aliases: Mapping[str, str] | None = None,
    ) -> Iterator[Any]:
        """Walk the tree in batches, reading only what each batch needs.

            >>> for batch in tree.iterate(step=50_000):        # doctest: +SKIP
            ...     ...

        This is the one to reach for over a network: memory is one step, not
        one file, and a tree far larger than the machine goes through it.
        With ``entries``, the batches are ``step`` of the entries named at a
        time rather than ``step`` of the tree's. Expressions, ``cut`` and
        ``aliases`` are as :meth:`arrays` has them, a cut leaving each batch
        shorter than ``step`` by the entries it did not pass.
        """
        if step <= 0:
            raise ValueError("step must be at least one entry")
        chosen: dict[str, Any] = {"library": library, "cut": cut, "aliases": aliases}
        if entries is not None:
            rows = self._selected(entries)
            for at in range(0, len(rows), step):
                yield self.arrays(names, entries=rows[at : at + step], **chosen)
            return
        # The same counting from the end that one branch's ``array`` does, so a
        # negative start or stop means here what it means there.
        at, stop = _bounds(self.num_entries, entry_start, entry_stop)
        while at < stop:
            yield self.arrays(names, at, min(at + step, stop), **chosen)
            at += step
