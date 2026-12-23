"""Writing a ``TTree``: columns declared once, then entries, then baskets.

A tree written here is laid out the way ROOT laid out the trees in
``tests/data`` - a ``TTree`` record holding one ``TBranch`` per column, each
with its own ``TLeaf`` saying what the values are, and the entries themselves
in ``TBasket`` records elsewhere in the file. That is what makes a tree worth
writing rather than an array per column: reading a range of entries back
costs one read per basket it touches, not one read of everything.

A column holds a number per entry, a fixed count of numbers per entry, a run
of numbers whose length changes from entry to entry, or a string. A run is
laid out the way ROOT lays out the leaf-list ``x[nx]/F``: a counter branch of
32-bit ints saying how long each row is, which the data leaf points at, and
baskets that carry a table of where each entry begins - rows of different
lengths cannot be found by arithmetic, so the basket has to say. A string is
a ``TLeafC``, a length and the bytes, with the same table behind it. Split
objects are refused by name rather than approximated, on the same principle
as the rest of the writer: a file ROOT misreads is worse than an error
message.

Entries are buffered a basket at a time, so a tree far larger than memory
costs one basket per column and nothing else. A basket goes out when ROOT's
``TBranch::Fill`` would send it: with the entry after which its wide key, its
entries, twice its table of where they begin and one more entry of that size
reach the basket size - so the same entries land in the same baskets, and
``TTree::Print`` counts the same bytes, as in a file ROOT wrote. The tree's own record has to
say where every basket landed, so it is written when the file closes.
"""

from __future__ import annotations

import array
import heapq
import os
import struct
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple, Optional

import numpy as np

from .buffer import MAP_OFFSET
from .errors import UnsupportedFeatureError
from .objects import LEAF_TYPES
from .tree import Jagged
from .wmeasure import Measuring, basket_slots, file_named, version
from .wpacking import DOUBLE32, FLOAT16, pack_member, packed_size
from .writer import BASKET_BYTES, BITS, Placed, Stored, WBuffer, _checked

if TYPE_CHECKING:  # pragma: no cover - for the type checker, not for running
    from .writer import WritableDirectory

__all__ = ["WritableTree", "BASKET_BYTES", "FixedText", "Filling"]

#: The record versions written here, which are the ones :mod:`.winfo`
#: describes: what the file says about its classes is what its records are.
TREE_VERSION = 20
#: The classes a tree can be written as, and the version of the record each wraps round
#: the tree's own - a ``TNtuple`` is a tree followed by how many variables it has.
TREE_KINDS = {"TTree": None, "TNtuple": 2, "TNtupleD": 1}
BRANCH_VERSION = 13
#: ``TTreeIndex``'s version: the one that keeps the minor values beside the major.
TREE_INDEX_VERSION = 2
#: The ``TList`` a tree's friends are in, and the ``TFriendElement`` each of them is.
LIST_VERSION, FRIEND_VERSION = 5, 2
LEAF_VERSION = 2
SUBLEAF_VERSION = 1
OBJARRAY_VERSION = 3
BASKET_VERSION = 3
ATTRIBUTE_VERSION = 2
#: The version ROOT streams each leaf class's own record at: the two packed floats were
#: changed when their range was moved into the recipe, and everything else is still 1.
LEAF_VERSIONS = {"TLeafF16": 2, "TLeafD32": 2}
#: ``TAttMarker``'s own version, which ROOT 6.40 streams a tree's marker base at.
MARKER_VERSION = 3
#: The fill style every ``TBranch`` ROOT makes carries in its ``TAttFill``.
FILL_STYLE = 1001
#: The bits ROOT's own trees and branches carry beyond every object's: a ``TTree``'s
#: ``kMustCleanup``, and a ``TBranch``'s ``kDoNotUseBufferMap``.
TREE_BITS, BRANCH_BITS = 1 << 3, 1 << 22
#: ``TCollection::kIsOwner``, which the array of a tree's branches carries.
OWNER_BIT = 1 << 14

#: What ROOT puts in the fields a tree written in one pass never uses: the
#: values ``TTree``'s own constructor sets, so nothing reading finds a tree
#: that looks unlike every other tree.
MAX_ENTRIES = 1_000_000_000_000
AUTO_SAVE = -300_000_000
AUTO_FLUSH = -30_000_000
ESTIMATE = 1_000_000
SCAN_FIELD = 25
OFFSET_LEN = 1000
WEIGHT = 1.0
#: How many basket slots a branch declares room for, as ROOT's does.
MIN_BASKETS = 10
#: The smallest table of entry offsets ROOT shrinks a branch's guess to.
MIN_OFFSET_LEN = 10

#: ``TBasket::EIOBits::kGenerateOffsetMap``: the one IO feature ROOT 6.40 defines, which says a
#: basket carries no table of where each entry begins because a reader works one out - the entry
#: sizes of a counted leaf come from the counter's own values.
GENERATE_OFFSET_MAP = 1

#: What ``TBasket``'s flag byte holds, as ROOT writes it: a basket on file of its own -
#: its bytes and the table of where its entries begin following its head - carries nought,
#: and eighty alone says the table was left out for a reader to work out. The digits ROOT
#: gives a basket streamed inside a branch record - a two for no table of its own, a one
#: with it, a ten more for bytes of its own - are what ``Basket.inline`` reads there; this
#: writer puts no basket in a branch record, so it never writes them.
#: ``TBasket::Streamer``, reading a basket on file, looks for the table where ``fLast``
#: says the entries end - which is where a basket of ROOT's own carries it - and a flag
#: that says the bytes are laid out some other way is refused, however they lie.
_GENERATED = 80

#: What ROOT calls a column of each :mod:`array` type code: the leaf class,
#: the letter a branch title spells the type with, how wide one value is, and
#: whether the values are unsigned.
LEAVES: dict[str, tuple[str, str, int, bool]] = {
    "?": ("TLeafO", "O", 1, False),
    "b": ("TLeafB", "B", 1, False),
    "B": ("TLeafB", "b", 1, True),
    "h": ("TLeafS", "S", 2, False),
    "H": ("TLeafS", "s", 2, True),
    "i": ("TLeafI", "I", 4, False),
    "I": ("TLeafI", "i", 4, True),
    "q": ("TLeafL", "L", 8, False),
    "Q": ("TLeafL", "l", 8, True),
    "f": ("TLeafF", "F", 4, False),
    "d": ("TLeafD", "D", 8, False),
}

#: The leaf a column of text is: ``TLeafC``, spelled ``C``, a byte a character.
TEXT_LEAF = ("TLeafC", "C", 1, False)

#: Every leaf class a plain column is written as.
LEAF_CLASSES = frozenset({leaf for leaf, *_ in LEAVES.values()} | {TEXT_LEAF[0]})

#: The type a counter is: a signed 32-bit int, which is what ``x[n]`` wants.
COUNTER_CODE = "i"

#: The type a column spelled with a plain Python type asks for. A Python int
#: is as big as it likes, so it gets the widest ROOT has rather than one that
#: would quietly stop fitting somewhere down the file.
PYTHON_TYPES: dict[type, str] = {bool: "?", int: "q", float: "d"}

#: Type codes whose width is the platform's, resolved to codes that are not.
_WIDE = array.array("l").itemsize == 8
PLATFORM = {"l": "q" if _WIDE else "i", "L": "Q" if _WIDE else "I"}

#: What packing gives back for a column: its bytes, and for a column whose
#: entries differ in size, how many of those bytes each entry took.
Packed = tuple[bytes, Optional["np.ndarray[Any, Any]"]]

#: A column's feed waiting to send its next basket: the entry that fills it, the column's
#: place among the branches, and the feed.
Waiting = tuple[int, int, Iterator[int]]


class Filling(NamedTuple):
    """A tree being filled, as ``TTree::Print`` counts it: see :meth:`WritableTree.filling`."""

    #: The tree streamed whole, as ``TTree::Print`` streams it, with the baskets still filling -
    #: and the key of the tree ``TTree::AutoSave`` wrote, when it has.
    record: int
    #: How long the key of a basket of the named branch is.
    basket_key: Callable[[str], int]
    #: Every column, as it stands, by its branch's name.
    columns: dict[str, Any]
    #: Each branch of objects at the top of the tree, by name.
    tops: dict[str, Any]
    #: The class the tree is: a ``TNtuple``'s branches are titled otherwise.
    classname: str


def _require_branch_name(name: Any) -> None:
    """A name a branch of objects can carry: ROOT's own, a space in it as ``"LV branch"``
    has, but never the NUL that keeps the names of the columns under it apart."""
    _checked(name, "branch name")
    if not name or "\0" in name:
        raise ValueError(f"{name!r} is not a name a branch can have: it is empty, or holds a NUL")


def _require_name(name: Any, what: str, allow_dots: bool = False) -> None:
    """A name a branch can carry, and that a reader will not take for syntax."""
    _checked(name, f"{what} name")
    forbidden = "/;[] " if allow_dots else "./;[] "
    if not name or any(bad in name for bad in forbidden):
        raise ValueError(
            f"{name!r} is not a name a {what} can have: a name is not empty, "
            f"and holds none of . / ; [ ] or a space, all of which mean "
            f"something else to anything reading the tree back"
        )


def _typecode(name: str, spec: Any) -> tuple[str, Any]:
    """What a column was declared as: a type code, and values per entry.

    The count is a number for a column of fixed size, or the name of the
    counter saying how many there are for one that changes - ``None`` in the
    declaration asks for a counter of its own, ``n`` and the column's name.
    """
    length: Any = 1
    if isinstance(spec, (tuple, list)):
        if len(spec) != 2:
            raise ValueError(
                f"the column {name!r} is declared as {len(spec)} things; a pair says "
                f"the type and how many values every entry holds, as in ('f', 3), or "
                f"None for a number that changes from entry to entry, as in ('f', None)"
            )
        spec, length = spec
        length = _length(name, length)
    return _code(name, spec), length


def _leaf_names(length: Any) -> bool:
    """Is this a leaf list's names, ``("Signal", "bg0")``? Each is checked as a name if so."""
    if not isinstance(length, (tuple, list)) or not length:
        return False
    if not all(isinstance(each, str) for each in length):
        return False
    for leaf in length:
        _require_name(leaf, "leaf")
    return True


def _length(name: str, length: Any) -> int | str | tuple[str, ...]:
    """How many values a column's entries hold, the counter that says so, or its leaves' names."""
    if length is None:
        return f"n{name}"
    if isinstance(length, str):
        return length
    if _leaf_names(length):
        return tuple(length)
    if not isinstance(length, int) or isinstance(length, bool) or length < 1:
        raise ValueError(
            f"the column {name!r} says {length!r} values per entry, which is not a "
            f"count of them; a column holds a fixed number, one or more, or None or "
            f"a counter's name for a number that changes"
        )
    return length


def _code(name: str, spec: Any) -> str:
    """The :mod:`array` code for a column's type, however it was spelled.

    A Python ``bool``, ``int`` or ``float``; an :mod:`array` code such as
    ``'f'``; or anything NumPy calls a type - ``np.float32``, ``'float32'``,
    ``'<i8'``, a dtype - all come to the same letter, which is the one the
    leaf class is picked by.
    """
    if isinstance(spec, type) and spec in PYTHON_TYPES:
        return PYTHON_TYPES[spec]
    try:
        code = np.dtype(spec).char
    except TypeError:
        code = None
    code = PLATFORM.get(code, code) if code is not None else None
    if code in LEAVES:
        return str(code)
    if isinstance(spec, type):
        raise ValueError(
            f"the column {name!r} is declared as {spec.__name__}, and the Python "
            f"types a column can be spelled with are bool, int and float - and str, "
            f"on its own rather than in a pair, for a column of text"
        )
    if not isinstance(spec, (str, np.dtype)):
        raise ValueError(
            f"the column {name!r} is declared as {spec!r}, which is neither a type "
            f"code such as 'f' nor a Python type such as float"
        )
    raise ValueError(
        f"the column {name!r} is of type {str(spec)!r}, and the types a tree here "
        f"holds are {', '.join(LEAVES)} - numbers - and str"
    )


def spec_of(name: str, values: Any) -> Any:
    """The declaration a column of these values needs, read off the values.

    One dimension is a number per entry; more is a fixed-size array per
    entry, as many values as the trailing dimensions hold. Strings are a
    column of text, and rows of different lengths - a :class:`~.tree.Jagged`,
    an Awkward Array of lists, a list of arrays - a column that varies.
    """
    if _is_text(values):
        return str
    if isinstance(values, Jagged) or _is_rows(values):
        return (_rows_of(name, values)[0].dtype, None)
    array_ = np.asarray(values)
    if array_.ndim == 0:
        raise ValueError(
            f"the column {name!r} is a single {array_.dtype} rather than a value per "
            f"entry; give it as an array with one element for every entry"
        )
    if array_.ndim == 1:
        return array_.dtype
    return (array_.dtype, int(np.prod(array_.shape[1:])))


def _is_awkward(values: Any) -> bool:
    """An Awkward Array, told by where its class lives rather than by import."""
    return type(values).__module__.startswith("awkward")


def _is_text(values: Any) -> bool:
    """Is this a column of strings: NumPy's, Awkward's, or a list of them?"""
    if isinstance(values, np.ndarray) and values.dtype.kind == "U":
        return True
    if _is_awkward(values):
        return str(values.type.content) == "string"
    if isinstance(values, np.ndarray) and values.dtype == object:
        values = values.tolist()
    return (
        isinstance(values, (list, tuple))
        and bool(values)
        and all(isinstance(value, str) for value in values)
    )


def _is_rows(values: Any) -> bool:
    """Is this a run of rows of different lengths, rather than one rectangle?

    A list of arrays is, whatever lengths they happen to be; so is a list of
    lists that are not all as long as each other, or all empty, and an
    object array of sequences, which is what a frame's column of lists turns
    into. A list of lists all the same length stays what it always was, a
    fixed-size column.
    """
    if _is_awkward(values):
        return bool(values.ndim > 1)
    if isinstance(values, np.ndarray):
        plain = values.dtype == object and values.ndim == 1
        return plain and _sequences(values, (list, tuple, np.ndarray))
    return isinstance(values, (list, tuple)) and _ragged(values)


def _sequences(rows: Any, kinds: tuple[type, ...]) -> bool:
    """Is there at least one row, and is every row one of these kinds?"""
    return len(rows) > 0 and all(isinstance(row, kinds) for row in rows)


def _ragged(rows: list[Any] | tuple[Any, ...]) -> bool:
    """Arrays, or lists that are not all one length: rows rather than a rectangle."""
    if _sequences(rows, (np.ndarray,)) and all(row.ndim == 1 for row in rows):
        return True
    if not _sequences(rows, (list, tuple)):
        return False
    lengths = {len(row) for row in rows}
    return len(lengths) > 1 or lengths == {0}


def _rows_of(name: str, values: Any) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Rows, however they came, as every value in one array and each row's length."""
    if isinstance(values, Jagged):
        return values.flat, values.lengths()
    if _is_awkward(values):
        return _awkward_rows(name, values)
    if isinstance(values, np.ndarray) and values.dtype != object and values.ndim == 2:
        return values.reshape(-1), np.full(len(values), values.shape[1], np.int64)
    return _listed_rows(name, values)


def _listed_rows(name: str, values: Any) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Rows given one at a time, each anything NumPy can make a flat array of."""
    if not _iterable(values):
        raise ValueError(
            f"{name!r} takes a run of values for every entry, and was given one "
            f"{type(values).__name__} rather than a sequence of runs; give a Jagged, an "
            f"Awkward Array or a list of arrays"
        )
    rows = [_as_row(name, row) for row in values]
    counts = np.asarray([len(row) for row in rows], dtype=np.int64)
    kept = [row for row in rows if len(row)]  # an empty [] has a type of its own
    return (np.concatenate(kept) if kept else np.zeros(0)), counts


def _iterable(values: Any) -> bool:
    """Can this be walked an entry at a time? A lone string is one entry, not many."""
    if isinstance(values, (str, bytes)):
        return False
    try:
        iter(values)
    except TypeError:
        return False
    return True


def _awkward_rows(name: str, values: Any) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """An Awkward Array of lists, taken apart into values and lengths in C."""
    from .library import _module

    ak = _module("ak")  # there, or the values could not have been an Awkward Array
    try:
        content = ak.to_numpy(ak.flatten(values, axis=1), allow_missing=False)
        counts = ak.to_numpy(ak.num(values, axis=1))
    except ValueError as why:
        raise ValueError(
            f"{name!r} takes a list of numbers for every entry, and an Awkward Array "
            f"of {values.type} is not that: {why}"
        ) from None
    return content, counts.astype(np.int64)


def _as_row(name: str, value: Any) -> np.ndarray[Any, Any]:
    """One entry of a varying column: a flat run of values, or a refusal."""
    try:
        given = np.asarray(value)
    except ValueError:
        given = None  # rows of rows of different lengths, which NumPy will not stack
    if given is None or given.ndim != 1:
        shape = "ragged" if given is None else f"shaped {given.shape}"
        raise ValueError(
            f"{name!r} takes a flat run of values for each entry, and this one is "
            f"{shape}; a row is one-dimensional"
        )
    return given


class _Column:
    """One branch being filled: how its values pack, and its bytes so far.

    This is a column of fixed size, where every entry takes the same bytes;
    the columns whose entries do not are the subclasses of :class:`_Variable`.
    """

    __slots__ = (
        "name",
        "typecode",
        "length",
        "classname",
        "letter",
        "itemsize",
        "unsigned",
        "form",
        "size",
        "basket_size",
        "buffer",
        "pending",
        "seeks",
        "sizes",
        "starts",
        "tot_bytes",
        "zip_bytes",
        "compress",
        "moved",
        "part",
        "file_name",
        "home",
        "io_bits",
    )

    def __init__(
        self,
        name: str,
        typecode: str,
        length: int,
        basket_size: int,
        part: tuple[str, str] | None = None,
    ) -> None:
        self.name = name
        self.typecode = typecode
        self.length = length
        #: The leaf's own name and bracket text, for a branch given a leaf list: ROOT writes the
        #: list's token as the leaf and the branch's own name as the branch, so
        #: ``Branch("i", &i, "ianalias/I")`` is a branch ``i`` holding one leaf ``ianalias``
        #: titled ``ianalias`` (`GetListOfLeaves` on the oracle says exactly that).
        self.part = part
        self.classname, self.letter, self.itemsize, self.unsigned = self._leaf_class()
        self.form = f">{length}{typecode}" if length > 1 else f">{typecode}"
        #: How many bytes one entry of this column takes, which is what makes
        #: a basket sliceable without a table of where each entry begins.
        self.size = length * self.itemsize
        self.basket_size = basket_size
        self.buffer = bytearray()
        self.pending = 0
        self.seeks: list[int] = []
        self.sizes: list[int] = []
        #: Where each basket starts, in entries; the last is the total, which
        #: is why this starts out holding a zero rather than nothing.
        self.starts = [0]
        self.tot_bytes = 0
        self.zip_bytes = 0
        #: ``TBranch::SetCompressionSettings``: how this column's baskets are
        #: compressed, as ROOT spells it; ``None`` for however the file is.
        self.moved = False
        self.compress: int | None = None
        #: ``TBranch::SetFile``: the file this column's baskets go to, as the macro named it,
        #: and that file being written; none for a column whose baskets are the tree's file's.
        self.file_name = ""
        self.home: Any = None
        #: The IO-feature bits a basket of this column carries, when a program changed them on
        #: the basket it held - ``TBranch::FlushBaskets`` writes that basket out as it is - and
        #: ``None`` for the tree's own.
        self.io_bits: int | None = None

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        return LEAVES[self.typecode]

    @property
    def typename(self) -> str:
        """``'float32'``, ``'uint8'`` - what a reader will call this column."""
        name = LEAF_TYPES[self.classname][0]
        return f"u{name}" if self.unsigned else name

    @property
    def described(self) -> str:
        """What the tree says the column holds: ``'float32'``, ``'int32[4]'``."""
        return self.typename if self.length == 1 else f"{self.typename}[{self.length}]"

    @property
    def title(self) -> str:
        """The branch title, which is how ROOT spells a column's type."""
        return f"{self.leaf_title}/{self.letter}"

    @property
    def leaf_name(self) -> str:
        """What the ``TLeaf`` is called: its own name where a leaf list gave one."""
        return self.name if self.part is None else self.part[0]

    @property
    def leaf_title(self) -> str:
        """The leaf title: the name, and the size of an entry if it is an array - or the leaf
        list's own brackets, which is where a static array's dimensions are written."""
        if self.part is not None:
            return self.part[1]
        return self.name if self.length == 1 else f"{self.name}[{self.length}]"

    @property
    def leaf_len(self) -> int:
        """The leaf's ``fLen``: how many values one entry holds, at most."""
        return self.length

    @property
    def is_range(self) -> bool:
        """Whether the leaf keeps the largest value seen, which only a counter does."""
        return False

    @property
    def entry_offset_len(self) -> int:
        """The branch's ``fEntryOffsetLen``: none, since every entry is one size."""
        return 0

    @property
    def nevbuf_size(self) -> int:
        """A basket's ``fNevBufSize``: for a fixed column, one entry's bytes."""
        return self.size

    def limits(self) -> bytes:
        """The leaf's ``fMinimum`` and ``fMaximum``, both left at zero."""
        return bytes(2 * self.itemsize)

    def table(self, keylen: int) -> bytes:
        """What a basket carries after its entries: nothing, for a fixed column."""
        return b""

    def row_shape(self) -> tuple[int, int] | None:
        """The bytes one entry takes, as ``(the bytes in front of the values, a value's width)``,
        for a column whose entries are as long as the leaf counting them says.

        A basket of such a column may leave out the table of where each entry begins - ROOT's
        ``kGenerateOffsetMap`` - because a reader told the counter's values works the table out
        entry by entry. ``None`` is the answer for a column no counter can size, whose table the
        basket therefore has to carry.
        """
        return None

    def pack(self, value: Any) -> bytes:
        """One entry's bytes, or a ``ValueError`` saying what was wrong with it."""
        if self.typecode == "B" and isinstance(value, (bytes, bytearray, memoryview)):
            raw = bytes(value)  # bytes are exactly what an unsigned byte column holds
            if len(raw) != self.length:
                raise ValueError(
                    f"{self.name!r} takes {self.length} bytes per entry, and this one has "
                    f"{len(raw)}"
                )
            return raw
        if self.length == 1:
            values: Any = (value,)
        else:
            try:
                values = list(value)
            except TypeError:
                raise ValueError(
                    f"{self.name!r} takes {self.length} values per entry, and {value!r} is "
                    f"not a sequence of them"
                ) from None
            if len(values) != self.length:
                raise ValueError(
                    f"{self.name!r} takes {self.length} values per entry, and this one has "
                    f"{len(values)}"
                )
        try:
            return struct.pack(self.form, *values)
        except (struct.error, TypeError) as exc:
            if isinstance(value, Mapping):
                raise _objects_refused(self) from None
            raise ValueError(
                f"{self.name!r} holds {self.typename} values, and this entry is not one "
                f"of those: {exc}"
            ) from None

    def pack_one(self, value: Any) -> Packed:
        """One entry, as :meth:`pack_many` gives many."""
        return self.pack(value), None

    def pack_many(self, values: Any) -> Packed:
        """A whole column of entries, packed at once."""
        return _pack_many(self, values), None

    def keep(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        """Take in entries already packed, which nothing can refuse any more."""
        self.moved = False
        self.note(raw, sizes)
        self.buffer += raw
        self.pending += len(raw) // self.size if sizes is None else len(sizes)

    def note(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        """Remember what the leaf will say about these entries; a plain one says nothing."""

    def payload(self, keylen: int) -> bytes:
        """The entries gathered, for a basket whose key is ``keylen`` long."""
        return bytes(self.buffer)

    def emptied(self) -> None:
        """Start the next basket, the last one having gone out."""
        self.buffer = bytearray()
        self.pending = 0

    @property
    def len_type(self) -> int:
        """``fLenType``: the bytes one value takes in memory, which a packed float's is not
        the three or four bytes the same value takes on file."""
        return self.itemsize


class _Packed(_Column):
    """A ``Float16_t`` or ``Double32_t`` column: a float squeezed as its recipe says.

    A value holds four or eight bytes in the address and takes three or four on file - the
    numbers are written by :mod:`xrdroot.wpacking`, the arithmetic of ROOT's
    ``TBufferFile::WriteFloat16`` and ``WriteDouble32``, done on a whole column at once. The
    leaf keeps the width of the value in memory as its ``fLenType``, as ROOT's own
    ``TLeafF16`` answers four and ``TLeafD32`` eight, and its title is the leaf list whole -
    ``arr[n]/d[0,100,32]`` - because that recipe is all a reader has to unpick the bytes by.
    """

    __slots__ = ("double32", "given")

    def __init__(
        self,
        name: str,
        code: str,
        length: int,
        basket_size: int,
        recipe: str,
        part: tuple[str, str] | None = None,
    ) -> None:
        self.double32 = code == "d"
        #: The recipe as the leaf list wrote it, ``[0,1000000,20]`` - or empty, which is the
        #: type's own packing: a ``Double32_t`` kept as a float, a ``Float16_t`` with twelve
        #: bits of mantissa.
        self.given = recipe
        super().__init__(name, code, length, basket_size, part)

    @property
    def stype(self) -> int:
        """``TStreamerInfo``'s type of the member this leaf is: ``kFloat16`` or ``kDouble32``."""
        return DOUBLE32 if self.double32 else FLOAT16

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        """The leaf class, its letter, how many bytes a value takes on file, and unsigned."""
        classname = "TLeafD32" if self.double32 else "TLeafF16"
        return classname, "d" if self.double32 else "f", packed_size(self.stype, self.given), False

    @property
    def len_type(self) -> int:
        return 8 if self.double32 else 4

    @property
    def leaf_title(self) -> str:
        """The leaf's title: the leaf list whole when it wrote a recipe, its name otherwise.

        ROOT titles the leaf of a plain ``ddef/d`` by the name alone and one of
        ``single/d[0,100,32]`` by the whole list - the recipe is what a reader has to
        unpick the bytes by, so it is kept where it was written.
        """
        if self.part is not None:
            base = self.part[1]
        else:
            base = self.name if self.length == 1 else f"{self.name}[{self.length}]"
        return f"{base}/{self.letter}{self.given}" if self.given else base

    @property
    def title(self) -> str:
        """The branch's title, which ROOT writes as the leaf list it was made from."""
        return self.leaf_title

    def pack(self, value: Any) -> bytes:
        """One entry's bytes, squeezed as the recipe says."""
        values = (value,) if self.length == 1 else _row(value, self.length, self.name)
        return pack_member(self.stype, self.given, np.asarray(values, dtype=self.typecode))

    def pack_one(self, value: Any) -> Packed:
        """One entry, as :meth:`pack_many` gives many."""
        return self.pack(value), None

    def pack_many(self, values: Any) -> Packed:
        """A whole column of entries, packed at once."""
        given = np.asarray(values, dtype=self.typecode)
        want = (len(given),) if self.length == 1 else (len(given), self.length)
        if given.ndim == 0 or int(np.prod(given.shape[1:])) != self.length:
            raise ValueError(
                f"{self.name!r} takes {self.length} values per entry, and these are "
                f"shaped {given.shape}; give an array of shape {('n', *want[1:])}"
            )
        return pack_member(self.stype, self.given, given.reshape(-1)), None


def _row(value: Any, length: int, name: str) -> list[Any]:
    """One entry of a fixed-size array column, refused when it holds another number."""
    try:
        values = list(value)
    except TypeError:
        raise ValueError(
            f"{name!r} takes {length} values per entry, and {value!r} is not a sequence of them"
        ) from None
    if len(values) != length:
        raise ValueError(
            f"{name!r} takes {length} values per entry, and this one has {len(values)}"
        )
    return values


class _Counter(_Column):
    """The branch saying how many values each entry of a varying column holds.

    Nobody fills it: every entry's count is the length of the rows it counts,
    which is exactly how ROOT's ``x[n]`` reads it back. Its leaf keeps the
    largest count it saw, as ROOT's does, which is what lets ROOT size the
    room it reads a row into.
    """

    __slots__ = ("maximum", "users")

    def __init__(self, name: str, basket_size: int, typecode: str = COUNTER_CODE) -> None:
        super().__init__(name, typecode, 1, basket_size)
        self.maximum = 0
        #: The columns this one counts, which must agree entry by entry.
        self.users: list[_Rows] = []

    @property
    def is_range(self) -> bool:
        return True

    def limits(self) -> bytes:
        return struct.pack(f">2{self.typecode}", 0, self.maximum)

    def note(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        found = np.frombuffer(raw, np.dtype(self.typecode).newbyteorder(">"))
        self.maximum = max(self.maximum, int(found.max()))


class LeafList(NamedTuple):
    """A fixed-width record, with individual type codes when the leaves differ."""

    code: str
    parts: tuple[tuple[str, str, int], ...]
    codes: tuple[str, ...] = ()


class PackedFloat(NamedTuple):
    """A leaf whose values are a ``Float16_t`` or a ``Double32_t``, squeezed as it says.

    ROOT spells the two with the type letters ``f`` and ``d`` - the same letters as
    ``F`` and ``D`` to a plain :mod:`array` code - so what makes a leaf packed is the
    letter and the recipe after it: ``[xmin,xmax,nbits]`` of whole steps across a range,
    or ``[0,0,nbits]`` of a mantissa cut short. What is written on file is three or four
    bytes a value against the four or eight the address holds.
    """

    code: str
    size: int
    recipe: str


class _Record(_Column):
    """A leaf list packs each field at its own width, without padding between fields.

    A reader sees a branch of several leaves, each at its offset in the entry,
    which is how ROOT writes ``Branch(name, &struct, "a/F:b/F")`` - and how
    TMVA's multiclass outputs are written.
    """

    __slots__ = ("leaves", "given", "fields", "mixed")

    def __init__(self, name: str, spec: LeafList, basket_size: int) -> None:
        super().__init__(name, spec.code, sum(part[2] for part in spec.parts), basket_size)
        self.leaves = spec.parts
        codes = spec.codes or (spec.code,) * len(self.leaves)
        self.fields = [
            _Column(field, code, count, basket_size, (field, title))
            for (field, title, count), code in zip(self.leaves, codes, strict=True)
        ]
        self.mixed = len(set(codes)) > 1
        self.size = sum(field.size for field in self.fields)
        self.form = ">" + "".join(field.form[1:] for field in self.fields)
        #: The leaf list the branch was declared with, which ROOT keeps as its title as it
        #: was written - ``a/I:b:c``, the type said once - when there is one.
        self.given: str | None = None

    @property
    def title(self) -> str:
        if self.given is not None:
            return self.given
        return ":".join(field.title for field in self.fields)

    def pack_many(self, values: Any) -> Packed:
        """Keep the integer bits when a neighbouring leaf is floating point."""
        if not self.mixed:
            return super().pack_many(values)
        rows = np.empty((len(values), self.size), dtype=np.uint8)
        offset = 0
        for field in self.fields:
            raw = _pack_many(field, values[field.name])
            end = offset + field.size
            rows[:, offset:end] = np.frombuffer(raw, "u1").reshape(len(rows), field.size)
            offset = end
        return rows.tobytes(), None


#: How many baskets of a branch ``TBasket::Update`` tells the branch of the room they grew to.
GROWN_BASKETS = 10


def _room(size: int, entries: int) -> int:
    """How big ROOT's table of entry offsets had grown by the time a basket filled.

    A basket starts with room for the branch's guess and doubles it whenever
    an entry would not fit, so it always ends with more room than entries.
    """
    while size <= entries:
        size = max(MIN_OFFSET_LEN, 2 * size)
    return size


def _adapted(size: int, entries: int) -> int:
    """The branch's next guess at a basket's entry count, after one has gone out.

    ROOT shrinks the guess when a basket held far fewer entries than it had
    room for, and grows it when it held more, so the next basket is built
    about the right size; ``fEntryOffsetLen`` is that guess, written down.
    """
    if size > MIN_OFFSET_LEN and 4 * entries < size:
        return MIN_OFFSET_LEN if entries < 3 else 4 * entries
    if entries > size:
        return 2 * entries
    return size


class _Variable(_Column):
    """A column whose entries differ in size, so its baskets say where each begins."""

    __slots__ = ("offsets", "offset_len")

    def __init__(self, name: str, typecode: str, basket_size: int) -> None:
        super().__init__(name, typecode, 1, basket_size)
        #: Where each entry gathered so far begins, in the bytes gathered.
        self.offsets: list[int] = []
        self.offset_len = OFFSET_LEN

    @property
    def entry_offset_len(self) -> int:
        return self.offset_len

    @property
    def nevbuf_size(self) -> int:
        return _room(self.offset_len, self.pending)

    def table(self, keylen: int) -> bytes:
        """Where each entry begins, counted from the key, as ROOT writes it.

        The count is one more than the entries and the last slot is left at
        zero, because ROOT writes the whole of the array it kept the places
        in; a reader takes the end of the last entry from ``fLast`` instead.
        """
        places = np.append(np.asarray(self.offsets, dtype=np.int64) + keylen, 0)
        return struct.pack(">i", len(places)) + bytes(places.astype(">i4").tobytes())

    def pack_one(self, value: Any) -> Packed:
        raw = self.pack(value)
        return raw, np.asarray([len(raw)], dtype=np.int64)

    def keep(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        assert sizes is not None
        self.offsets.extend((np.cumsum(sizes) - sizes + len(self.buffer)).tolist())
        super().keep(raw, sizes)

    def emptied(self) -> None:
        size = self.offset_len
        if len(self.seeks) <= GROWN_BASKETS:
            size = _room(size, self.pending)
        self.offset_len = _adapted(size, self.pending)
        self.offsets = []
        super().emptied()


class _Rows(_Variable):
    """A run of numbers per entry, as long as its counter says: ROOT's ``x[n]``."""

    __slots__ = ("counter",)

    def __init__(self, name: str, typecode: str, basket_size: int, counter: _Counter) -> None:
        super().__init__(name, typecode, basket_size)
        self.counter = counter
        counter.users.append(self)

    @property
    def described(self) -> str:
        return f"{self.typename}[{self.counter.name}]"

    @property
    def leaf_title(self) -> str:
        return f"{self.name}[{self.counter.name}]"

    def row_shape(self) -> tuple[int, int] | None:
        """A row of numbers and nothing in front of them: ROOT writes no count per entry for a
        plain leaf, the counter's own values being where the count comes from."""
        return 0, self.itemsize

    def pack(self, value: Any) -> bytes:
        return _cast(self, _as_row(self.name, value))

    def pack_many(self, values: Any) -> Packed:
        content, counts = _rows_of(self.name, values)
        if content.ndim != 1:
            raise ValueError(
                f"{self.name!r} takes a flat run of numbers for each entry, and these "
                f"rows hold values shaped {content.shape[1:]}"
            )
        return _cast(self, content), counts * self.itemsize


class FixedText:
    """A ``char[n]``: text whose room ROOT writes as the leaf's own length.

    A ``char label[10]`` branch is ROOT's ``TLeafC`` with ``fLen`` 10 and the
    leaf title ``label[10]``, where a ``std::string`` branch keeps the room its
    longest entry needed; the baskets hold either the same way, a length and
    then the bytes.
    """

    __slots__ = ("width",)

    def __init__(self, width: int) -> None:
        self.width = int(width)


class _Text(_Variable):
    """A string per entry: ROOT's ``TLeafC``, a length and then the bytes."""

    __slots__ = ("widest", "width")

    def __init__(
        self, name: str, basket_size: int, width: int = 0, part: tuple[str, str] | None = None
    ) -> None:
        super().__init__(name, "B", basket_size)
        self.part = part
        #: The longest string kept so far, in bytes; none yet is -1.
        self.widest = -1
        #: How many characters one entry has room for, when the macro said.
        self.width = int(width)

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        return TEXT_LEAF

    @property
    def leaf_len(self) -> int:
        """``fLen``: the ``char[n]``'s ``n``, or one more than the longest string - ROOT
        counts the room for its NUL."""
        return self.width if self.width > 1 else max(1, self.widest + 1)

    @property
    def leaf_title(self) -> str:
        """The leaf title: the leaf list's own, when one named the leaf - else the name, and the
        ``char[n]``'s size when the macro said one."""
        if self.part is not None:
            return self.part[1]
        return self.name if self.width <= 1 else f"{self.name}[{self.width}]"

    def limits(self) -> bytes:
        return struct.pack(">ii", 0, self.leaf_len)

    def pack(self, value: Any) -> bytes:
        if not isinstance(value, str):
            raise ValueError(
                f"{self.name!r} holds text, and this entry is of type "
                f"{type(value).__name__}, not str"
            )
        if "\x00" in value:
            raise ValueError(
                f"{self.name!r} holds text, and this entry has a NUL in it, which is where "
                f"ROOT takes a string to end; whatever came after it would be lost"
            )
        buf = WBuffer()
        buf.string(value)
        return bytes(buf.data)

    def pack_many(self, values: Any) -> Packed:
        if not _iterable(values):
            raise ValueError(
                f"{self.name!r} takes a string for every entry, and was given one "
                f"{type(values).__name__} rather than a sequence of them"
            )
        pieces = [self.pack(value) for value in values]
        return b"".join(pieces), np.asarray([len(piece) for piece in pieces], dtype=np.int64)

    def note(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        assert sizes is not None
        # A string under 255 bytes has one byte in front of it, a longer one five.
        lengths = np.where(sizes <= 255, sizes - 1, sizes - 5)
        self.widest = max(self.widest, int(lengths.max()))


def _pack_many(column: _Column, values: Any) -> bytes:
    """A whole column of entries at once, as the bytes a run of baskets holds.

    The same promise :meth:`_Column.pack` makes for one entry, made for all
    of them in one pass in C: the shape is checked, a float is not quietly
    truncated into an integer column, and an integer that does not fit the
    column is refused rather than wrapped round.
    """
    given = np.asarray(values)
    want = (len(given),) if column.length == 1 else (len(given), column.length)
    if given.ndim == 0 or int(np.prod(given.shape[1:])) != column.length:
        raise ValueError(
            f"{column.name!r} takes {column.length} values per entry, and these are "
            f"shaped {given.shape}; give an array of shape {('n', *want[1:])}"
        )
    return _cast(column, given.reshape(want))


def _objects_refused(column: _Column) -> UnsupportedFeatureError:
    """The refusal of an object where a number goes, which is how a clone of a branch of
    objects starts out.

    ``TTree::CloneTree`` of a tree with a branch of objects copies the object
    whole, because ROOT reads such a branch back as the object its class
    describes; a tree written here has a column per member instead, so an
    object handed to a column of numbers says the caller wanted the branch.
    """
    return UnsupportedFeatureError(
        f"the column {column.name!r} holds {column.typename} values and was handed Python "
        f"objects - the entries of a branch of objects, as cloning the tree that has one "
        f"hands them. Write the object's members as columns of their own, or let ROOT "
        f"clone the tree that has the branch."
    )


def _cast(column: _Column, given: np.ndarray[Any, Any]) -> bytes:
    """Values as the column's big-endian bytes, refused if they would change."""
    target = np.dtype(column.typecode)
    if given.dtype == object and given.size:
        raise _objects_refused(column)
    if given.size and not np.can_cast(given.dtype, target, "same_kind"):
        raise ValueError(
            f"{column.name!r} holds {column.typename} values, and these are {given.dtype}, "
            f"which would not go into it without losing what they are"
        )
    _require_fits(column, given, target)
    return bytes(given.astype(target.newbyteorder(">")).tobytes())


def _require_fits(column: _Column, given: np.ndarray[Any, Any], target: np.dtype[Any]) -> None:
    """Refuse integers that the column's type is too narrow to hold."""
    if target.kind not in "iu" or given.dtype.kind not in "iu" or not given.size:
        return
    limits = np.iinfo(target)
    low, high = int(given.min()), int(given.max())
    if low < limits.min or high > limits.max:
        raise ValueError(
            f"{column.name!r} holds {column.typename} values, from {limits.min} to "
            f"{limits.max}, and these run from {low} to {high}"
        )


def _entries(column: _Column, packed: Packed) -> int:
    """How many entries a column's packed bytes hold."""
    raw, sizes = packed
    return len(raw) // column.size if sizes is None else len(sizes)


def _objarray(buf: WBuffer, count: int, bits: int = BITS) -> int:
    """Open a ``TObjArray`` of ``count`` things, for the caller to write and end."""
    index = buf.start(OBJARRAY_VERSION)
    buf.tobject(bits)
    buf.string("")
    buf.i32(count)
    buf.i32(0)  # the lower bound: every array here counts from zero
    return index


#: ROOT 6.40's TChain schema. TChainElement streams itself and needs no file dictionary.
_CHAIN_LAYOUT = (
    ("TStreamerBase", "TTree", "Tree descriptor (the main ROOT I/O class)",
     0, 0, 0, 0, (0, 1919213695, 0, 0, 0), "BASE", (20,)),
    ("TStreamerBasicType", "fTreeOffsetLen", "Current size of fTreeOffset array",
     6, 4, 0, 0, (0,) * 5, "int", ()),
    ("TStreamerBasicType", "fNtrees", "Number of trees", 3, 4, 0, 0, (0,) * 5, "int", ()),
    ("TStreamerBasicPointer", "fTreeOffset", "[fTreeOffsetLen] Array of variables",
     56, 8, 0, 0, (0,) * 5, "Long64_t*", (5, "fTreeOffsetLen", "TChain")),
    ("TStreamerObjectPointer", "fFiles", "-> List of file names containing the trees "
     "(TChainElement, owned)", 63, 8, 0, 0, (0,) * 5, "TObjArray*", ()),
    ("TStreamerObjectPointer", "fStatus", "-> List of active/inactive branches "
     "(TChainElement, owned)", 63, 8, 0, 0, (0,) * 5, "TList*", ()),
)

#: ROOT marks a deferred entry count and every offset after it with this sentinel.
CHAIN_UNKNOWN = (1 << 63) - 1


def _chain_element(buf: WBuffer, name: str, title: str, count: int, status: int) -> None:
    tag = buf.tag("TChainElement")
    start = buf.start(2)
    buf.named(name, title)
    buf.i64(count)
    buf.i32(0)  # no processing packets assigned yet
    buf.i32(0)
    buf.i32(status)
    buf.end(start)
    buf.end(tag)


class ChainRecord:
    """A chain persists its ordered input descriptors without opening any input file."""

    classname = "TChain"

    def __init__(self, directory: WritableDirectory, name: str, title: str,
                 files: list[tuple[str, str, int]], patterns: list[tuple[str, int]]) -> None:
        self.name, self.title = name, title
        self._directory, self._files, self._patterns = directory, files, patterns

    def _offsets(self) -> list[int]:
        offsets = [0]
        for _name, _path, count in self._files:
            offsets.append(min(offsets[-1] + count, CHAIN_UNKNOWN))
        return offsets

    def root_payload(self, origin: int) -> tuple[bytes, list[str], dict[tuple[str, int], bytes]]:
        from .writer import info_entry

        buf = WBuffer(origin)
        start = buf.start(5)
        offsets = self._offsets()
        tree = WritableTree(self._directory, self.name, self.title, {}, BASKET_BYTES, 1, empty=True)
        tree._entries = offsets[-1]
        tree._tree_record(buf, origin)
        buf.i32(len(offsets))
        buf.i32(len(self._files))
        buf.u8(1)
        buf.raw(np.asarray(offsets, dtype=">i8").tobytes())
        self._elements(buf)
        buf.end(start)
        layout = info_entry("TChain", 0x3A9EC568, 5, _CHAIN_LAYOUT)
        return bytes(buf.data), ["TTree"], {("TChain", 5): layout}

    def _elements(self, buf: WBuffer) -> None:
        start = _objarray(buf, len(self._files), BITS | OWNER_BIT)
        for tree, path, count in self._files:
            _chain_element(buf, tree, path, count, -1)
        buf.end(start)
        start = buf.start(5)
        buf.tobject(BITS | OWNER_BIT)
        buf.string("")
        buf.i32(len(self._patterns))
        for branch, status in self._patterns:
            _chain_element(buf, branch, "", CHAIN_UNKNOWN, status)
            buf.string("")
        buf.end(start)

    def read(self) -> dict[str, Any]:
        """A just-written key can be read while its directory is still open."""
        return {
            "TTree": {"TNamed": {"fName": self.name, "fTitle": self.title}},
            "fFiles": [{"fName": tree, "fTitle": path, "fEntries": count}
                       for tree, path, count in self._files],
            "fStatus": [{"fName": name, "fStatus": status} for name, status in self._patterns],
        }


class Friendship(NamedTuple):
    """A tree read beside another, as the ``TFriendElement`` written with that one says it."""

    #: The name its columns are asked for under, ``alias.branch``.
    alias: str
    #: The friend's own name, in its own file.
    tree_name: str
    #: The file it is in, or empty for the file of the tree it befriends.
    file_name: str = ""
    #: Whether ROOT opened that file for it, having been given the file's name.
    opened: bool = False


def _tree_friends(buf: WBuffer, friends: Sequence[Friendship], origin: int) -> None:
    """``fFriends``: none, or the ``TList`` of ``TFriendElement`` ROOT writes.

    ROOT spells the class out in front of the first and refers back to it from the others,
    which counts from the key ``origin`` bytes in front of the record, and puts the option a
    ``TList`` keeps of each behind it - which is none.
    """
    if not friends:
        buf.u32(0)
        return
    at = buf.tag("TList")
    record = buf.start(LIST_VERSION)
    buf.tobject(0)
    buf.string("")
    buf.i32(len(friends))
    held = buf.origin, buf.backrefs
    buf.origin, buf.backrefs = origin, True
    for friend in friends:
        item = buf.tag("TFriendElement")
        element = buf.start(FRIEND_VERSION)
        buf.named(friend.alias, friend.file_name)
        buf.string(friend.tree_name)
        buf.u8(int(friend.opened))
        buf.end(element)
        buf.end(item)
        buf.string("")
    buf.origin, buf.backrefs = held
    buf.end(record)
    buf.end(at)


def _tree_list(
    buf: WBuffer, name: str, entries: Sequence[Any], used: dict[str, None], origin: int
) -> None:
    """``fAliases`` or ``fUserInfo``: none, or the ``TList`` of what the tree keeps there."""
    from .writer import _list

    if not entries:
        buf.u32(0)
        return
    at = buf.tag("TList")
    held = buf.origin, buf.backrefs
    buf.origin, buf.backrefs = origin, True
    _list(buf, "TList", entries, used, 0, name)
    buf.origin, buf.backrefs = held
    buf.end(at)


def _tree_index(buf: WBuffer, index: Any) -> None:
    """``fTreeIndex``: none, or the ``TTreeIndex`` as its own ``Streamer`` writes it - its
    ``TVirtualIndex`` base, the two names, how many entries, and three arrays of that many:
    the major values, the minor ones and the entries, in the order the values sort."""
    if index is None:
        buf.u32(0)
        return
    at = buf.tag("TTreeIndex")
    record = buf.start(TREE_INDEX_VERSION)
    base = buf.start(1)
    buf.named("", "")
    buf.end(base)
    buf.string(index.major)
    buf.string(index.minor)
    buf.i64(len(index.entries))
    for values in (index.majors, index.minors, index.entries):
        buf.raw(np.asarray(values, dtype=">i8").tobytes())
    buf.end(record)
    buf.end(at)


def _attributes(buf: WBuffer) -> None:
    """The line, fill and marker bases a tree carries, at ROOT's defaults."""
    index = buf.start(ATTRIBUTE_VERSION)
    buf.i16(602)  # fLineColor
    buf.i16(1)  # fLineStyle
    buf.i16(1)  # fLineWidth
    buf.end(index)
    index = buf.start(ATTRIBUTE_VERSION)
    buf.i16(0)  # fFillColor
    buf.i16(1001)  # fFillStyle
    buf.end(index)
    index = buf.start(version(buf, "TAttMarker", MARKER_VERSION))
    buf.i16(1)  # fMarkerColor
    buf.i16(1)  # fMarkerStyle
    buf.raw(struct.pack(">f", 1.0))  # fMarkerSize
    buf.end(index)


def _leaf(
    buf: WBuffer, column: _Column, count: int, offset: int = 0
) -> int:
    """One ``TLeaf``; where it landed comes back, for the tree to point at.

    ``count`` is the reference to the counter's leaf, already written in the
    branch before this one, for a column whose length it gives - or zero, the
    null pointer, for a column whose size is its own.
    """
    name, title, length = column.leaf_name, column.leaf_title, column.leaf_len
    at = buf.tag(column.classname)
    outer = buf.start(LEAF_VERSIONS.get(column.classname, SUBLEAF_VERSION))
    inner = buf.start(LEAF_VERSION)
    buf.named(name, title)
    buf.i32(length)
    buf.i32(column.len_type)
    buf.i32(offset)  # fOffset: where in an entry the leaf's value starts
    buf.u8(int(column.is_range))
    buf.u8(int(column.unsigned))
    buf.u32(count)  # fLeafCount
    buf.end(inner)
    buf.raw(column.limits())
    buf.end(outer)
    buf.end(at)
    return at


def _table(buf: WBuffer, values: list[int], width: int, code: str) -> None:
    """One of a branch's basket tables: a marker, then a value per slot."""
    buf.u8(1)  # the marker saying the table is here rather than absent
    buf.raw(struct.pack(f">{width}{code}", *values, *([0] * (width - len(values)))))


def _branch(
    buf: WBuffer,
    column: _Column,
    entries: int,
    compress: int,
    count: int,
    *,
    titles_type: bool = True,
) -> list[int]:
    """One ``TBranch``, leaves and all; where its leaves landed comes back.

    ``TBranch::GetTitle`` is the leaf list the branch was made from, ``x/F``, for a
    tree whose branches :meth:`TTree.Branch` was given one at a time; an ntuple makes
    its branches another way, and there ROOT titles each one with the leaf's own name.
    """
    at = buf.tag("TBranch")
    index = buf.start(version(buf, "TBranch", BRANCH_VERSION))
    buf.named(column.name, column.title if titles_type else column.leaf_title, BITS | BRANCH_BITS)
    fill = buf.start(ATTRIBUTE_VERSION)
    buf.i16(0)  # fFillColor
    buf.i16(FILL_STYLE)  # what every TBranch ROOT makes carries
    buf.end(fill)
    written = len(column.seeks)
    width = max(MIN_BASKETS, written + 1)
    buf.i32(compress)
    buf.i32(column.basket_size)
    buf.i32(column.entry_offset_len)
    buf.i32(written)
    buf.i64(entries)  # fEntryNumber
    buf.features()
    buf.i32(0)  # fOffset
    buf.i32(width)  # fMaxBaskets
    buf.i32(0)  # fSplitLevel: nothing here is split, a column is a column
    buf.i64(entries)
    buf.i64(0)  # fFirstEntry
    buf.i64(column.tot_bytes)
    buf.i64(column.zip_bytes)
    empty = _objarray(buf, 0)  # fBranches: a column has nothing under it
    buf.end(empty)
    parts = column.fields if isinstance(column, _Record) else [column]
    leaves = _objarray(buf, len(parts))
    place = []
    offset = 0
    for part in parts:
        place.append(_leaf(buf, part, count, offset))
        offset += part.size
    buf.end(leaves)
    # A fast clone has no in-memory baskets, including no current filling basket.
    slots = 0 if column.moved or (isinstance(buf, Measuring) and not buf.held) else written + 1
    baskets = _objarray(buf, slots)  # fBaskets: all on file, none in here
    basket_slots(buf, column, slots)
    buf.end(baskets)
    _table(buf, column.sizes, width, "i")  # fBasketBytes
    _table(buf, column.starts, width, "q")  # fBasketEntry
    _table(buf, column.seeks, width, "q")  # fBasketSeek
    buf.string(file_named(buf, column))  # fFileName: none for baskets in this file
    buf.end(index)
    buf.end(at)
    return place


def _mismatch(
    row: Mapping[str, Any], columns: Mapping[str, _Column], counters: Mapping[str, _Counter]
) -> list[str]:
    """What is wrong with the names an entry came with, if anything is."""
    missing = [name for name in columns if name not in row]
    return _row_trouble(missing, *_strangers(row, columns, counters))


def _strangers(
    row: Mapping[str, Any], columns: Mapping[str, _Column], counters: Mapping[str, _Counter]
) -> tuple[list[str], list[str]]:
    """The names an entry has that are not columns: unknown ones, then counters."""
    given = [str(name) for name in row if name not in columns]
    return [name for name in given if name not in counters], [
        name for name in given if name in counters
    ]


def _row_trouble(missing: list[str], unknown: list[str], counters: list[str]) -> list[str]:
    trouble = []
    if missing:
        trouble.append(f"nothing for {', '.join(missing)}")
    if unknown:
        trouble.append(f"{', '.join(unknown)}, which is not a column")
    if counters:
        trouble.append(f"{', '.join(counters)}, which is a counter filled from the rows it counts")
    return trouble


def _declared(
    name: str,
    spec: Any,
    basket_size: int,
    counters: dict[str, _Counter],
    types: Mapping[str, Any],
    part: tuple[str, str] | None = None,
    allow_dots: bool = False,
) -> _Column:
    """The column a declaration asks for, sharing a counter already made if named.

    A counter is a 32-bit int unless ``types`` names another integer type
    for it, which is how a tree ROOT wrote with a counter of its own type is
    written again with the same one.
    """
    if spec is str:
        return _Text(name, basket_size, part=part)
    if isinstance(spec, FixedText):
        return _Text(name, basket_size, spec.width, part)
    if isinstance(spec, LeafList):
        return _Record(name, spec, basket_size)
    if isinstance(spec, PackedFloat):
        return _Packed(name, spec.code, spec.size, basket_size, spec.recipe, part)
    typecode, length = _typecode(name, spec)
    if isinstance(length, int):
        return _Column(name, typecode, length, basket_size, part)
    if isinstance(length, tuple):
        parts = tuple((leaf, leaf, 1) for leaf in length)
        return _Record(name, LeafList(typecode, parts), basket_size)
    _require_name(length, "counter", allow_dots)
    if length not in counters:
        counters[length] = _Counter(length, basket_size, _counter_code(length, types))
    return _Rows(name, typecode, basket_size, counters[length])


def _counter_code(name: str, types: Mapping[str, Any]) -> str:
    """The integer type a counter is: the one asked for, or a 32-bit int."""
    if name not in types:
        return COUNTER_CODE
    code = _code(name, types[name])
    if code not in "bBhHiIqQ":
        raise ValueError(
            f"the counter {name!r} is declared as {types[name]!r}; a counter counts, "
            f"so it is one of the integer types"
        )
    return code


def _check_declared(classname: str, columns: Any, basket_size: Any, empty: bool) -> None:
    """Refuse a tree declared as no class a tree is written as, without a mapping of columns
    or - unless ``empty`` says it is meant - with none, or with no size for its baskets."""
    if classname not in TREE_KINDS:
        raise ValueError(
            f"a tree is written as one of {', '.join(TREE_KINDS)}, and {classname!r} "
            f"is none of them"
        )
    if not isinstance(columns, Mapping):
        raise TypeError(
            f"the columns are a {type(columns).__name__}; a tree is declared with a "
            f"mapping of column name to type, as in {{'energy': float}}"
        )
    if not columns and not empty:
        raise ValueError(
            "a tree with no columns holds nothing that could be read back; "
            "declare what each entry is made of"
        )
    if not isinstance(basket_size, int) or basket_size < 1:
        raise ValueError(f"the basket size is {basket_size!r}, which is not a size in bytes")


class WritableTree:
    """A tree being written: named columns, then one entry at a time.

        >>> with xrdroot.create("out.root") as f:            # doctest: +SKIP
        ...     tree = f.tree("events", {"energy": float, "hits": ("i", 4),
        ...                              "jets": ("f", None), "label": str})
        ...     tree.fill(energy=12.5, hits=[3, 1, 4, 1], jets=[40.5, 22.0], label="dijet")

    A column is declared as a type - a Python ``bool``, ``int`` or ``float``,
    or an :mod:`array` type code such as ``'f'`` for a narrower one - or as a
    pair of a type and how many values each entry holds. ``None`` for the
    count makes a column whose rows change length, counted by a branch of its
    own called ``n`` and the column's name; a name instead shares that counter
    between columns that always hold as many values as each other. ``str``
    is a column of text. Every entry needs a value for every column - but
    never for a counter, which is filled from the lengths of what it counts -
    because a tree whose columns disagree about how many entries they have is
    a tree nothing can read.

    Entries are written out a basket at a time as they gather, so the tree
    can be far larger than memory; nothing has to be kept but the file the
    tree is going into, and the tree's own record goes in when that closes.
    """

    def __init__(
        self,
        file: WritableDirectory,
        name: str,
        title: str,
        columns: Mapping[str, Any],
        basket_size: int,
        cycle: int,
        counters: Mapping[str, Any] | None = None,
        *,
        classname: str = "TTree",
        empty: bool = False,
        basket_sizes: Mapping[str, int] | None = None,
        leaf_parts: Mapping[str, tuple[str, str]] | None = None,
        allow_dots: bool = False,
    ) -> None:
        _check_declared(classname, columns, basket_size, empty)
        self._file = file
        self._cycle = cycle
        #: What the tree is called, and what it says it is.
        self.name = name
        self.title = title
        #: The class the tree is written as: a ``TTree``, or a ``TNtuple`` or ``TNtupleD``.
        self.classname = classname
        self._entries = 0
        #: Where each cluster :meth:`flush` closed ends: one past its last entry.
        self._clusters: list[int] = []
        #: ``fAutoFlush``: how many entries make a cluster when positive, else the compressed
        #: bytes that would - ROOT's own default until something sets it.
        self.auto_flush = AUTO_FLUSH
        #: ``fAutoSave``: the entries between the saves ``TTree::AutoSave`` writes, when
        #: positive, else the compressed bytes whose passing asks for one - ROOT's default.
        self.auto_save = AUTO_SAVE
        #: ``fSavedBytes`` and ``fFlushedBytes``: what the tree had written when it last saved
        #: itself part way, which a reader uses to tell how far a saved header went.
        self.saved_bytes = 0
        self.flushed_bytes = 0
        #: Whether this tree's own record is on file, which a ``Write`` or a close writes once.
        self.finished = False
        #: ``TTree::kOnlyFlushAtCluster``: baskets close only where a cluster ends, however
        #: full they are - ROOT's one-basket-per-cluster mode.
        self.only_at_cluster = False
        #: ``TTree::SetIOFeatures``'s bits: every basket this tree writes from here on carries
        #: them, and a basket of a counted column leaves its table of entry offsets out when they
        #: say ``kGenerateOffsetMap``.
        self.io_features = 0
        #: The compressed bytes whose passing ``TTree::Fill`` first flushes at - its default
        #: ``fAutoFlush``, negated - when that is watched for; 0 when it is not. ``crossed``
        #: is how many entries the tree held when its baskets first passed them.
        self.watched = 0
        #: The compressed bytes the tree's baskets had come to when its part-filled ones were
        #: last sent out, those not counted: what ``TTree::Fill`` works its auto-save out from.
        self.zipped_before = 0
        self.crossed: int | None = None
        #: Whether ``TTree::AutoSave`` has written the tree into its directory while it was
        #: being filled, which leaves a key ``TTree::Print`` counts.
        self.autosaved = False
        #: What the keys of the tree's baskets are titled with: the tree's name, unless it was
        #: renamed after its branches were made - ROOT's baskets keep the name they were made
        #: under, and a branch reuses its basket once it is written.
        self.basket_tree = name
        #: The ``TTreeIndex`` written with the tree - an ``IndexRecord`` - if it has one.
        self.index: Any = None
        #: The trees read beside this one, which ``fFriends`` says.
        self.friends: list[Friendship] = []
        #: The names expressions have, as ``TNamed`` records, and what the program keeps with
        #: the tree: what ``fAliases`` and ``fUserInfo`` hold.
        self.aliases: list[Any] = []
        self.user_info: list[Any] = []
        #: Each cycle's key this tree has written, where it went and how much of it there is.
        self._keys_written: list[tuple[int, int, int, int]] = []
        #: The files :meth:`divert` sends baskets to, by the name each was given.
        self._apart: dict[str, Any] = {}
        #: ``TBranch::SetBasketSize`` told after the tree had entries, by branch: the entry
        #: count from which each size holds, in the order it was told. ROOT's basket closes
        #: when the bytes it holds reach the size in force at that ``Fill``, so a size told
        #: again half way through the fill changes where the baskets after it end - which is
        #: what ``gtest/tree/tree/testTTreeCluster`` counts the baskets of.
        self.basket_resizes: dict[str, list[tuple[int, int]]] = {}
        #: How far each branch's basket sizes have been told, for a feed that walks them.
        self._resized_at: dict[str, int] = {}
        #: The entry each branch's basket size was last worked out at, by
        #: ``TTree::OptimizeBaskets``, which a size told after it overrides.
        self.optimised_at: dict[str, int] = {}
        self._columns: dict[str, _Column] = {}
        self._counters: dict[str, _Counter] = {}
        #: Each branch at the top of the tree: a column, or a branch of objects (see
        #: :mod:`.wbranch`) and the columns under it.
        self._tops: list[Any] = []
        self._specs: list[Any] = []
        types = counters or {}
        own = dict(basket_sizes or {})
        self._allow_dots = allow_dots
        parts = dict(leaf_parts or {})
        for column, spec in columns.items():
            self._declare(column, spec, own.get(column, basket_size), types, parts.get(column))
        for counter in self._counters.values():  # no column declares one, but it is a branch
            counter.basket_size = own.get(counter.name, counter.basket_size)
        self._branches = self._in_order()

    def _declare(
        self,
        column: str,
        spec: Any,
        basket_size: int,
        types: Mapping[str, Any],
        part: tuple[str, str] | None = None,
    ) -> None:
        """One declared column: a branch of objects, or one of numbers or text."""
        if hasattr(spec, "build"):  # named as ROOT names it, spaces and dots and all
            _require_branch_name(column)
            self._objects(column, spec, basket_size)
            return
        _require_name(column, "column", self._allow_dots)
        made = _declared(column, spec, basket_size, self._counters, types, part, self._allow_dots)
        self._columns[column] = made
        self._tops.append(made)

    def _objects(self, name: str, spec: Any, basket_size: int) -> None:
        """A branch of objects, and each column under it by the name :mod:`.wbranch` gives it."""
        from .wbranch import column_keys, find_counters

        top = spec.build(name, basket_size)
        find_counters(top, self._leaves_so_far())
        self._specs.append(spec)
        self._tops.append(top)
        self._columns.update(zip(column_keys(name, top), top.columns(), strict=True))

    def _leaves_so_far(self) -> list[str]:
        """The name of every leaf of the branches declared before."""
        return [name for top in self._tops for name in (
            [top.leaf_name] if isinstance(top, _Column) else [leaf.name for leaf in top.leaves()]
        )]  # fmt: skip

    def _in_order(self) -> list[_Column]:
        """Every branch as it goes into the tree: each counter before what it counts.

        ROOT finds a leaf's counter by looking back through the leaves it has
        read, so the counter has to come first; it goes in just before the
        first column that uses it.
        """
        clash = [name for name in self._counters if name in self._columns]
        if clash:
            raise ValueError(
                f"{', '.join(clash)} is declared as a column and named as a counter; a "
                f"counter is filled from the lengths of the rows it counts, so leave it "
                f"out of the columns, or give the rows a counter of another name"
            )
        order: dict[str, _Column] = {}
        for key, column in self._columns.items():
            if isinstance(column, _Rows):
                order.setdefault(column.counter.name, column.counter)
            order[key] = column
        #: What each column is called among the columns an entry is given.
        self._keys = {id(column): key for key, column in order.items()}
        return list(order.values())

    def __repr__(self) -> str:
        return (
            f"<WritableTree {self.name!r} with {len(self._branches)} columns "
            f"and {self._entries} entries so far>"
        )

    def __len__(self) -> int:
        """How many entries have been filled, as ``len`` of a tree read back."""
        return self._entries

    @property
    def num_entries(self) -> int:
        """How many entries have been filled, under the reader's name for it."""
        return self._entries

    @property
    def columns(self) -> dict[str, str]:
        """What each column holds: ``{'energy': 'float64', 'hits': 'int32[4]'}``.

        The counters are here too, where they will be in the file: a column
        ``jets`` of ``('f', None)`` is ``'float32[njets]'``, after ``njets``.
        """
        return {column.name: column.described for column in self._branches}

    @property
    def classes(self) -> tuple[str, ...]:
        """The classes this tree will be made of, for the file to describe."""
        parts = (p for c in self._branches for p in (c.fields if isinstance(c, _Record) else [c]))
        leaves = [c.classname for c in parts if c.classname in LEAF_CLASSES]
        return tuple(dict.fromkeys((self.classname, "TTree", "TBranch", *leaves, *self.objects)))

    @property
    def objects(self) -> tuple[str, ...]:
        """The classes of the tree's branches of objects: what a branch element holds."""
        return tuple(dict.fromkeys(name for spec in self._specs for name in spec.classes()))

    @property
    def held(self) -> tuple[str, ...]:
        """The classes the tree's baskets carry: the one each branch of objects is of.

        These are the classes a file describes first, before the tree's own record names
        ``TTree`` and its branches - the order ROOT's class map grows in, because a basket is
        written before the record that says where it went. A class a program declared is not
        one of them: its description comes from the declaration, not from this kit's table.
        """
        return tuple(
            dict.fromkeys(
                spec.classname
                for spec in self._specs
                if getattr(spec, "classname", None) is not None and not spec.declared()
            )
        )

    @property
    def declared(self) -> tuple[Any, ...]:
        """The classes of a macro's that this tree's objects are, described as declared."""
        return tuple(layout for spec in self._specs for layout in spec.declared())

    def compress(self, column: str, codes: int) -> None:
        """One column's baskets compressed otherwise than the file's: what
        ``TBranch::SetCompressionSettings`` does.

        ``codes`` is spelled as ROOT spells it, ``algorithm * 100 + level`` -
        ``404`` for LZ4 at level 4 - and goes in the branch's record, as ROOT's
        ``fCompress``, as well as deciding how its baskets are packed.
        """
        self._branch(column).compress = int(codes)

    def divert(self, files: Mapping[str, str]) -> None:
        """``TBranch::SetFile``: the baskets of the branches ``files`` names go to the file it
        gives for each, beside this one. A tree written in memory, only to be measured or read
        back, has nothing beside it: it keeps them, and names the file only while measured."""
        apart = self._file._file._owned
        for branch in self._every_branch():
            path = files.get(branch.name)
            if path is None:
                continue
            branch.baskets.file_name = path
            branch.baskets.home = self._file_apart(path) if apart else None

    def _every_branch(self) -> Iterator[Any]:
        """Every branch of the tree, those of an object under its own: each has ``baskets``."""
        for top in (*self._counters.values(), *self._tops):
            yield from (_Plain(top.name, top),) if isinstance(top, _Column) else top.walk()

    def _file_apart(self, path: str) -> Any:
        """The file some branches' baskets go to, made as ``TBranch::GetRealFileName`` places
        it - beside this one, where this one was given by its whole path - and compressed as
        this one. ROOT makes it only once a basket fills, and keeps the baskets of a tree
        smaller than that in the tree's record; here they are in the file however few."""
        if path not in self._apart:
            from .writer import create

            main = self._file._file
            placed = os.path.isabs(main.name) and ":/" not in path
            beside = os.path.join(os.path.dirname(main.name), path) if placed else path
            self._apart[path] = create(
                beside, compression=main._algorithm, level=main._level, label=path
            )
        return self._apart[path]

    def title_leaves(self, column: str, title: str) -> None:
        """Title a branch of several leaves by the leaf list it was declared with, as ROOT
        keeps it - ``Branch("s", &s, "a/I:b:c")`` is titled ``a/I:b:c``, not each leaf's
        type spelled out."""
        found = self._branch(column)
        if not isinstance(found, _Record):
            raise ValueError(
                f"{column!r} of {self.name!r} is not a branch of several leaves, so there is "
                f"no leaf list to title it by"
            )
        found.given = str(title)

    def fill(self, **values: Any) -> None:
        """Add one entry, with a value for every column.

            >>> tree.fill(energy=12.5, hits=[3, 1, 4, 1])     # doctest: +SKIP

        An entry that does not fit its columns is refused whole: nothing is
        written for any column, so the tree is exactly as it was.
        """
        self._row(values)

    def extend(self, rows: Iterable[Mapping[str, Any]] | Mapping[str, Any]) -> None:
        """Add many entries: a column of values for each column, or row after row.

            >>> tree.extend({"energy": energies, "hits": hits})   # doctest: +SKIP
            >>> tree.extend([{"energy": 1.0}, {"energy": 2.0}])   # doctest: +SKIP

        A mapping of column name to an array - one element, or one row of a
        fixed-size column, per entry - is the fast way, packed in C a column
        at a time; every column needs the same number of entries, and they go
        into baskets exactly as filling them one by one would have put them.
        A varying column takes a :class:`~.tree.Jagged`, an Awkward Array or a
        list of arrays, and a column of text a list of strings. Anything else
        is taken as entries, each a mapping of column to value. Either way a
        batch that does not fit is refused whole.
        """
        if isinstance(rows, Mapping):
            self._columns_at_once(rows)
            return
        for row in rows:
            self._row(row)

    def extend_watched(self, arrays: Mapping[str, Any]) -> int:
        """Add entries as :meth:`extend` does, but none after the one at which the baskets on
        file first pass the :attr:`watched` bytes; how many were added.

        ROOT looks at those bytes after every entry, and they change only when a basket goes
        out, so the entries are added a basket's worth at a time - up to the one that fills
        the first basket of any column to be full.
        """
        packed, count = self._packed(arrays)
        batch, done = _Batch(packed, count), 0
        while done < count and self.crossed is None:
            filling = [
                self._until_full(column, batch.sizes(name, done))
                for name, column in self._columns.items()
            ]
            filling += [self._until_full(counter, None) for counter in self._counters.values()]
            step = min(count - done, *filling)
            self._take(batch.rows(done, done + step), step)
            done += step
        return done

    def next_basket(self) -> int:
        """How many more entries fill a basket, the one that fills it among them: until that
        one, nothing goes to the file. It is known where every entry of every column is one
        size; where one is not, the very next entry might be it."""
        if any(isinstance(column, _Variable) for column in self._branches):
            return 1
        return min(self._until_full(column, None) for column in self._branches)

    def _columns_at_once(self, arrays: Mapping[str, Any]) -> None:
        self._take(*self._packed(arrays))

    def _packed(self, arrays: Mapping[str, Any]) -> tuple[dict[str, Packed], int]:
        """Many entries of every column, packed, and how many they are."""
        self._require_open()
        self._require_columns(arrays)
        packed = {name: _packed_by(col, arrays[name]) for name, col in self._columns.items()}
        counts = {name: _entries(self._columns[name], pair) for name, pair in packed.items()}
        if len(set(counts.values())) > 1:
            raise ValueError(
                f"the columns given to {self.name!r} hold different numbers of entries "
                f"({', '.join(f'{name}: {count}' for name, count in counts.items())}); a "
                f"tree whose columns disagree about that is a tree nothing can read"
            )
        return packed, next(iter(counts.values()))

    def _row(self, row: Mapping[str, Any]) -> None:
        """One entry: packed in full before any of it is kept."""
        self._require_open()
        self._require_columns(row)
        self._take({name: _packed_one(col, row[name]) for name, col in self._columns.items()}, 1)

    def _take(self, packed: dict[str, Packed], entries: int) -> None:
        """Count the rows, then keep what every column was given - or refuse it all."""
        for counter in self._counters.values():
            lengths = self._lengths(counter, packed)
            code = np.dtype(counter.typecode)
            _require_fits(counter, lengths, code)
            packed[counter.name] = (bytes(lengths.astype(code.newbyteorder(">")).tobytes()), None)
        feeds = [self._feed(column, packed[self._keys[id(column)]]) for column in self._branches]
        _interleaved(feeds)
        self._entries += entries

    def _lengths(self, counter: _Counter, packed: dict[str, Packed]) -> np.ndarray[Any, Any]:
        """What a counter says for each entry: the one length every column it counts has."""
        first, *others = counter.users
        lengths = _counts(first, packed)
        for other in others:
            theirs = _counts(other, packed)
            if not np.array_equal(lengths, theirs):
                at = int(np.flatnonzero(lengths != theirs)[0])
                raise ValueError(
                    f"{first.name!r} and {other.name!r} share the counter {counter.name!r}, "
                    f"and entry {self._entries + at} has {lengths[at]} values in one and "
                    f"{theirs[at]} in the other; the columns one counter counts hold as "
                    f"many values as each other in every entry"
                )
        return lengths

    def _feed(self, column: _Column, packed: Packed) -> Iterator[int]:
        raw, sizes = packed
        if sizes is None:
            return self._feed_fixed(column, raw, self._entries)
        return self._feed_rows(column, raw, sizes, self._entries)

    def _feed_fixed(self, column: _Column, raw: bytes, start: int = 0) -> Iterator[int]:
        """Pour many entries into one column, a basket's worth at a time.

        A basket goes out by ROOT's rule (see the module's docstring), which for
        a column of fixed-size entries is a fixed number of them - the same
        number a row at a time would have reached - so the file is the same
        whichever way the entries were given. A basket size told again while the
        fill is going on changes that number from the entry it was told at, and a
        size smaller than what the basket already holds sends it out with one
        entry more in it, which is what ROOT's own ``Fill`` then finds.
        """
        if self.only_at_cluster:  # ROOT's one-basket-per-cluster: nothing closes on size
            column.keep(raw, None)
            return
        size = column.size
        total = len(raw) // size
        at = 0
        while at < total:
            self._resized(column, start + at)
            per = self._per_basket(column)
            if column.pending >= per:  # the size shrank under the basket: it goes next entry
                column.keep(raw[at * size : (at + 1) * size], None)
                at += 1
                yield at
                self._flush(column, start + at)
                continue
            take = min(per - column.pending, self._before_resize(column, start + at, total - at))
            chunk = raw[at * size : (at + take) * size]
            column.keep(chunk, None)
            at += len(chunk) // size
            if column.pending >= per:
                yield at  # the entry that fills the basket, before it goes out
                self._flush(column, start + at)

    def _before_resize(self, column: _Column, entry: int, room: int) -> int:
        """How many entries may still be filled before this column's size is told again.

        A basket closes by the size in force, so the entry a size was told at ends the run
        the current size may fill: ROOT's own ``Fill`` reads the branch's size afresh at
        every entry, and the basket the smaller size no longer holds goes out at the next.
        """
        told = self._next_resize(column, entry)
        return room if told is None else max(1, min(room, told - entry))

    def _next_resize(self, column: _Column, entry: int) -> int | None:
        """The entry at which this column's basket size is told again, if it is."""
        schedule = self.basket_resizes.get(column.name)
        at = self._resized_at.get(column.name, 0)
        if not schedule or at >= len(schedule):
            return None
        return schedule[at][0]

    def _per_basket(self, column: _Column) -> int:
        """How many entries of a fixed column a basket holds at the size in force now."""
        room = column.basket_size - self._basket_keylen(column) - column.size
        return max(1, -(-room // column.size))

    def _resized(self, column: _Column, entry: int) -> None:
        """Take in the basket size told for ``column`` at or before ``entry``, if any.

        ROOT keeps one size per branch and a program that sets it again mid-fill changes
        where the baskets after that entry close; the sizes are applied once each, in the
        order they were told, so a size ``TTree::OptimizeBaskets`` worked out later is not
        undone by an older one.
        """
        schedule = self.basket_resizes.get(column.name)
        if not schedule:
            return
        at = self._resized_at.get(column.name, 0)
        while at < len(schedule) and schedule[at][0] <= entry:
            column.basket_size = schedule[at][1]
            at += 1
        self._resized_at[column.name] = at

    def _feed_rows(
        self, column: _Column, raw: bytes, sizes: np.ndarray[Any, Any], start: int = 0
    ) -> Iterator[int]:
        """Pour entries of different sizes into one column, a basket at a time.

        The same rule as for fixed entries, found for a whole
        batch at once: for each entry still to come, what the basket would
        weigh with it in, and the first that reaches the basket's size.
        """
        if self.only_at_cluster:  # ROOT's one-basket-per-cluster: nothing closes on size
            column.keep(raw, sizes)
            return
        at = done = 0
        while done < len(sizes):
            self._resized(column, start + done)
            filling = self._until_full(column, sizes[done:])
            rows = sizes[done : done + filling]
            full = len(rows) == filling
            end = at + int(rows.sum())
            column.keep(raw[at:end], rows)
            at, done = end, done + len(rows)
            if full:
                yield done
                self._flush(column, start + done)

    def _bits(self, column: _Column) -> int:
        """The IO-feature bits a basket of ``column`` carries.

        The tree's own, unless a program changed them on the basket it was handed: ROOT's
        basket is the one the branch will write, so what it says of itself is what goes on file.
        """
        held = self.io_features if column.io_bits is None else column.io_bits
        return int(held) & 0xFF

    def _generates(self, column: _Column) -> bool:
        """Whether this column's basket leaves out the table of where each entry begins.

        Only a tree told ``kGenerateOffsetMap`` may, and only for a column whose entries are as
        long as the leaf counting them says: ROOT's ``TBasket::CanGenerateOffsetArray``, which a
        reader reproduces from the counter's own values.
        """
        return bool(self._bits(column) & GENERATE_OFFSET_MAP) and column.row_shape() is not None

    def _until_full(self, column: _Column, sizes: np.ndarray[Any, Any] | None) -> int:
        """How many more entries fill a column's basket, the one that fills it among them.

        ``sizes`` are those of the entries to come where they differ; if all of them do not
        fill it, the answer is one more than they are.
        """
        if sizes is None:
            return self._per_basket(column) - column.pending
        # Eight bytes of every entry are its offsets', so no basket holds more than these.
        near = sizes[: column.basket_size // 8 + 1]
        counts = column.pending + np.arange(1, len(near) + 1)
        held = self._basket_keylen(column) + len(column.buffer)
        weights = held + np.cumsum(near) + 2 * 4 * counts + near
        over = np.flatnonzero(weights >= column.basket_size)
        return int(over[0]) + 1 if len(over) else len(sizes) + 1

    def _basket_keylen(self, column: _Column) -> int:
        """How long the key of each of a column's baskets is: the wide key ROOT gives them."""
        return self._basket_key(column.name, self._bits(column))

    def _basket_key(self, branch: str, bits: int | None = None) -> int:
        """How long the key of a basket of the branch ``branch`` is.

        A tree told IO features writes a byte of them into each basket's header, and ROOT's key
        length counts that byte - which is why a basket of a branch of a tree with the feature is
        a byte longer than the same branch's basket without it.
        """
        extra = 20 if (self.io_features if bits is None else bits) else 19
        return self._file._key_length("TBasket", branch, self.basket_tree, extra=extra, wide=True)

    def filling(self) -> Filling:
        """What ROOT holds of this tree while it is still being filled: what ``TTree::Print``
        and ``TBranch::GetTotalSize`` count before it is written.

        ROOT sends a basket out as soon as it is full, so only each branch's last one is
        in memory, and that one is streamed with its branch. This tree, fed the entries
        but not yet finished, is in the same state: its columns' baskets on file are the
        ones ROOT's would be, and their entries not yet sent out are the ones ROOT holds.
        """
        key = self._basket_key
        record = len(self._streamed(Measuring(held=True, basket_key=key), 0))
        if self.autosaved:  # TTree::AutoSave left the tree's key in its directory
            record += self._file._key_length(self.classname, self.name, self.title)
        columns = {column.name: column for column in self._branches}
        tops = {top.name: top for top in self._tops if not isinstance(top, _Column)}
        return Filling(record, key, columns, tops, self.classname)

    def zipped(self) -> int:
        """``TTree::GetZipBytes``: what the tree's baskets on file take, compressed."""
        return sum(column.zip_bytes for column in self._branches)

    def tot_bytes(self) -> int:
        """``TTree::GetTotBytes``: what the tree's baskets on file take, unpacked."""
        return sum(column.tot_bytes for column in self._branches)

    def _require_open(self) -> None:
        if self._file.closed:
            raise ValueError(
                f"the file this tree is in is closed; {self.name!r} holds the "
                f"{self._entries} entries it was given"
            )

    def _require_columns(self, row: Mapping[str, Any]) -> None:
        trouble = _mismatch(row, self._columns, self._counters)
        if not trouble:
            return
        raise ValueError(
            f"this entry of {self.name!r} has {' and '.join(trouble)}; its columns "
            f"are {', '.join(self._columns)}, and every entry needs all of them"
        )

    def _flush(self, column: _Column, filled: int | None = None) -> None:
        """Write what one column has gathered as a basket of its own.

        A column whose entries differ in size carries a table of where each
        begins behind them, which ``fLast`` - where the entries end - is how a
        reader finds. ``filled`` is how many entries the tree holds once the
        entry that filled the basket is in, for a basket that went out full.
        """
        if not column.pending:
            return
        self._send(column)
        if filled is not None and self.watched and self.crossed is None:
            if self.zipped() > self.watched:
                self.crossed = filled

    def _send(self, column: _Column) -> None:
        """The basket ``column`` has gathered, on file.

        A tree told IO features writes them as a byte of each basket's header, and a column whose
        entries a counter can size leaves the table of where each entry begins out altogether, so
        that a reader works one out from the counter's own values.
        """
        bits = self._bits(column)
        generate = self._generates(column)
        keylen = self._basket_keylen(column)
        payload = column.payload(keylen)
        table = b"" if generate else column.table(keylen)
        head = struct.pack(">hii", BASKET_VERSION, column.basket_size,
                           -column.nevbuf_size if bits else column.nevbuf_size)  # fmt: skip
        if bits:
            head += struct.pack(">B", bits)
        head += struct.pack(">iiB", column.pending, keylen + len(payload),
                            _GENERATED if generate else 0)  # fmt: skip
        seek, nbytes = (column.home or self._file)._put(
            "TBasket",
            column.name,
            self.basket_tree,
            payload + table,
            0,
            listed=False,
            extra=head,
            wide=True,
            codes=column.compress,
        )
        column.seeks.append(seek)
        column.sizes.append(nbytes)
        column.starts.append(column.starts[-1] + column.pending)
        column.tot_bytes += keylen + len(payload) + len(table)
        column.zip_bytes += nbytes
        column.emptied()

    def optimise_baskets(self, auto_flush: int) -> None:
        """``TTree::OptimizeBaskets``, as ``TTree::Fill`` calls it at the first autoflush: each
        branch's basket size made what its share of the tree's bytes so far asks for.

        ``auto_flush`` is the tree's ``fAutoFlush`` when it is called - set by the macro, or
        still ROOT's default - which says how many entries a cluster of baskets will hold. It
        is called once baskets are on file, so the tree's bytes are never none.
        A branch holding others keeps its size; the rest are sized by :func:`_optimised`, and
        ``TBranch::SetBasketSize`` keeps each above a hundred bytes and its name.
        """
        rows = self._leaf_rows()
        sizes = _optimised(rows, self.tot_bytes(), self._entries, auto_flush)
        for (holder, _nested), size in zip(rows, sizes, strict=True):
            if size is not None:
                floor = 100 + len(holder.name) + holder.entry_offset_len
                holder.basket_size = max(size, floor)
                self.optimised_at[holder.name] = self._entries

    def settle_basket_sizes(self, told: Mapping[str, int]) -> None:
        """Give each branch the basket size it ended with, as ``TBranch::GetBasketSize`` says.

        A size told to a branch part way through the fill is where its size ends - the ones
        its baskets closed by are the ones it had at the time - unless
        ``TTree::OptimizeBaskets`` worked one out after that, which ROOT keeps for the rest
        of the fill. The record the branch is written with carries whichever came last.
        """
        for name, size in told.items():
            if self.optimised_at.get(name, -1) > self._last_told(name):
                continue
            column = self._columns.get(name) or self._counters.get(name)
            if column is not None:
                column.basket_size = int(size)

    def _last_told(self, name: str) -> int:
        """The entry at which a branch's basket size was last told, or -1 for never."""
        schedule = self.basket_resizes.get(name) or []
        return schedule[-1][0] if schedule else -1

    def _leaf_rows(self) -> list[tuple[Any, bool]]:
        """Every leaf of the tree as ``TTree::OptimizeBaskets`` walks them: the baskets of the
        branch it is a leaf of, and whether that branch holds others."""
        objects = [top for top in self._tops if not isinstance(top, _Column)]
        rows = [row for top in objects for row in _object_rows(top)]
        theirs = {id(holder) for holder, _nested in rows}
        for column in self._branches:
            if id(column) not in theirs:
                leaves = len(column.leaves) if isinstance(column, _Record) else 1
                rows += [(column, False)] * leaves
        return rows

    def _branch(self, name: str) -> _Column:
        """The branch of this name - a column or a counter - as it is being written."""
        for column in self._branches:
            if column.name == name:
                return column
        raise KeyError(f"{name!r} is not a branch of {self.name!r}")

    def _flush_all(self) -> None:
        """Send out every basket part filled, so what comes next starts a basket afresh."""
        self.zipped_before = self.zipped()
        for column in self._branches:
            self._flush(column)

    def flush(self) -> None:
        """``FlushBaskets``: send out every basket part filled and end a cluster here.

        ROOT marks the entries filled since the last cluster as one cluster of
        their own, which a reader - ``TTree::GetClusterIterator``, distributed
        ``RDataFrame`` splitting the tree into tasks - sees as a boundary.
        """
        self._flush_all()
        if self._entries > (self._clusters[-1] if self._clusters else 0):
            self._clusters.append(self._entries)

    def _adopt(self, column: _Column, place: tuple[int, int], entries: int, size: int) -> None:
        """Take in a basket that is already on file, as a basket of ``column``.

        ``place`` is where the record is and how long, ``entries`` how many
        entries it holds and ``size`` how long it is unpacked, key and all.
        This is how baskets copied as they are from another tree - or left
        where they are in a file being added to - join the tree: the branch
        only has to say where they are. A basket part filled must have gone
        out first, or the entries would be out of order.
        """
        if column.pending:
            raise ValueError(
                f"{column.name!r} of {self.name!r} has entries of its own not yet in a "
                f"basket, and a basket from elsewhere would land before them"
            )
        seek, nbytes = place
        column.seeks.append(seek)
        column.sizes.append(nbytes)
        column.starts.append(column.starts[-1] + entries)
        column.tot_bytes += size
        column.zip_bytes += nbytes

    def _finish(self) -> None:
        """Flush what is left, then write the record that ties it all together."""
        for column in self._branches:
            self._flush(column)
        self._write_key()
        for top in self._tops:
            if self._apart and not isinstance(top, _Column):
                self._write_apart(top)
        for apart in self._apart.values():
            apart.close()
        self.finished = True

    def _write_apart(self, top: Any) -> None:
        """``TBranchElement::Streamer``: a branch that put a basket in a file of its own is
        written there too, under its own name, unless its top branch is given the same file."""
        main = self._file._file
        for branch in top.walk():
            home, held_by = branch.baskets.home, "" if branch is top else top.baskets.file_name
            if home is None or not branch.baskets.seeks or branch.baskets.file_name == held_by:
                continue
            origin = home._key_length(branch.kind, branch.name, branch.title)
            payload = branch.alone(origin, self._entries, self._file._codes)
            cycle = home._next_cycle(branch.name)
            home._put(branch.kind, branch.name, branch.title, payload, cycle, listed=True)
            home._file._used.update(main._used)
            home._file._branched |= main._branched
            home._file._carried.update(main._carried)

    def autosave(self) -> None:
        """``TTree::AutoSave``: the tree's record written into its directory as it stands.

        The cycles go on as ``Write`` takes them along: this record is the cycle the tree
        holds, the key before it stays as the backup, and the write that follows is the next
        one. The file's streamer info goes in behind it, as ``TFile::WriteStreamerInfo`` puts
        it, because the record that just landed names classes a reader may not know.
        """
        self._flush_all()
        self.saved_bytes = self.flushed_bytes = self.tot_bytes()
        self._write_key(keep=1)  # AutoSave deletes the key it replaces as it writes the new one
        self._file._file.write_streamers()
        self._cycle = self._file._next_cycle(self.name)
        self.autosaved = True

    def _write_key(self, keep: int = 2) -> None:
        """The tree's own record, at the cycle it holds, with ``keep`` cycles listed.

        ROOT writes a tree's key with ``kOverwrite``, which leaves the key it replaces as the
        backup cycle and lets go of the one before that: a tree written three times leaves
        two keys in its directory and its first record given back to the free list. An
        ``AutoSave`` is the other way round - it deletes the very key it replaces, after the
        new one is written - so a tree that saves itself keeps its newest cycle alone, and the
        ``Write`` behind the last save is what leaves the backup beside it.
        """
        keylen = self._file._key_length(self.classname, self.name, self.title)
        payload = self._payload(keylen)
        seek, nbytes = self._file._put(
            self.classname, self.name, self.title, payload, self._cycle, listed=True
        )
        self._keys_written.append((self._cycle, seek, nbytes, keylen + len(payload)))
        while len(self._keys_written) > keep:
            cycle, gone_seek, gone_bytes, gone_unpacked = self._keys_written.pop(0)
            self._file._drop(self.name, cycle, (gone_seek, gone_bytes, gone_unpacked))

    def _payload(self, origin: int) -> bytes:
        """The tree's own record: its fields, its branches, then its leaves.

        ``origin`` is how long the key in front of this will be, because the
        leaves are written once inside their branches and referred to after
        by where they landed - counted, as every place in a record is, from
        the start of the key rather than the start of the record. A varying
        column's leaf points at its counter's the same way.
        """
        buf = WBuffer(origin)
        buf.backrefs = True  # one buffer holds it all, so a class is named once, as ROOT does
        return self._streamed(buf, origin)

    def _streamed(self, buf: WBuffer, origin: int) -> bytes:
        wrapper = TREE_KINDS[self.classname]
        outer = buf.start(wrapper) if wrapper is not None else None
        self._tree_record(buf, origin)
        if outer is not None:
            buf.i32(len(self._branches))  # the ntuple's fNvar: a variable a branch
            buf.end(outer)
        return bytes(buf.data)

    def root_record(self) -> tuple[int, int]:
        """What ROOT 6.40's key and record for this tree would weigh, unpacked and on file.

        ``TTree::Print`` counts both: the record as ROOT streams it - its
        classes named once, with the ``fIOFeatures`` this writer's older
        records do not carry - and what compressing that takes on file,
        which this writer works out by compressing a record of that length.
        """
        keylen = self._file._key_length(self.classname, self.name, self.title)
        record = self._streamed(Measuring(held=True, origin=keylen), keylen)
        return keylen + len(record), keylen + len(self._file._file._squeeze(record))

    def _tree_record(self, buf: WBuffer, origin: int) -> None:
        """The ``TTree`` itself: the whole record, or the base of a ``TNtuple``'s."""
        index = buf.start(version(buf, "TTree", TREE_VERSION))
        buf.named(self.name, self.title, BITS | TREE_BITS)
        _attributes(buf)
        columns = self._branches
        buf.i64(self._entries)
        buf.i64(sum(column.tot_bytes for column in columns))
        buf.i64(sum(column.zip_bytes for column in columns))
        buf.i64(self.saved_bytes)  # fSavedBytes: what the last autosave had written
        buf.i64(self.flushed_bytes)  # fFlushedBytes: and what its baskets took by then
        buf.raw(struct.pack(">d", WEIGHT))
        buf.i32(0)  # fTimerInterval
        buf.i32(SCAN_FIELD)
        buf.i32(0)  # fUpdate
        buf.i32(OFFSET_LEN)  # fDefaultEntryOffsetLen
        ranges = self._cluster_ranges()
        buf.i32(len(ranges))  # fNClusterRange: a range for each cluster flush closed
        buf.i64(MAX_ENTRIES)
        buf.i64(MAX_ENTRIES)  # fMaxEntryLoop
        buf.i64(0)  # fMaxVirtualSize
        buf.i64(self.auto_save)  # fAutoSave
        buf.i64(self.auto_flush)  # fAutoFlush
        buf.i64(ESTIMATE)
        _cluster_arrays(buf, ranges, self._cluster_sizes())
        buf.features()
        # The tree owns its branches - TCollection's kIsOwner, which ROOT's array carries.
        branches = _objarray(buf, len(self._tops) + len(self._counters), BITS | OWNER_BIT)
        every = self._write_branches(buf, origin)
        buf.end(branches)
        leaves = _objarray(buf, len(every))
        for place in every:
            buf.u32(place)  # the leaf itself is in its branch
        buf.end(leaves)
        used = self._file._file._used
        _tree_list(buf, "", self.aliases, used, origin)
        buf.i32(0)  # fIndexValues: an empty TArrayD
        buf.i32(0)  # fIndex: an empty TArrayI
        _tree_index(buf, self.index)
        _tree_friends(buf, self.friends, origin)
        _tree_list(buf, "UserInfo", self.user_info, used, origin)
        buf.u32(0)  # fBranchRef: none
        buf.end(index)

    def set_index(self, index: Any) -> None:
        """Write ``index`` - an :class:`~.objects.IndexRecord` - with the tree, as ROOT writes
        the ``TTreeIndex`` ``BuildIndex`` made; its base is described in the file, as ROOT
        describes it, and the index itself, streamed by hand, is not."""
        self.index = index
        self._file._file._used["TVirtualIndex"] = None

    def set_friends(self, friends: Sequence[Friendship]) -> None:
        """Write ``friends`` with the tree, as ROOT writes what ``AddFriend`` was given. The
        file then describes ``TFriendElement`` too, which a tree does not say it can hold."""
        self.friends = list(friends)
        self._file._file._used["TFriendElement"] = None

    def set_aliases(self, aliases: Mapping[str, str]) -> None:
        """Write the names ``aliases`` gives expressions with the tree, as ``SetAlias`` does."""
        from .writer import Record

        self.aliases = [
            Record("TNamed", {"fName": name, "fTitle": text}) for name, text in aliases.items()
        ]

    def _cluster_ranges(self) -> list[int]:
        """``fClusterRangeEnd``: the last entry of each cluster :meth:`flush` closed - none when
        it was never called, which leaves the clusters to ``fAutoFlush``."""
        return [end - 1 for end in self._clusters]

    def _cluster_sizes(self) -> list[int]:
        """``fClusterSize``: what ``TTree::MarkEventCluster`` records for each range - the
        autoflush's entries when they are set, else the entries the range itself holds."""
        if self.auto_flush > 0:
            return [self.auto_flush] * len(self._clusters)
        return [end - start for start, end in _pairs(self._clusters)]

    def _write_branches(self, buf: WBuffer, origin: int) -> list[int]:
        """Every branch in order; what the tree's list of leaves holds for each leaf comes back.

        A plain column's counter goes in just before the first column it counts;
        a branch of objects writes itself and every branch under it.
        """
        from .wbranch import LeafRefs

        refs = LeafRefs(origin, self._entries, self._file._codes)
        places: dict[str, list[int]] = {}
        every: list[int] = []
        for top in self._tops:
            if not isinstance(top, _Column):
                top.write(buf, refs)
                every += [refs.ref(leaf) for leaf in top.leaves()]
                continue
            if isinstance(top, _Rows) and top.counter.name not in places:
                every += self._plain(buf, top.counter, places, origin)
            every += self._plain(buf, top, places, origin)
        return every

    def _plain(
        self, buf: WBuffer, column: _Column, places: dict[str, list[int]], origin: int
    ) -> list[int]:
        """One plain column, pointing at its counter's leaf if it has one."""
        count = 0
        if isinstance(column, _Rows):
            count = origin + places[column.counter.name][0] + MAP_OFFSET
        codes = self._file._codes if column.compress is None else column.compress
        places[column.name] = _branch(
            buf, column, self._entries, codes, count, titles_type=self.classname == "TTree"
        )
        return [origin + place + MAP_OFFSET for place in places[column.name]]


class _Plain(NamedTuple):
    """A branch of one column, as a branch of an object has its own: its name and baskets."""

    name: str
    baskets: _Column


def _object_rows(branch: Any) -> list[tuple[Any, bool]]:
    """A branch of objects' leaves and those of the branches under it, as
    :meth:`WritableTree._leaf_rows` lists them."""
    rows = [(branch.baskets, bool(branch.children))] * len(branch.own)
    for child in branch.children:
        rows += _object_rows(child)
    return rows


#: ``TTree::OptimizeBaskets``'s bounds: the least and most a basket starts out allowed, the
#: least it can ever be, the most its memory factor scales by, and the size a basket past ten
#: million bytes falls back to. ROOT's hard upper limit of a gigabyte is never reached: the
#: bounds scale by a hundred at the most.
BASKET_MIN, BASKET_MAX, HARD_MIN, MOST_FACTOR, TOO_BIG = 512, 256_000, 8, 100.0, 10_000_000


def _optimised(
    rows: list[tuple[Any, bool]], tree_size: int, entries: int, auto_flush: int
) -> list[int | None]:
    """The basket size ``TTree::OptimizeBaskets`` gives the branch of each leaf - ``None`` for a
    branch holding others - in its two passes: the first sizes each branch by its share of
    the tree's bytes, and scales the bounds to the memory the tree has; the second sizes
    them again within those, with room for a cluster's table of entries, rounded up to a
    whole 512 bytes. ROOT's own arithmetic, unsigned truncations and all."""
    average = tree_size / len(rows)

    def sized(bounds: tuple[int, int, float], second: bool) -> list[int | None]:
        return [None if nested else _sized(holder, average, entries, auto_flush, bounds, second)
                for holder, nested in rows]  # fmt: skip

    first = sized((BASKET_MIN, BASKET_MAX, 1.0), False)
    used = sum(size for size in first if size is not None)
    factor = min(tree_size / used, MOST_FACTOR) if used else MOST_FACTOR
    bounds = (max(int(BASKET_MIN * factor), HARD_MIN), int(BASKET_MAX * factor), factor)
    return sized(bounds, True)


def _sized(
    holder: Any,
    average: float,
    entries: int,
    auto_flush: int,
    bounds: tuple[int, int, float],
    second: bool,
) -> int:
    """One branch's basket size in one pass of :func:`_optimised`."""
    low, high, factor = bounds
    total = holder.tot_bytes
    one = 1 + int(total / entries)  # one entry's bytes: no basket is made smaller
    size = int(min(holder.basket_size * (total / average) * factor, high))
    if second:
        if holder.entry_offset_len:  # room for the cluster's table of where entries begin
            size += (auto_flush if auto_flush > 0 else entries) * 4 * 2
        size = size - size % 512 + 512
    size = max(size, one, low)
    return high if size > TOO_BIG else size


def _packed_one(column: _Column, value: Any) -> Packed:
    """One entry, packed: by the column, unless it is stored already."""
    if not isinstance(value, Stored):
        return column.pack_one(value)
    sized = isinstance(column, _Variable)
    return value, np.asarray([len(value)], dtype=np.int64) if sized else None


def _packed_by(column: _Column, values: Any) -> Packed:
    """A column's entries, packed: by the column, but for those that are stored already."""
    if not isinstance(values, list) or not any(isinstance(one, Stored) for one in values):
        return column.pack_many(values)
    pieces = [_packed_one(column, one)[0] for one in values]
    sizes = np.asarray([len(piece) for piece in pieces], dtype=np.int64)
    return Placed.joined(pieces), sizes if isinstance(column, _Variable) else None


class _Batch:
    """Entries packed for every column, to be taken a few at a time."""

    def __init__(self, packed: dict[str, Packed], count: int) -> None:
        self.packed, self.count = packed, count
        #: Where each entry of a column ends, for those whose entries differ in size.
        self.ends = {
            name: np.cumsum(sizes) for name, (_, sizes) in packed.items() if sizes is not None
        }

    def sizes(self, name: str, low: int) -> np.ndarray[Any, Any] | None:
        """The sizes of a column's entries from ``low`` on, where they differ."""
        sizes = self.packed[name][1]
        return None if sizes is None else sizes[low:]

    def rows(self, low: int, high: int) -> dict[str, Packed]:
        """The entries from ``low`` up to ``high``, packed as they were."""
        return {name: self._column(name, low, high) for name in self.packed}

    def _column(self, name: str, low: int, high: int) -> Packed:
        raw, sizes = self.packed[name]
        if sizes is None:
            width = len(raw) // self.count
            return raw[low * width : high * width], None
        ends = self.ends[name]
        begin = int(ends[low - 1]) if low else 0
        return raw[begin : int(ends[high - 1])], sizes[low:high]


def _interleaved(feeds: list[Iterator[int]]) -> None:
    """Every column's entries fed in, their baskets sent out in the order ROOT's would go.

    ``TTree::Fill`` fills each branch in turn for one entry before the next,
    so its baskets go out in the order of the entry that filled each, and
    for one entry in the order of the branches. Each feed says the entry
    that fills its next basket before sending it; the one with the earliest,
    the first branch among equals, goes first - so the baskets land where
    ROOT's would, and the tree says the same of where they are.
    """
    waiting: list[Waiting] = []
    for order, feed in enumerate(feeds):
        _advance(waiting, order, feed)
    while waiting:
        _entry, order, feed = heapq.heappop(waiting)
        _advance(waiting, order, feed)


def _advance(waiting: list[Waiting], order: int, feed: Iterator[int]) -> None:
    """Send out the basket a feed holds ready, then let it fill up to its next one."""
    found = next(feed, None)
    if found is not None:
        heapq.heappush(waiting, (found, order, feed))


def _counts(column: _Rows, packed: dict[str, Packed]) -> np.ndarray[Any, Any]:
    """How many values each entry of a varying column holds, from its packed sizes."""
    sizes = packed[column.name][1]
    assert sizes is not None
    return sizes // column.itemsize


def _cluster_arrays(buf: WBuffer, ends: list[int], sizes: list[int]) -> None:
    """``fClusterRangeEnd`` and ``fClusterSize``: each array behind a byte saying it is there."""
    for values in (ends, sizes):
        buf.u8(1 if values else 0)
        for value in values:
            buf.i64(value)


def _pairs(ends: list[int]) -> list[tuple[int, int]]:
    """Each cluster's first entry and one past its last, from where each ends."""
    return list(zip([0, *ends], ends, strict=False))
