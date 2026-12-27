"""From what a branch says it holds to what Python gets back.

A column is one of three shapes and no more: a flat run of numbers, rows of
numbers of differing lengths, or one Python object per entry. Everything
ROOT can write into a branch - a member split out of a C++ class, a
``vector<float>``, a ``map<string,short>`` - lands in one of the three, and
whatever does not land in one of them is refused by name rather than read
approximately. A plausible misreading of physics data is worse than a
refusal, which is why this module says no as precisely as it says yes.
"""

from __future__ import annotations

import datetime
import math
import re
import struct
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, NamedTuple, cast

import numpy as np

from .buffer import BYTE_COUNT_MASK, Buffer, as_datetime, gather, numbers
from .cxx import SEQUENCES, Complex, Mapping, Pair, Prim, Seq, Str, parse, py_name
from .errors import FormatError, UnsupportedFeatureError
from .plugins import lookup, lookup_loaded
from .rootarrays import ARRAYS as ARRAYS
from .streamers import Member, read_layouts, reconcile
from .winfo import INFOS

if TYPE_CHECKING:
    from .file import Source
    from .objects import BranchRecord, LeafRecord
    from .streamers import Described
    from .tree import Basket

__all__ = ["Column", "Flat", "Rows", "Values", "Members", "Refused", "build", "whole_object"]

#: The bytes a record's byte count word takes. ``TBufferFile::CheckByteCount`` counts the
#: bytes it reports from just past that word: a v1 file's ``vector<ParticleImplVec>`` record
#: whose word says 48 is reported as ``56 instead of 44``, and an empty one's 12 as ``8``.
BYTE_COUNT = 4

#: Set in a record's version when a container was written field by field
#: rather than object by object: all the keys, then all the values.
MEMBER_WISE = 0x4000

#: ``TObject::kIsOnHeap | kNotDeleted``: the two bits a ``TObject`` carries for an object made
#: with ``new`` and not yet deleted. A file never holds them - ``TObject::Streamer`` masks them
#: out when it writes, since where the reading process made the object is not the writer's to
#: say - so ROOT's reader sets them on the object it fills, and so does this one: the oracle
#: reading a ``TClonesArray`` of ``TNamed`` prints ``50331648`` for a word the file holds as 0.
HEAP_BITS = 0x03000000

#: ``TObject::kIsReferenced``: the object is one a ``TRef`` may point at, which the word the
#: file holds says with this bit.
IS_REFERENCED = 1 << 4

#: The bits of ``fUniqueID`` that hold the object's own number; the byte above them is the
#: reading process's. ROOT's writer stores the number alone - where an object was numbered is
#: not something the writing process can say - and its reader folds the byte in, so a
#: ``fUniqueID`` read back is ``((index + 1) << 24) | number``: the oracle prints ``16777225``
#: for a file holding ``9``, and ``0`` for an object no process ever numbered.
UID_MASK = 0x00FFFFFF

#: The byte of ``fUniqueID`` that names the process an object was numbered in, above the
#: number itself: zero when nothing ever numbered the object.
PID_MASK = 0xFF000000

#: ``TBufferIO::GetPidOffset``: the byte ROOT's reader adds, the index of the ``ProcessID``
#: record the object was numbered in plus one. It is the index plus one rather than the index
#: because zero has to mean "no process", which is what an unreferenced object's byte is. A
#: file whose objects the reader itself numbers holds one ``ProcessID`` record, index 0, so
#: this reader stamps ``1`` on an identifier that arrived without a byte; one written where a
#: second process was at work stores the byte of the process that numbered the object, and
#: that byte is the file's own answer (see :func:`_numbered`).
PID_OFFSET = 1

#: The layouts the program's own classes have in memory, by name, as ROOT's dictionary holds
#: them. A file written by another vintage of a class records a layout that is not the one
#: the objects in memory have, and only the layer that declares a class knows the latter, so
#: it publishes it here with :func:`declare`.
DECLARED: dict[str, Described] = {}


def declare(name: str, layout: Described) -> None:
    """Record the layout the program's class ``name`` has in memory, as a dictionary would.

    A class described a second time is described again and the second description stands,
    as re-declaring a class in ROOT replaces what its dictionary said of it.
    """
    DECLARED[name] = layout


#: A record header - four bytes of byte count, two of version.
RECORD = 6

#: The streamer type of a member, offset by the shape it was declared in:
#: ``fType`` is the fundamental type plus one of these.
OFFSET_L = 20  # a fixed-size array, ``x[10]``
OFFSET_P = 40  # a pointer to a counted one, ``x[n]``

#: The streamer types that are a class instance written into the entry: a base
#: class, and a member held by value with or without a dictionary of its own.
OBJECTS = (0, 61, 62)

#: The members held by value among those: which a pair's read dresses as the objects
#: their classes are, the way the same class's own key answers one.
OBJECTS_HELD_BY_VALUE = (61, 62)

#: The streamer types that are a pointer: the ones the class promises are
#: always there, which ROOT writes in place, and the ones that may be null and
#: so carry the name of the class they point at - or, for an object written
#: earlier in the same entry, a reference back to where it was written.
OBJECTS_HELD = (63, 68)
OBJECTS_POINTED = (64, 69)

#: The streamer types of one whole object written into the entry as it stands - a member
#: held by value, or one the class promises is there - every object of a split collection
#: the entry holds having one of its own, with a record in front to say where it ends.
OBJECTS_INLINE = (61, 62, *OBJECTS_HELD)

#: The collections that stream themselves rather than by the members they
#: declare, each holding objects that say which class they are: a list, which
#: keeps beside each object the option it was added under, and an array, which
#: keeps its length instead.
LISTS = ("TList", "THashList", "TSortedList")
OBJECT_ARRAYS = ("TObjArray",)

#: The array of one class, which names that class once at the front rather
#: than in front of every object it holds.
CLONES = ("TClonesArray",)

#: Everything above, which writes itself its own way: what the file says its
#: members are would not read one of these, and neither would reading it a
#: member at a time.
SELF_STREAMING = frozenset(LISTS + OBJECT_ARRAYS + CLONES + tuple(ARRAYS))

#: Classes whose description, in a file that has one, is not what they write: RooFit's array of
#: a node's proxies is described as the ``TObjArray`` it derives from and streams itself as
#: references. A node is then its class's name, as in a file that does not describe it.
MISDESCRIBED = frozenset({"RooRefArray"})

#: The two bases ROOT gives its own classes, which stream themselves rather
#: than being written out the way the streamer information describes them.
TOBJECT, TNAMED = 66, 67

#: The two fundamental types that are not their own width: a float squeezed
#: into a range the declaration's comment spells out. ``True`` for the one
#: that is a ``double`` when the comment asks for nothing in particular.
PACKED = {9: True, 19: False}

#: The fundamental types, as ROOT numbers them in a streamer.
BASIC: dict[int, Prim] = {
    1: Prim("int8", "b", 1),
    2: Prim("int16", "h", 2),
    3: Prim("int32", "i", 4),
    4: Prim("int64", "q", 8),
    5: Prim("float32", "f", 4),
    6: Prim("int32", "i", 4),  # a counter, which is an int that another branch uses
    8: Prim("float64", "d", 8),
    11: Prim("uint8", "B", 1),
    12: Prim("uint16", "H", 2),
    13: Prim("uint32", "I", 4),
    14: Prim("uint64", "Q", 8),
    15: Prim("uint32", "I", 4),  # a bit field, which is written as the integer it is
    16: Prim("int64", "q", 8),
    17: Prim("uint64", "Q", 8),
    18: Prim("bool", "b", 1),
}

#: What the streamer types this reader will not decode actually are, so that
#: a refusal names the thing rather than the number.
KINDS = {
    0: "a base class written into the entry",
    10: "a legacy char",
    63: "a pointer to an object",
    64: "a pointer to an object",
    365: "an STL string",
    500: "a class with a streamer of its own",
    501: "a loop over a member of another class",
}

#: How a packed float column turns its bytes into the doubles they stand for.
Unpack = Callable[[bytes], "np.ndarray[Any, Any]"]

#: A ``Float16_t`` on disk: the float's exponent byte, then a sign bit over
#: however much of the mantissa its declaration asked to keep.
_TRUNCATED = np.dtype([("exp", "u1"), ("man", ">u2")])

#: How ROOT lets a packing range be written in units of pi, longest first.
_PI = (
    ("2pi", 2 * math.pi),
    ("2*pi", 2 * math.pi),
    ("twopi", 2 * math.pi),
    ("pi/2", math.pi / 2),
    ("pi/4", math.pi / 4),
    ("pi", math.pi),
)


class Column:
    """How one branch's bytes become values, and what to call them."""

    __slots__ = ("typename",)
    #: ``flat``, ``rows``, ``values`` or ``refused``.
    kind = "refused"

    def __init__(self, typename: str | None) -> None:
        self.typename = typename

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.typename or 'unreadable'}>"


class Numeric(Column):
    """A column of numbers: how wide one is on disk, and how it decodes.

    Nearly every column is the machine's own numbers in the other byte order,
    which is a byte swap and nothing else. A ``Double32_t`` is not: it is a
    double squeezed into three or four bytes, and ``unpack`` is how those
    bytes come back out as doubles.
    """

    __slots__ = ("typecode", "itemsize", "unpack")

    def __init__(self, prim: Prim, unpack: Unpack | None = None) -> None:
        super().__init__(prim.typename)
        self.typecode = prim.typecode
        #: Bytes one value takes in the file, which is not always its width here.
        self.itemsize = prim.itemsize
        self.unpack = unpack

    @property
    def dtype(self) -> np.dtype[Any]:
        """The NumPy type the values come back as, which is the ``typename``."""
        return np.dtype(self.typename)

    def decode(self, raw: bytes) -> np.ndarray[Any, Any]:
        """A run of values, from the bytes the file holds them in."""
        if self.unpack is not None:
            return self.unpack(raw)
        return numbers(raw, str(self.typename))


class Flat(Numeric):
    """The same number of values in every entry, one after another."""

    __slots__ = ("length",)
    kind = "flat"

    def __init__(self, prim: Prim, length: int, unpack: Unpack | None = None) -> None:
        super().__init__(prim, unpack)
        self.length = length


class Rows(Numeric):
    """A different number of values in each entry, and where each row is."""

    __slots__ = ("header", "counted")
    kind = "rows"

    def __init__(
        self,
        prim: Prim,
        header: int,
        counted: bool,
        unpack: Unpack | None = None,
    ) -> None:
        super().__init__(prim, unpack)
        #: Bytes in front of the values: none, a marker byte, or a record.
        self.header = header
        #: Does the entry say how many values it holds, or only where it ends?
        self.counted = counted

    def spans(
        self, basket: Basket, low: int, high: int, offset: int
    ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Where entries ``low`` to ``high`` start and stop inside the basket.

        A container says how many values it holds in the four bytes in front
        of them, and that count is checked against the room the entry was
        written into rather than trusted: a count that overruns is a file
        that would otherwise be read as its neighbour's values.
        """
        start = basket.starts(low, high, offset) + self.header
        end = basket.ends(low, high)
        if not self.counted:
            return start, end
        counts = np.frombuffer(gather(basket.data, start - 4, np.full(len(start), 4)), ">u4")
        stop = start + counts.astype(np.int64) * self.itemsize
        over = np.flatnonzero(stop > end)
        if len(over):
            first = int(over[0])
            raise FormatError(
                f"an entry says it holds {int(counts[first])} values, which do not fit in the "
                f"{int(end[first] - start[first])} bytes it was written into"
            )
        return start, stop

    def taken(
        self, data: bytes, at: np.ndarray[Any, Any], end: np.ndarray[Any, Any]
    ) -> tuple[np.ndarray[Any, Any], bytes]:
        """How many values each of the entries ``data[at:end]`` holds, and their bytes."""
        return (end - at) // self.itemsize, gather(data, at, end - at)


class Values(Column):
    """One Python object per entry: a string, a list, a dict."""

    __slots__ = ("_read",)
    kind = "values"

    def __init__(self, typename: str, read: Callable[[Buffer], Any]) -> None:
        super().__init__(typename)
        self._read = read

    def value(self, buf: Buffer, at: int) -> Any:
        buf.pos = at
        return self._read(buf)


class Each(Values):
    """A list per entry: one value for each object of a split collection.

    The objects' values are written one after another with no count in
    front, so they are read until the entry ends - which the basket says -
    each value saying for itself where it stops.
    """

    __slots__ = ()

    def __init__(self, one: Values) -> None:
        super().__init__("list", one._read)

    def items(self, buf: Buffer, at: int, end: int) -> list[Any]:
        buf.pos = at
        found = []
        while buf.pos < end:
            found.append(self._read(buf))
        return found


class Arrays(Values):
    """A list of arrays per entry: the counted array each object of a split collection holds,
    ``Double32_t *fPointValue; //[fNsp]`` of every track.

    Each is a marker byte and its numbers, with nothing to say how many: that is the
    ``counter`` of the same object, which is a branch beside this one. The tree holding both
    gives ``counts``, the counter's values for a range of entries.
    """

    __slots__ = ("counter", "counts", "_one")

    def __init__(self, counter: str, one: Step) -> None:
        super().__init__("list", _char_star)  # nothing of it is read without its counts
        self.counter = counter
        self.counts: Callable[[int, int], Any] | None = None
        self._one = one

    def arrays(self, buf: Buffer, at: int, counts: Any) -> list[Any]:
        """One entry's arrays, of as many numbers each as ``counts`` says."""
        buf.pos = at
        return [self._one(buf, {self.counter: count}) for count in counts]


class Members(Column):
    """A branch with no bytes of its own, whose members are the branches under it.

    This is what ROOT leaves behind when it splits a C++ object: the object
    itself is a branch holding nothing, and each member is a branch of its own
    beneath it. There is nothing here to decode - the values come from the
    members - so this class carries only the name of the shape they go back
    into, which is a plain :class:`dict` per entry.
    """

    __slots__ = ()
    kind = "members"

    def __init__(self) -> None:
        super().__init__("dict")


class Refused(Column):
    """A column this reader will not guess at, and the reason in words."""

    __slots__ = ("reason",)

    def __init__(self, reason: str) -> None:
        super().__init__(None)
        self.reason = reason


# -- reading one value ------------------------------------------------------


def _items(node: Any, buf: Buffer, count: int) -> Any:
    """``count`` values of one type, written one after another."""
    if isinstance(node, Prim):
        return numbers(buf.take(count * node.itemsize), node.typename)
    if isinstance(node, Str):
        return [buf.string() for _ in range(count)]
    return [_items(node.item, buf, buf.u32()) for _ in range(count)]


def _block(node: Any, buf: Buffer, count: int) -> Any:
    """One member-wise block: a run of values of one type, all together.

    A block of a class is introduced by a record of its own; a block of
    numbers, or of ``TString``, is simply the values. An empty container has
    no blocks at all, not even the records that would introduce them.
    """
    if count and not isinstance(node, Prim) and not (isinstance(node, Str) and not node.record):
        buf.header()
    return _items(node, buf, count)


def _string(buf: Buffer) -> str:
    """A string standing alone in the entry, as a top-level branch writes it."""
    return buf.string()


def _member_string(buf: Buffer) -> str:
    """A string that is a member of a class, which carries a record header."""
    buf.header()
    return buf.string()


#: How C++ spells each part a ``std::complex`` of numbers here can hold, by its code.
_COMPLEX_PARTS = {"f": "float", "d": "double"}


def _complex_of(code: str) -> Any:
    """The class a ``std::complex`` of the numbers ``code`` spells is, kept per code.

    A container of complexes comes back as the complexes it holds, not as the pairs of
    numbers its member-wise record spells them as - which is what a comparison against
    the container in memory compares, as a key's items already do (:func:`_key_object`).
    """
    from .cppstd import containers

    found = _COMPLEX_CLASSES.get(code)
    if found is None:
        found = containers.class_for(f"complex<{_COMPLEX_PARTS[code]}>")
        assert found is not None, code
        _COMPLEX_CLASSES[code] = found
    return found


#: The class of each width of complex, kept so a column of them is made once.
_COMPLEX_CLASSES: dict[str, Any] = {}


def _pair_run(item: Pair, mapped: bool = False) -> Callable[[Buffer], list[Any]]:
    """A container of pairs, written like a map that is not one: all the firsts in a block,
    then all the seconds - or, of a member marked ``//||``, each pair a record of its own, and
    of a ``multimap``, which is ``mapped``, its key and its value with no record."""
    one = (
        (lambda buf: _pairs_of(Mapping(item.first, item.second), buf, 1)[0])
        if mapped
        else (_streamed(lambda buf: (_pair_part(item.first, buf), _pair_part(item.second, buf))))
    )

    def read(buf: Buffer) -> list[Any]:
        version, end = buf.header()
        if version & MEMBER_WISE:
            if buf.i16() <= 0:
                buf.u32()  # a pair has no version of its own, only a checksum
            count = buf.u32()
            firsts = _block(item.first, buf, count)
            seconds = _block(item.second, buf, count)
            found = list(zip(firsts, seconds, strict=True))
        else:
            found = [one(buf) for _ in range(buf.u32())]
        if end is not None and buf.pos != end:
            raise FormatError(
                f"a container of {len(found)} pairs ended {abs(end - buf.pos)} bytes "
                f"from where it said it would, so what was read out of it "
                f"cannot be trusted"
            )
        if isinstance(item, Complex):
            made = _complex_of(cast(Prim, item.first).typecode)
            return [made(real, imaginary) for real, imaginary in found]
        return found

    return read


def _pair_part(node: Any, buf: Buffer) -> Any:
    """One part of a pair that is an object of its own, which is a member of it: a string, or a
    container, has a record in front that a number has not."""
    if isinstance(node, Prim):
        return _single(node, buf)
    return _member_string(buf) if isinstance(node, Str) else _reader(node)(buf)


def _sequence(item: Any) -> Callable[[Buffer], Any]:
    if isinstance(item, Pair):
        return _pair_run(item)

    def read(buf: Buffer) -> Any:
        version, _end = buf.header()
        if version & MEMBER_WISE:
            raise UnsupportedFeatureError(
                "this container was written field by field, which happens for a "
                "container of C++ objects and is not a shape this reader decodes"
            )
        return _items(item, buf, buf.u32())

    return read


def _single(node: Any, buf: Buffer) -> Any:
    """One value of one type, as a Python value rather than a run of one."""
    value = _items(node, buf, 1)[0]
    return value.item() if isinstance(value, np.generic) else value


def _pairs_of(node: Mapping, buf: Buffer, count: int) -> list[tuple[Any, Any]]:
    """``count`` pairs written one after another, each key before its value."""
    return [(_single(node.key, buf), _single(node.value, buf)) for _ in range(count)]


def _mapping(node: Mapping) -> Callable[[Buffer], Any]:
    def read(buf: Buffer) -> Any:
        version, _end = buf.header()
        if not version & MEMBER_WISE:
            # A map inside an object ROOT streams by its class - the parameter
            # names a ``TFormula`` keeps - goes pair by pair: the count, then
            # each key followed by its value.
            count = buf.u32()
            return dict(_pairs_of(node, buf, count))
        if buf.i16() <= 0:
            buf.u32()  # a class with no version of its own says so with a checksum
        count = buf.u32()
        keys = _block(node.key, buf, count)
        values = _block(node.value, buf, count)
        return dict(zip(keys, values, strict=True))

    return read


# -- deciding what a column is ----------------------------------------------


def _nested(node: Any) -> str:
    """Why a type below the top of an entry cannot be read, if it cannot."""
    if isinstance(node, Mapping):
        return "a map inside another container, which no file this reader has met writes"
    if isinstance(node, Pair):
        return "a pair below the top of its container, which no file this reader has met writes"
    if isinstance(node, Seq):
        return _nested(node.item)
    return ""


def _unusable(node: Any) -> str:
    """Why a whole column cannot be read, if it cannot."""
    if isinstance(node, Mapping):
        if not isinstance(node.key, (Prim, Str)):
            return "a map keyed by a container, which is not a thing a dict can be keyed by"
        return _nested(node.value)
    if isinstance(node, Seq) and isinstance(node.item, Pair):
        pair = node.item
        if not isinstance(pair.first, (Prim, Str)):
            return "a pair keyed by a container, which is not a thing a dict can be keyed by"
        # A map's value may be a container of numbers or strings: written member-wise, a value's
        # block is one record round the whole column and then a count and items per pair.
        return _nested(pair.second)
    return _nested(node)


def _number(text: str) -> float:
    """One end of a packing range, which ROOT lets you write in units of pi."""
    for spelling, value in _PI:
        if spelling in text:
            return -value if "-" in text else value
    return float(text)


#: The bracket naming a counted array's counter, which begins its member's comment.
_COUNTER_FIRST = re.compile(r"^\[[^],]*\]\s*")


def _in_comment(title: str, beg: int) -> bool:
    """Is the bracket at ``beg`` the start of a comment's range, ``//[...]``?

    A bracket anywhere else in a title is an array's length rather than a
    packing recipe, and reading it as one would squeeze the wrong numbers. A
    counted array's comment has both, its counter's first: ``[n][0,10,12]``.
    """
    if not _COUNTER_FIRST.sub("", title[:beg]):
        return True
    slash = title.rfind("/", 0, beg)
    return slash >= 0 and slash + 2 == beg


def _range_parts(title: str) -> list[str]:
    """The comma-separated pieces of the range a title spells out, if any.

    An empty list means the title spells out no range at all - no brackets,
    or brackets that are an array's rather than a comment's.
    """
    beg, end = title.rfind("["), title.rfind("]")
    if beg < 0 or end < 0 or not _in_comment(title, beg):
        return []
    return [part.strip().lower() for part in title[beg + 1 : end].split(",")]


def _range_numbers(parts: list[str]) -> tuple[int, float, float] | None:
    """The bit count and the two ends a range's pieces spell, as numbers.

    ``None`` for pieces this reader cannot turn into numbers, or a bit count
    outside the widths ROOT will pack into.
    """
    try:
        nbits = int(parts[2]) if len(parts) == 3 else 32
        xmin, xmax = _number(parts[0]), _number(parts[1])
    except ValueError:
        return None
    if not 2 <= nbits <= 32:
        return None
    return nbits, xmin, xmax


def _range(title: str) -> tuple[float, float, float] | None:
    """``xmin``, ``xmax`` and the scale factor a title asks for.

    All zero means the title says nothing, which is itself a recipe: the
    default packing for the type. ``None`` means it says something this
    reader cannot make sense of, which is worth refusing over.
    """
    parts = _range_parts(title)
    if len(parts) <= 1:
        return 0.0, 0.0, 0.0  # no range, or a title like ``x[10]``: an array
    numbers = _range_numbers(parts) if len(parts) <= 3 else None
    if numbers is None:
        return None
    nbits, xmin, xmax = numbers
    if xmin >= xmax:
        # No range: the bit count is all there is, and ROOT keeps it in xmin.
        return (float(nbits) + 0.1 if nbits < 15 else 0.0), xmax, 0.0
    return xmin, xmax, float((1 << nbits) if nbits < 32 else 0xFFFFFFFF) / (xmax - xmin)


class _Steps:
    """A ``Double32_t`` squeezed into a range: whole steps across it, and the doubles they are.

    A member written that way is read by a struct and one division where the
    column it belongs to is read by NumPy, and a member is what a class of them
    - a vertex, three coordinates of one - holds a value apiece of.
    """

    __slots__ = ("factor", "xmin")

    def __init__(self, factor: float, xmin: float) -> None:
        self.factor, self.xmin = factor, xmin

    def one(self, buf: Buffer) -> float:
        """The one value written here, as the double the steps stand for."""
        return float(buf.scalar(_form("I")) / self.factor + self.xmin)

    def run(self, buf: Buffer, count: int) -> np.ndarray[Any, Any]:
        """``count`` of them, by the arithmetic the column does on the same bytes."""
        return np.array(buf.scalars(_form(f"{count}I"))) / self.factor + self.xmin

    def __call__(self, raw: bytes) -> np.ndarray[Any, Any]:
        return np.frombuffer(raw, ">u4") / self.factor + self.xmin


def _scaled(factor: float, xmin: float) -> Unpack:
    """Values written as a whole number of steps across a known range."""
    return _Steps(factor, xmin)


def _truncated(nbits: int) -> Unpack:
    """Values written as a float with its mantissa cut short."""
    mask = (1 << (nbits + 1)) - 1
    sign = 1 << (nbits + 1)

    def unpack(raw: bytes) -> np.ndarray[Any, Any]:
        packed = np.frombuffer(raw, _TRUNCATED)
        man = packed["man"].astype(np.uint32)
        bits = (packed["exp"].astype(np.uint32) << 23) | ((man & mask) << (23 - nbits))
        values = bits.view(np.float32).astype(np.float64)
        return np.where(man & sign, -values, values)

    return unpack


def _widened(raw: bytes) -> np.ndarray[Any, Any]:
    """A ``Double32_t`` with no recipe at all, which is a plain ``float``."""
    return numbers(raw, "float32").astype(np.float64)


def _packing(title: str, double32: bool) -> tuple[Prim, Unpack] | None:
    """How wide a packed float is on disk and how it comes back out.

    ``None`` means the title says something about the packing that this reader
    cannot turn into numbers, which is worth refusing over: the alternative is
    a column of plausible wrong values.
    """
    spec = _range(title)
    if spec is None:
        return None
    xmin, _xmax, factor = spec
    if factor:
        return Prim("float64", "d", 4), _scaled(factor, xmin)
    if int(xmin) == 0 and double32:
        return Prim("float64", "d", 4), _widened
    return Prim("float64", "d", 3), _truncated(int(xmin) or 12)


def _unreadable_range(title: str) -> Refused:
    return Refused(
        f"a packed float whose range is written {title!r}, which is not a "
        f"spelling this reader can turn into numbers"
    )


def _packed(leaf: LeafRecord) -> Column:
    """A ``Double32_t`` or ``Float16_t``, whose title says how it was squeezed."""
    found = _packing(leaf.title, leaf.classname == "TLeafD32")
    if found is None:
        return _unreadable_range(leaf.title)
    prim, unpack = found
    if leaf.count is not None:
        return Rows(prim, 0, False, unpack)
    return Flat(prim, leaf.length, unpack)


def member_name(leaf: LeafRecord) -> str:
    """The member a split leaf is, without the branches above it: ``fX`` of ``V0s.fParamN.fX`` -
    and without the ``[fN]`` ROOT leaves on the name of one counted under an object member."""
    return leaf.name.partition("[")[0].rpartition(".")[2]


def _packed_member(
    branch: BranchRecord, leaf: LeafRecord, source: Source, kind: int, counted: bool
) -> Column:
    """A packed float split out of a class, whose range the streamer holds.

    A branch of its own carries the recipe in the leaf's title; a member does
    not, because ROOT put it in the declaration's trailing comment instead.
    Without that comment there is no honest way to read the bytes, so a class
    the file does not describe is refused rather than read at a guess.
    """
    member = source.streamers().get(branch.classname, {}).get(member_name(leaf))
    if member is None:
        return Refused(
            f"a packed float member of {branch.classname or 'a class'} that this file's "
            f"streamer information does not describe, so the range it was squeezed into "
            f"is not knowable"
        )
    found = _packing(_range_text(member), PACKED[kind])
    if found is None:
        return _unreadable_range(member.title)
    prim, unpack = found
    if counted:
        return Rows(prim, 1, False, unpack)  # one marker byte, then the packed values
    if leaf.count is not None:
        return Rows(prim, 0, False, unpack)  # one per object of a split collection
    return Flat(prim, leaf.length, unpack)


# -- a whole object, written into the entry ---------------------------------


class _Unreadable(Exception):
    """Why a class cannot be read member by member, in words."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


#: How one member of a whole object reads: from the buffer, and from the
#: members read before it, which is where a counted one finds its count.
Step = Callable[[Buffer, "dict[str, Any]"], Any]
#: One member of every object in a member-wise container, read into each object's row.
Fill = Callable[[Buffer, "list[dict[str, Any]]"], None]

#: The columns a member-wise record is read by once its own head has named a layout, and
#: whether the choice fell back to the class in memory - the one layout whose reading can
#: leave the record out of step, which is what the warning that goes with it says.
Choice = Callable[[tuple[int, "int | None"]], tuple["list[tuple[str, Fill]] | None", bool]]


def _numbers(prim: Prim, unpack: Unpack | None, buf: Buffer, count: int) -> Any:
    """``count`` numbers of one type, packed or plain."""
    if unpack is not None:
        return unpack(buf.take(count * prim.itemsize))
    return buf.run(count, prim.typename)


#: The structs this reader reads with, by the format each was built from. A member of
#: a whole object is read by a struct that covers it - or a run of members by one that
#: covers the lot - and a class has the same members every time it is read, so the
#: structs are built once rather than once per object.
_FORMS: dict[str, struct.Struct] = {}


def _form(code: str) -> struct.Struct:
    """The struct ``code`` spells, built once however many members are read with it."""
    found = _FORMS.get(code)
    if found is None:
        found = _FORMS[code] = struct.Struct(">" + code)
    return found


class _Plain:
    """A member that is plain numbers, in the shape its declaration gives it.

    ``code`` is how the numbers are written, as a struct spells them, ``count``
    how many of them there are and ``dims`` the shape the declaration gives - a
    ``Float_t fVertex[3]`` is three values of one dimension, a ``Double_t m[4][4]``
    sixteen of two. Keeping these apart from the other steps is what lets a run of
    them be read by one ``unpack``: a class of numbers writes its numbers one after
    another with nothing in between, and reading them one at a time through a call
    each is most of what reading such a class costs.

    ``shaped`` says the member is a declaration of fixed size rather than one number,
    which is what keeps ``Float_t v[1]`` an array of one value: a run of single numbers
    hands back bare values, and a declaration of one value read in a run would lose the
    shape a formula indexes and the one that makes a ``char[1]`` a string.
    """

    __slots__ = ("code", "typename", "count", "dims", "shaped")

    def __init__(
        self, code: str, typename: str, count: int, dims: tuple[int, ...], shaped: bool = False
    ) -> None:
        self.code, self.typename, self.count, self.dims = code, typename, count, dims
        self.shaped = shaped

    def __call__(self, buf: Buffer, _row: dict[str, Any]) -> Any:
        if not self.shaped:
            return buf.scalar(_form(self.code))  # one number, as a count or an index
        return _shaped_values(buf.run(self.count, self.typename), self.dims)


def _bool_one(buf: Buffer, _row: dict[str, Any]) -> Any:
    """A ``Bool_t``, which comes back as ``True`` or ``False`` rather than as 1 or 0."""
    return buf.bool()


def _one(prim: Prim, unpack: Unpack | None) -> Step:
    """A single number, which comes back as a number rather than a run of one."""
    # A struct gives a Python number rather than a NumPy scalar of one, which is
    # what a member such as ``fNbins`` is: a count to be used as a count.
    if isinstance(unpack, _Steps):
        return lambda buf, _row: unpack.one(buf)
    if unpack is not None:
        return lambda buf, _row: _numbers(prim, unpack, buf, 1)[0].item()
    if prim.typename == "bool":
        return _bool_one
    return _Plain(prim.typecode, prim.typename, 1, ())


def _run(member: Member, prim: Prim, unpack: Unpack | None) -> Step:
    """A fixed-size array, ``x[10]``, in the shape its declaration gives it.

    ``m[4][4]`` is one array of two dimensions and ``m[16]`` is one of one: the
    values are the same 16, and a formula indexes them by the shape, so
    ``m[1][2]`` is a cell of the first and a value of the second.
    """
    length, dims = member.length, member.dims
    if isinstance(unpack, _Steps):
        return lambda buf, _row: _shaped_values(unpack.run(buf, length), dims)
    if unpack is None:
        return _Plain(prim.typecode, prim.typename, length, dims, shaped=True)

    def step(buf: Buffer, _row: dict[str, Any]) -> Any:
        return _shaped_values(_numbers(prim, unpack, buf, length), dims)

    return step


def _shaped_values(values: np.ndarray[Any, Any], dims: tuple[int, ...]) -> Any:
    """An array of a fixed-size member in the shape its declaration gives it."""
    return values.reshape(dims) if dims else values


def _shaped_run(run: list[tuple[str, _Plain]]) -> Step:
    """A run of plain members, read by the one struct that covers all of them.

    A single number is nearly every member of a class of numbers, so when every
    member of the run is one the numbers go under their names by ``zip`` and
    ``dict.update`` and no per-member call is made at all; a fixed array in the run
    is cut out of the same values and given the shape its declaration gives it.
    """
    form = _form("".join(f"{field.count}{field.code}" for _l, field in run))
    labels = tuple(label for label, _field in run)
    if all(field.count == 1 for _l, field in run):
        return lambda buf, row: row.update(zip(labels, buf.scalars(form), strict=True))
    shapes = tuple((field.typename, field.count, field.dims) for _l, field in run)

    def read(buf: Buffer, row: dict[str, Any]) -> None:
        values = buf.scalars(form)
        at = 0
        for label, (typename, count, dims) in zip(labels, shapes, strict=True):
            if count == 1:
                row[label], at = values[at], at + 1
                continue
            found = np.array(values[at : at + count], dtype=typename)
            row[label] = found.reshape(dims) if dims else found
            at += count

    return read


def flat_reader(
    name: str, source: Source
) -> tuple[Callable[[Buffer], tuple[Any, ...]], tuple[str, ...]] | None:
    """How an object of ``name`` reads as one struct: the reader giving every member's value
    in the order their names are - or ``None`` for a class that is more than a run of plain
    numbers, which the members' own steps read.

    A class of nine numbers read by a bulk loop of ten million records built a dictionary of
    them per record; a record that is one struct hands back the values themselves.
    """
    try:
        steps = _steps(name, source)
    except _Unreadable:
        return None
    form = _flat_form(steps)
    if form is None:
        return None
    return _streamed_flat(form), tuple(label for label, _step in steps)


def _flat_form(steps: list[tuple[str, Step]]) -> struct.Struct | None:
    """The one struct that reads every member of a class, or ``None`` for a class a member of
    which is not one number: a fixed array of them is a row, an object or a string a step."""
    fields = [step for _label, step in steps]
    if not fields or not all(_a_member_number(field) for field in fields):
        return None
    return _form("".join(cast(_Plain, field).code for field in fields))


def _a_member_number(step: Any) -> bool:
    """Is this member one plain number, the kind a struct reads beside its neighbours?"""
    return type(step) is _Plain and step.count == 1 and not step.shaped


def _streamed_flat(form: struct.Struct) -> Callable[[Buffer], tuple[Any, ...]]:
    """A class that streamed itself, read as the one struct over its members."""

    def value(buf: Buffer) -> tuple[Any, ...]:
        version, end = buf.header()
        if version == 0 and end is not None and end - buf.pos >= 4:
            buf.u32()  # a foreign class carries its checksum where a version would go
        values = buf.scalars(form)
        buf.resume(end)
        return values

    return value


def _plan(steps: list[tuple[str, Step]]) -> list[Step]:
    """The members of a class as the fewest reads that read them in the order they come.

    Consecutive plain numbers are gathered into one struct, which is what makes
    reading a ``Track`` - fourteen ``Float_t`` one after another - one read rather
    than fourteen; everything else keeps its own step, and the order of the reads,
    which is the order of the bytes, is unchanged.
    """
    plan: list[Step] = []
    run: list[tuple[str, _Plain]] = []
    for label, step in steps:
        if type(step) is _Plain and _gathered(step):
            run.append((label, step))
            continue
        _flush(plan, run)
        run = []
        plan.append(_named_step(label, step))
    _flush(plan, run)
    return plan


def _gathered(step: _Plain) -> bool:
    """Can this member's numbers be read by the struct that covers it and the ones by it?

    A single number can, and so can a fixed array of several - the run gives each
    member back under its own name in the shape it was declared with. An array of
    exactly one value keeps a read of its own: a run hands a one-value member back as
    the bare number it read, and ``Float_t v[1]`` is an array of one value to every
    name that reads it, as it is in the file.
    """
    return step.count > 1 or not step.shaped


def _flush(plan: list[Step], run: list[tuple[str, _Plain]]) -> None:
    """Add the plain numbers gathered so far to the plan, as one read or as their own."""
    if len(run) > 1:
        plan.append(_shaped_run(run))
        run.clear()
    elif run:
        label, step = run.pop()
        plan.append(_named_step(label, step))


def _named_step(label: str, step: Step) -> Step:
    """One member read by its own step, put under its own name."""

    def read(buf: Buffer, row: dict[str, Any]) -> None:
        row[label] = step(buf, row)

    return read


def _pointer(prim: Prim, unpack: Unpack | None, count: tuple[str, ...]) -> Step:
    """A counted array, ``x[n]``, behind the marker byte that says it is there.

    ``count`` is where in the entry read so far the length is, which is a
    member of the same class or one of a base it inherits - ``TArrayD`` holds
    as many values as the ``fN`` its ``TArray`` base declares. A marker of
    zero is a pointer that was null when it was written, and nothing follows
    it, whatever the count says.
    """

    def step(buf: Buffer, row: dict[str, Any]) -> Any:
        if not buf.u8():
            return _numbers(prim, unpack, buf, 0)
        return _numbers(prim, unpack, buf, int(_counted(row, count)))

    return step


def _counted(row: dict[str, Any], where: tuple[str, ...]) -> Any:
    """The count a member was said to hold, found where in the row it was read."""
    found: Any = row
    for key in where:
        found = found[key]
    return found


class _Described(dict[str, Any]):
    """The classes this file describes, each made into a reader when first met.

    An object written with its class name in front of it may be of any class at
    all, and a file describes hundreds; building a reader for every one of them
    to read a histogram would cost more than the histogram does. A class this
    file does not describe, or one this reader cannot walk, is left out, and
    then the stream steps over it by the length written in front of it and it
    comes back as the name of its class rather than as a wrong shape.
    """

    def __init__(self, source: Source, seen: tuple[str, ...]) -> None:
        super().__init__()
        self.source, self.seen = source, seen

    def get(self, name: str, default: Any = None) -> Any:
        if name not in self:
            try:
                self[name] = _shown(name, _embedded(name, self.source, self.seen))
            except _Unreadable:
                self[name] = default
        return self[name]


def described(source: Source) -> dict[str, Any]:
    """The classes ``source`` describes, for reading an object that names its own."""
    return _Described(source, ())


def _shown(name: str, read: Callable[[Buffer], Any]) -> Callable[[Buffer], Any]:
    """The face a class shows when it stands on its own.

    A graph or a histogram met inside another object - in a list a
    ``TMultiGraph`` keeps, say - comes back as the same class it would be as a
    key of the file. Only an object that names its own class is dressed up
    like this: a base written into a derived object stays a plain ``dict``,
    because the members of the derived class count on reaching into it.
    """
    from .kinds import _known, dress

    if _known(name):
        return lambda buf: dress(name, read(buf))
    return read


def _embedded(name: str, source: Source, seen: tuple[str, ...]) -> Callable[[Buffer], Any]:
    """A whole object written where it stands, rather than pointed at.

    Nearly every class is written out by the file's streamer information, and
    walking the members it declares is the whole of it. A collection is the
    exception: it streams itself, and what it holds is objects that each say
    which class they are.

    What a list holds is pointed at, read only when it is met, so a class
    may hold a list of its own kind - a pad the pads inside it - and the
    reading still ends where the bytes do.
    """
    if name in LISTS:
        classes = _Described(source, ())
        return lambda buf: buf.tlist(classes)
    if name in OBJECT_ARRAYS:
        held = _Described(source, seen)
        return lambda buf: buf.objarray(held)
    if name in CLONES:
        pool = _Described(source, seen)
        return lambda buf: buf.clones(pool, columns=lambda held: _fields(held, source, seen))
    if name in ARRAYS:
        prim = ARRAYS[name]
        return lambda buf: _numbers(prim, None, buf, buf.i32())
    by_hand = _by_hand(name, source, seen)
    if by_hand is not None:
        return by_hand
    return _streamed(_members(name, source, seen))


def _chain_element(buf: Buffer) -> dict[str, Any]:
    """A chain element is a TNamed followed by its entry count, packet layout and status."""
    _version, end = buf.header()
    name, title = buf.named()
    row = {
        "fName": name,
        "fTitle": title,
        "fEntries": buf.i64(),
        "fNPackets": buf.i32(),
        "fPacketSize": buf.i32(),
        "fStatus": buf.i32(),
    }
    buf.resume(end)
    return row


def _by_hand(name: str, source: Source, seen: tuple[str, ...]) -> Callable[[Buffer], Any] | None:
    """How a class that streams itself by hand reads, or ``None`` for any other.

    ROOT writes no description of such a class - a ``TCanvas``, the
    ``TQObject`` under every pad, and a ``TASImage`` are the ones this
    reader knows - so its reader is written out in :mod:`.canvas.streamer`
    or :mod:`.image`, and handed a way to read the described classes it is
    made of.
    """
    from .image import IMAGES
    from .known import KNOWN, STREAMS_ITSELF

    if name == "TChainElement":
        return _chain_element
    streamed = lookup("canvas.streamer", name)
    if streamed is None:
        streamed = lookup_loaded("canvas.streamer.custom")
    make: Callable[[Any], Callable[[Buffer], Any]] | None = (
        None if streamed is None else streamed(name)
    ) or IMAGES.get(name)
    if make is None and (source.streamers().get(name) is None or name in STREAMS_ITSELF):
        make = KNOWN.get(name)  # the file's own description comes first, but for TObject
    if make is None:
        return None
    return make(lambda held: _streamed(_members(held, source, (*seen, name))))


def _description(source: Source, name: str) -> dict[str, Member] | None:
    """How a class is laid out: as the file describes it, or - for a HistFactory class, which
    ROOT leaves undescribed when it streams it member-wise inside a vector - as ROOT 6.40's
    dictionary does, which is the only account of it there is."""
    found = source.streamers().get(name)
    if found is None and name:
        from .wdeclared import class_name, parse_type

        canonical = class_name(parse_type(name))
        if canonical != name:
            found = source.streamers().get(canonical)
    if found is None:
        described = lookup("io.layouts", name)
        found = None if described is None else described().get(name)
    return found


def _fields(name: str, source: Source, seen: tuple[str, ...]) -> list[tuple[str, Fill]] | None:
    """The members of one class in order, each read for every object at once, or ``None`` for
    a class that has no such list - because it streams itself, or because the file does not
    describe it - which is the sign that field-by-field data cannot be read.
    """
    if name in SELF_STREAMING:
        return None
    try:
        steps = _steps(name, source, seen)
    except _Unreadable:
        return None
    return _flattened(steps, list((_description(source, name) or {}).values()), source, seen)


def _flattened(
    steps: list[tuple[str, Step]], members: list[Member], source: Source, seen: tuple[str, ...]
) -> list[tuple[str, Fill]] | None:
    """A class's fields with each base class's own fields in its place, as field-by-field
    data lays them out: ``TStreamerInfo::WriteBufferClones`` writes a base's members each
    for every object, not a base for each object."""
    found: list[tuple[str, Fill]] = []
    for (label, step), member in zip(steps, members, strict=True):
        if member.stype != 0 or member.typename != "BASE":
            found.append((label, _column(label, member, step, source, seen)))
            continue
        inner = _fields(member.name, source, seen)
        if inner is None:
            return None
        found += [(label, _into_column(label, one)) for _sub, one in inner]
    return found


def _folded(
    fill: Fill, label: str, fold: Callable[[np.ndarray[Any, Any]], np.ndarray[Any, Any]]
) -> Fill:
    """``fill`` with the words it read for ``label`` given what ROOT's reader makes of them.

    A container written a member at a time is read straight into objects ROOT has already
    made, so what its ``TObject`` base holds is not the file's word: the reader sets
    ``kIsOnHeap|kNotDeleted`` on the bits and folds the reading process's byte into the
    identifier (:data:`FOLDED`). The fold is the one the split branch's column gets, taken
    over the values the fill brought rather than one at a time - an identifier and a word of
    bits are four bytes each, whatever the class (``UInt_t``), so they make one array.
    """

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        fill(buf, rows)
        if not rows:
            return
        values = fold(np.asarray([row[label] for row in rows], dtype=np.uint32))
        for row, value in zip(rows, values, strict=True):
            row[label] = value

    return column


def _base_flattened(member: Member) -> bool:
    """Is this member a base that ROOT writes as bare members, rather than as a record of its own?

    ROOT gives a base a record of its own per object when its class has a compiled
    ``Streamer`` of ROOT's - a ``TAttLine``, whose version and three shorts stand in a
    record inside ``vector<TLine>`` - and only lays its members among the rest when the
    class is one that nothing but a streamer info describes: a HistFactory class, which ROOT
    writes at version 0 with a checksum, or a class the program declares. The classes with
    a compiled ``Streamer`` of ROOT's are the ones this library carries a layout for
    (:data:`~.winfo.INFOS`), which is the set the writer gives a record to as well
    (:meth:`~.wdobjects._Writer.column` follows its catalogue, which holds the program's
    classes and no class of ``INFOS``), so reading one of the two ways cannot disagree with
    the bytes a file written here holds. A base with no layout here that streams itself has
    no members to flatten, and :func:`_member_columns` refuses the container rather than
    reading it either way.
    """
    return member.stype == 0 and member.typename == "BASE" and member.name not in INFOS


def _columns(name: str, source: Source, seen: tuple[str, ...]) -> list[tuple[str, Fill]] | None:
    """The members of one class as columns - one member of every object in a container
    written member-wise - or ``None`` for a class that has no such list, because it streams
    itself or the file does not describe it.

    ROOT streams such a container a member at a time: a base class's members among the
    rest, every object's ``std::string`` member inside one record, a member that is a
    container of a class under one header and then each object's count and items, a
    map likewise, and every other kind of member for each object in turn.

    A base that only a streamer info describes is flattened into these columns; a base of
    one of ROOT's own classes, which has a compiled ``Streamer``, is not - ROOT gives it a
    record of its own per object, version and all, exactly as it writes an object held by
    value (see :func:`_base_flattened`). The oracle's ``vector<TLine>`` holds
    ``4000 0008 0002 0001 0001 0001`` for ``TAttLine`` and ``4000 0002 0000`` for
    ``TAttBBox2D`` where a flattened ``TLine`` would hold the three shorts and nothing else.
    """
    if name in SELF_STREAMING:
        return None
    try:
        steps = _steps(name, source, seen)
    except _Unreadable:
        return None
    found: list[tuple[str, Fill]] = []
    members = (_description(source, name) or {}).values()
    for (label, step), member in zip(steps, members, strict=True):
        columns = _member_columns(name, label, step, member, source, seen)
        if columns is None:
            return None
        found += columns
    return found


def _member_columns(
    owner: str,
    label: str,
    step: Step,
    member: Member,
    source: Source,
    seen: tuple[str, ...],
) -> list[tuple[str, Fill]] | None:
    """One member's columns - its own, or a flattened base's several - or ``None`` for a base
    whose own class has nothing to read one member at a time: one that streams itself, or one
    the file does not describe. That leaves the whole container unreadable field by field,
    which is what the class's own fields would be too.

    The two words of a ``TObject`` base that a file does not hold as the object does - the
    identifier and the bits - are folded as they are read, see :data:`FOLDED`.
    """
    if member.stype == 0:
        inner = _columns(member.name, source, seen)
        if inner is None:
            return None
        if _base_flattened(member):
            return [(label, _into_column(label, column)) for _sub, column in inner]
    fold = FOLDED.get(member.name) if owner == "TObject" else None
    return [(label, _column(label, member, step, source, seen, fold))]


def _column(
    label: str,
    member: Member,
    step: Step,
    source: Source,
    seen: tuple[str, ...],
    fold: Callable[[np.ndarray[Any, Any]], np.ndarray[Any, Any]] | None = None,
) -> Fill:
    """One member's column, by what the member is, with ``fold`` applied to what it read when
    the word the file holds is not the word the object has."""
    node = parse(member.typename)
    spelled = _spelled_column(label, node)
    if spelled is not None:
        return spelled
    held = _class_held(member.typename) if node is None else None
    if held is not None and not held[1] and _columns(held[0], source, seen) is not None:
        # A container of a class the file describes member by member, one record for every
        # object's. One whose class streams itself - a ``vector<TH1F>`` a map's value is -
        # has no columns to read that way, and each object's member is the whole container
        # its own branch would hold, which is the step below reads.
        return _container_column(label, held[0], source, seen)
    fill = _each_row(label, step)
    return fill if fold is None else _folded(fill, label, fold)


def _spelled_column(label: str, node: Any) -> Fill | None:
    """The column of a string or a container whose type says all of what it holds, or ``None``."""
    if isinstance(node, Str) and node.record:
        return _string_column(label)
    if isinstance(node, Mapping):
        return _map_column(label, node)
    if isinstance(node, Seq) and not isinstance(node.item, Pair):
        return _values_column(label, node)
    return None


def _each_row(label: str, step: Step) -> Fill:
    """A member every object has in turn, each read the way one object's is.

    A member that is one number is read for every object in one go: the objects' numbers
    follow one another with nothing between them, so one struct covers them all - a
    collection of six hundred objects of fourteen numbers was eight thousand reads of one
    number, and is fourteen reads of six hundred.
    """
    if type(step) is _Plain and not step.shaped:
        code = step.code  # narrowed to _Plain by the test above

        def run(buf: Buffer, rows: list[dict[str, Any]]) -> None:
            if not rows:
                return
            values = buf.scalars(_form(f"{len(rows)}{code}"))
            for row, value in zip(rows, values, strict=True):
                row[label] = value

        return run

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            row[label] = step(buf, row)

    return column


def _into_column(label: str, inner: Fill) -> Fill:
    """A base class's column, read into the base's own dictionary in each object's."""

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        inner(buf, [row.setdefault(label, {}) for row in rows])

    return column


def _string_column(label: str) -> Fill:
    """Every object's ``std::string`` member, inside one record - none for no objects."""

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        if rows:
            buf.header()
            for row in rows:
                row[label] = buf.string()

    return column


def _values_column(label: str, node: Seq) -> Fill:
    """Every object's container of numbers, strings or containers of them, inside one record:
    each one's count and what it holds."""

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        if rows:
            _version, end = buf.header()
            for row in rows:
                row[label] = _items(node.item, buf, buf.u32())
            _ended(buf, end, f"the containers of {len(rows)} objects")

    return column


def _map_column(label: str, node: Mapping) -> Fill:
    """Every object's map, under one header: each one's count, its keys and its values."""

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        _version, end = buf.header()
        _versioned(buf)
        for row in rows:
            count = buf.u32()
            keys = _block(node.key, buf, count)
            row[label] = dict(zip(keys, _block(node.value, buf, count), strict=True))
        _ended(buf, end, f"the maps of {len(rows)} objects")

    return column


def _container_column(label: str, held: str, source: Source, seen: tuple[str, ...]) -> Fill:
    """Every object's container of ``held``, under one header: each one's count and items,
    themselves a member at a time."""
    columns = _columns(held, source, seen)

    def column(buf: Buffer, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        if columns is None:
            raise UnsupportedFeatureError(
                f"a container of {held} inside a container written field by field, which "
                f"this file's streamer information does not describe well enough to read"
            )
        _version, end = buf.header()
        _versioned(buf)
        for row in rows:
            row[label] = _group(buf, columns)
        _ended(buf, end, f"the containers of {held} of {len(rows)} objects")

    return column


def _class_held(typename: str) -> tuple[str, bool] | None:
    """The class a container holds one of, and whether it holds it by pointer.

    ``None`` for anything else, including a container of a container: what a
    ``vector<vector<TObject>>`` looks like on the wire is not something any
    file this reader has met has ever written.
    """
    head, angle, rest = typename.replace("std::", "").strip().partition("<")
    if not angle or not rest.endswith(">") or head not in SEQUENCES:
        return None
    inside = rest[:-1].strip()
    if "<" in inside or not inside:
        return None
    return inside.rstrip("*").strip(), inside.endswith("*")


def _versioned(buf: Buffer) -> tuple[int, int | None]:
    """The version of the class a member-wise container holds, written once for the lot of
    them - or a checksum of it, for a class that carries no version.

    Which of the two a record's head carries is what picks the layout its items are read
    by: a checksum names the very layout the file recorded, where a plain version names
    the class and leaves the layout to the class in memory
    (:func:`_member_wise_choice`).
    """
    version = buf.i16()
    return (version, buf.u32()) if version <= 0 else (version, None)


def _group(buf: Buffer, columns: list[tuple[str, Fill]]) -> list[dict[str, Any]]:
    """One holder's objects, member-wise: how many, then each column over them all."""
    rows: list[dict[str, Any]] = [{} for _ in range(buf.i32())]
    for _label, column in columns:
        column(buf, rows)
    return rows


def _byte_count(typename: str, source: Source) -> Callable[[Buffer, int, int | None], None]:
    """``TBufferFile::CheckByteCount`` for a collection written member by member.

    ROOT reads such a collection by the class *in memory* - straight into objects it has
    already made - so a base class that has gained a member since the file was written takes
    more bytes than the file's record holds. That is the one thing ROOT takes in its stride:
    it says how many bytes it read against how many the record held, says the class's
    streamer is out of step with the file, and carries on at the end the record named, which
    is why the objects after it still read. A record read by a layout that describes
    somebody else's bytes is still refused (see :func:`_ended`).
    """
    filename = getattr(source, "name", "")

    def report(buf: Buffer, start: int, end: int | None) -> None:
        over = buf.check_count(start + BYTE_COUNT, end)
        if over is None or over[0] < over[1]:
            _ended(buf, end, f"a container of {typename}")
            return
        sys.stdout.write(
            f"Error in <TBufferFile::CheckByteCount>: object of class {typename} read too "
            f"many bytes: {over[0]} instead of {over[1]}\n"
        )
        sys.stdout.write(
            f"Warning in <TBufferFile::CheckByteCount>: {typename}::Streamer() not in sync "
            f"with data on file {filename}, fix Streamer()\n"
        )
        buf.resume(end)

    return report


def _field_by_field(
    buf: Buffer,
    start: int,
    end: int | None,
    columns: list[tuple[str, Fill]],
    counted: Callable[[Buffer, int, int | None], None] | None = None,
    choose: Choice | None = None,
    warning: Callable[[], None] | None = None,
) -> list[dict[str, Any]]:
    """A container written a member at a time rather than an object at a time.

    Every object's first member comes first, then every object's second, and
    so on, with the version of the class written once at the front instead of
    in front of each object. Reading it back is the same steps in the same
    order, only turned inside out.

    The record says how long it is, so a shape read wrongly lands somewhere
    other than the end of it; that is checked here rather than trusted, since
    a plausible misreading of somebody's data is worse than a refusal.

    ``choose``, where a record's own head picks the columns, says with its
    second answer whether the choice fell back to the class in memory - the
    one layout whose reading can leave the record out of step, which is what
    the warning says as ROOT says it.
    """
    head = _versioned(buf)
    if choose is None:
        if warning is not None:
            warning()  # nothing picks by the head: the caller's columns are the ones, and its
            # warning with them
    else:
        picked, by_memory = choose(head)
        if by_memory and warning is not None:
            warning()
        assert picked is not None  # a class with no columns was refused before the record
        columns = picked
    rows = _group(buf, columns)
    if counted is None:
        _ended(buf, end, f"a container of {len(rows)}")
    else:
        counted(buf, start, end)
    return rows


def _ended(buf: Buffer, end: int | None, what: str) -> None:
    """That a member-wise record of ``what`` ended where it said it would: a shape read
    wrongly lands somewhere else, which is refused rather than trusted."""
    if end is not None and buf.pos != end:
        raise FormatError(
            f"{what} written field by field ended {abs(end - buf.pos)} bytes from where it "
            f"said it would, so what was read out of it cannot be trusted"
        )


def _objects(
    one: Callable[[Buffer], Any],
    columns: list[tuple[str, Fill]] | None = None,
    member_wise: tuple[Callable[[], None], Callable[[Buffer, int, int | None], None]] | None = None,
    choose: Choice | None = None,
) -> Callable[[Buffer], list[Any]]:
    """A container of whole objects, each written the way its own class is.

    ``member_wise`` is what ROOT says while reading a collection written a member at a time:
    the warning that the class in memory differs from the file's, said once before the items
    are read, and the byte count it checks afterwards. ``choose``, where the record's own
    head carries the checksum of the layout that wrote it, is what picks the columns - the
    choice falls back to the class in memory, and the warning goes with that fallback alone.
    """

    def read(buf: Buffer) -> list[Any]:
        start = buf.pos
        version, end = buf.header()
        if not version & MEMBER_WISE:
            return [one(buf) for _ in range(buf.u32())]
        if columns is None:
            raise UnsupportedFeatureError(
                "this container was written field by field, which happens for a "
                "container of pointers and is not a shape this reader decodes"
            )
        if member_wise is None:
            return list(_field_by_field(buf, start, end, columns))
        warning, counted = member_wise
        return list(_field_by_field(buf, start, end, columns, counted, choose, warning))

    return read


def _plainly(read: Callable[[Buffer], Any]) -> Step:
    """A member that reads the same whatever came before it."""
    return lambda buf, _row: read(buf)


def _streamed(read: Callable[[Buffer], Any]) -> Callable[[Buffer], Any]:
    """A class that streamed itself, and so carries a record of its own."""

    def value(buf: Buffer) -> Any:
        version, end = buf.header()
        if version == 0 and end is not None and end - buf.pos >= 4:
            buf.u32()  # a foreign class carries its checksum where a version would go
        row = read(buf)
        buf.resume(end)
        return row

    return value


def _named(name: str, read: Callable[[Buffer], Any]) -> Callable[[Buffer], Any]:
    """An entry that says which class it holds before holding it.

    The name is written the way C would have written it: how long it is, and
    then the characters and the NUL that ended them. A branch that says one
    class and holds another is a branch of several classes, which is a thing
    ROOT allows and this reader stops at rather than reading as the wrong one.
    """

    def value(buf: Buffer) -> Any:
        buf.u8()  # how long the name is, which its NUL says as well
        written = buf.cstring()
        if written != name:
            raise FormatError(
                f"an entry of a branch of {name} says it holds {written!r} instead, "
                f"and a branch of more than one class is not one this reader follows"
            )
        return read(buf)

    return value


def _datime(buf: Buffer) -> datetime.datetime:
    """A ``TDatime``, which streams itself as one packed word and no record.

    It is the one class in ROOT's own kit small enough to have skipped the
    version header, so nothing about the layout can be worked out from the
    file: this is what it has always been.
    """
    return as_datetime(buf.u32())


def _bookkeeping(buf: Buffer) -> dict[str, Any]:
    """A ``TObject`` base: the identifier and bits every ROOT object carries - and, for one a
    ``TRef`` may point at, ``pidf``: which of the file's ``ProcessID`` records numbered it."""
    unique, bits, process = buf.referenced()
    found: dict[str, Any] = {"fUniqueID": unique, "fBits": bits}
    if process is not None:
        found["pidf"] = process
    return found


def _titled(buf: Buffer) -> dict[str, Any]:
    """A ``TNamed`` base: the name and title, which every ROOT object can have.

    The bits of the ``TObject`` under it come too: a few classes keep their
    own settings in them, and a ``TEfficiency`` keeps how it was filled there.
    """
    _version, end = buf.header()
    found = _bookkeeping(buf)
    name, title = buf.string(), buf.string()
    buf.resume(end)
    return {"fName": name, "fTitle": title, **found}


def _reader(node: Any) -> Callable[[Buffer], Any]:
    """How a string or a container written inside an entry reads back."""
    if isinstance(node, Str):
        return _member_string if node.record else _string
    reason = _unusable(node)
    if reason:
        raise _Unreadable(reason)
    if isinstance(node, Mapping):
        return _mapping(node)
    assert isinstance(node, Seq)
    return _sequence(node.item)


#: The bases ROOT's own kit gives a class, which stream themselves in a shape
#: that is always the same, keyed by the streamer type that declares them.
_KIT_BASES: dict[int, Callable[[Buffer], dict[str, Any]]] = {
    TOBJECT: _bookkeeping,
    TNAMED: _titled,
}


def _range_text(member: Member) -> str:
    """The comment a packed member's range is in, or nothing where it packs nothing.

    A counted array whose element does not say it has a range is plain floats, whatever its
    comment says, and ROOT reads it so: this kit's own writer once left such arrays. It left
    fixed arrays without that word too, but those it did pack."""
    return member.title if member.ranged or not member.count else ""


def _member_prim(member: Member, kind: int) -> tuple[Prim, Unpack | None]:
    """How wide one of a numeric member's values is, and how it decodes.

    A plain number needs nothing but its width; a packed float needs the
    recipe its declaration's comment gives, and a comment this reader cannot
    read is a refusal of the whole class rather than a column of guesses.
    """
    prim = BASIC.get(kind)
    if prim is not None:
        return prim, None
    found = _packing(_range_text(member), PACKED[kind])
    if found is None:
        raise _Unreadable(
            f"{member.name!r}, a packed float whose range is written "
            f"{member.title!r}, which is not a spelling this reader can "
            f"turn into numbers"
        )
    return found


def _shaped(
    member: Member,
    base: int,
    prim: Prim,
    unpack: Unpack | None,
    before: dict[str, tuple[str, ...]],
) -> Step:
    """A numeric member in the shape it was declared in: one, fixed, or counted.

    A counted array finds its length in a member read before it, so one that
    names a count the class declares later is refused: there would be nothing
    yet to count by.
    """
    if base == OFFSET_P:
        where = before.get(member.count)
        if where is None:
            raise _Unreadable(
                f"{member.name!r}, which says it holds as many values as "
                f"{member.count or 'a member with no name'} but is written "
                f"before it"
            )
        return _pointer(prim, unpack, where)
    if base == OFFSET_L:
        return _run(member, prim, unpack)
    return _one(prim, unpack)


def _numeric_step(member: Member, before: dict[str, tuple[str, ...]]) -> Step | None:
    """How a member of numbers reads, or ``None`` for a member that is not one."""
    for base in (0, OFFSET_L, OFFSET_P):
        kind = member.stype - base
        if kind in BASIC or kind in PACKED:
            prim, unpack = _member_prim(member, kind)
            return _shaped(member, base, prim, unpack, before)
    return None


def _kit_step(member: Member) -> Step | None:
    """A member the kit reads by hand: a ``TDatime``, or a ``TObject`` or ``TNamed`` base."""
    if member.typename == "TDatime":
        return _plainly(_datime)  # a class of its own that writes no record
    if member.typename == "BASE" and member.name == "TObject" and member.stype < 0:
        # IgnoreTObjectStreamer: the class was written without its TObject, which the
        # file says by giving that base no type at all.
        return _plainly(lambda buf: {})
    if member.stype in _KIT_BASES:
        return _plainly(_KIT_BASES[member.stype])
    if member.stype - OFFSET_L in _KIT_BASES:
        return _plainly(_recorded(member.length, _KIT_BASES[member.stype - OFFSET_L]))
    return None


#: ``//EXEC:`` in the comment of a ``TRef`` member: the action that finds what it names.
ACTION = re.compile(r"EXEC:(\S+)")
#: The class whose objects ROOT changes as it reads them: it clears a histogram's
#: ``kMustCleanup``, which says the histogram is in a directory.
HISTOGRAM = "TH1"


def _remarked(name: str, comment: str, read: Callable[[Buffer], Any]) -> Callable[[Buffer], Any]:
    """How an object of the class ``name`` reads, told to the buffer by name when ROOT would
    leave another in memory than the one the bytes say: a histogram, and a reference whose
    member's ``comment`` names an action, which are :meth:`Buffer.noted` as ``TH1`` and as
    ``EXEC:`` and the action."""
    what = remark(name, comment)
    return read if what is None else lambda buf: buf.noted(what, read)


def remark(name: str, comment: str) -> str | None:
    """What an object of the class ``name`` is noted as, or ``None`` for nearly every one."""
    action = ACTION.search(comment) if name == "TRef" else None
    return HISTOGRAM if name == HISTOGRAM else None if action is None else action.group(0)


def _object_step(member: Member, source: Source, seen: tuple[str, ...]) -> Step | None:
    """How a member that is a whole object reads, or ``None`` if it is not one.

    That covers a base, an object held by value or by a pointer that is never
    null, a fixed-size array of objects, and a pointer that may point at any
    class at all - each of which the streamer type alone says.
    """
    kit = _kit_step(member)
    if kit is not None:
        return kit
    if member.stype - OFFSET_L in (61, 62):
        # A fixed-size array of a class, written one object after another.
        one = _embedded(member.typename, source, seen)
        return _plainly(lambda buf: [one(buf) for _ in range(member.length)])
    if member.stype in OBJECTS:
        # A base class is declared under its own name, with ``BASE`` for a type.
        inside = member.name if member.stype == 0 else member.typename
        return _plainly(_remarked(inside, member.title, _embedded(inside, source, seen)))
    if member.stype in OBJECTS_HELD:
        # A pointer the class promises is never null, so ROOT writes what it
        # points at where it stands, with no class name in front of it.
        return _plainly(_embedded(member.typename.rstrip("*"), source, seen))
    if member.stype in OBJECTS_POINTED:
        # What a pointer points at is read only when it is met, so a class
        # pointing at another of its own kind - a list of lists - is finite
        # as far as the bytes go, which is as far as a reader ever goes.
        classes = _Described(source, ())
        return _plainly(_pointers(classes, member.length))
    return None


def _pointers(classes: dict[str, Any], length: int) -> Callable[[Buffer], Any]:
    """The pointers one element of ``kObjectP`` stands for: ``TAxis *fVaxis[3]``.

    ROOT describes an array of pointers as that same pointer element with the N its array
    holds as its length and no array offset on its type - the length is the only sign of the
    array - and writes one pointer per element, a null one as the zero it is. Read as the
    single pointer such an element otherwise is, the array stops after its first element and
    every member after it is read from the wrong place.

    A lone pointer is described with a length of one - ROOT's maximum index, counted in
    elements - so only a length past one is the array the declaration gave an N to.
    """

    def read(buf: Buffer) -> Any:
        if length > 1:
            return [buf.any(classes) for _ in range(length)]
        return buf.any(classes)

    return read


#: The streamer type ROOT gives a member that points at a container: ``kSTLp``.
STL_POINTER = 71

#: The streamer type a file gives every container: ``kStreamer``.
STREAMER = 500

#: The streamer type of a container held by value: ``kSTL``.
STL = 300

#: The streamer type of an array of pointers to containers: ``kSTLp`` and the array offset,
#: which is what ``Event::fVectorTnamed`` - ``vector<TNamed> *f[6]`` - is described as.
STL_POINTERS = STL_POINTER + OFFSET_L

#: The streamer type of an array of containers: ``kSTL`` and the array offset, which is what
#: ``Event::fVectorD`` - ``vector<double> f[4]`` - is described as.
STL_ARRAY = STL + OFFSET_L


def _settled(member: Member) -> Member:
    """``member`` with the streamer type its container has in memory.

    A file says 500 of every container, whatever it is: that it is an array of them, or a
    pointer to one, is in the length and the type's star, which is where ROOT finds it as
    it reads the file's description.
    """
    if member.stype != STREAMER or not (member.length > 1 or member.typename.endswith("*")):
        return member
    if not _a_standard_container(member.typename.rstrip("* ")):
        return member
    plain = STL_POINTER if member.typename.endswith("*") else STL
    stype = plain + OFFSET_L if member.length > 1 else plain
    return Member(member.name, member.title, stype, member.typename, member.length,
                  dims=member.dims)  # fmt: skip


def _a_standard_container(name: str) -> bool:
    head, angle, _rest = name.replace("std::", "").strip().partition("<")
    return bool(angle) and (head in SEQUENCES or head in POINTER_MAPS)


def _held_container(member: Member) -> str:
    """The container a member holds: the one it names, or the one it points at.

    ``vector<TObject> *fVectorTobject`` - the bigevent roottest's ``Event`` - is described
    with ``kSTLp``, and ROOT writes the container where the pointer stands with nothing to
    say a pointer was there, so the member reads as a container held by value does. An array
    of pointers to containers, ``vector<TNamed> *f[6]``, is a different shape and keeps its
    type: it is read by :func:`_containers_held`, out of one record for the whole array.

    A class that *derives* from a container - ``Event``'s ``UShortVector``, a
    ``vector<UShort_t>`` - is described by one element per base, and ROOT puts the
    container in that element's name with no type name of its own beside it, which is
    the only place left for the type to be read from.
    """
    if member.stype == STL_POINTER and member.typename.endswith("*"):
        return member.typename.rstrip("*").strip()
    return member.typename or member.name


def _containers_held(
    member: Member, source: Source, seen: tuple[str, ...]
) -> Callable[[Buffer], list[Any]]:
    """The containers an array of them, or of pointers to them, holds -
    ``vector<TNamed> *f[6]``.

    ROOT writes the whole array into *one* record: the count and the items of each element
    in turn, with no record per element as a container of containers gets and no word saying
    how many pointers there are - the declaration gives the array's length, and a null
    pointer is written as the empty container it would have held. So the reading is the one
    a single container of that kind gets, once per element, with the header hoisted out of
    the elements and a check that the record ended where it said.
    """
    held = member.typename.rstrip("*").strip()
    length = member.length
    node = parse(held)
    if isinstance(node, (Prim, Str, Seq)):
        item = node.item if isinstance(node, Seq) else node
        return _array_of(_counted_items(item), length, held)
    if _pair_mapped(held):
        return _array_of_maps(held, length, source, seen)
    found = _class_held(held)
    if found is None:
        raise _Unreadable(
            f"{member.name!r}, an array of pointers to {held}, which is not a container of "
            f"the one class that would read inside an entry"
        )
    name, pointed = found
    if pointed:
        classes = _Described(source, seen)
        return _array_of(_pointed_objects(classes), length, held)
    columns = _columns(name, _read_by_memory(source, name), seen)
    if columns is None:
        raise _Unreadable(
            f"{member.name!r}, an array of pointers to containers of {name}, which streams "
            f"itself rather than being written a member at a time as such a container is"
        )
    return _array_of_members(columns, length, name, _held_whole(held, source, seen))


def _recorded(length: int, one: Callable[[Buffer], Any]) -> Callable[[Buffer], list[Any]]:
    """An array of ``TString``, ``TObject`` or ``TNamed``: its elements in one record.

    Unlike an array of any other class, ``TStreamerInfo::WriteBufferAux`` puts a version of
    its own and a byte count in front of all of them - ``TString f[2]`` holding ``one`` and
    ``two`` is ``4000000a 000a 036f6e65 0374776f`` - whatever the object is written in.
    """

    def read(buf: Buffer) -> list[Any]:
        _version, end = buf.header()
        found = [one(buf) for _ in range(length)]
        buf.resume(end)
        return found

    return read


def _counted_items(item: Any) -> Callable[[Buffer], Any]:
    """One container of numbers or strings written inside another's record: how many, then
    the items, with no record of its own."""

    def read(buf: Buffer) -> Any:
        return _items(item, buf, buf.u32())

    return read


def _pointed_objects(classes: dict[str, Any]) -> Callable[[Buffer], list[Any]]:
    """One container of pointers written inside another's record: how many, then each
    object where its pointer stands - a zero for a null one."""

    def read(buf: Buffer) -> list[Any]:
        return [buf.any(classes) for _ in range(buf.u32())]

    return read


def _array_of(
    one: Callable[[Buffer], Any], length: int, held: str
) -> Callable[[Buffer], list[Any]]:
    """One record holding ``length`` containers of ``held``, each of them ``one``."""

    def read(buf: Buffer) -> list[Any]:
        _version, end = buf.header()
        found = [one(buf) for _ in range(length)]
        _ended(buf, end, f"the {length} containers of {held}")
        return found

    return read


def _array_of_members(
    columns: list[tuple[str, Fill]], length: int, name: str, whole: Callable[[Buffer], list[Any]]
) -> Callable[[Buffer], list[Any]]:
    """One record holding ``length`` containers of ``name``, written a member at a time: the
    class's version once for the whole array, then each element's count and its objects'
    members as columns, which is how ROOT writes ``vector<TNamed> *f[6]`` - or, of a member
    marked ``//||``, each element's objects ``whole``."""

    def read(buf: Buffer) -> list[Any]:
        version, end = buf.header()
        if version & MEMBER_WISE:
            _versioned(buf)
            found = [_group(buf, columns) for _ in range(length)]
        else:
            found = [whole(buf) for _ in range(length)]
        _ended(buf, end, f"the {length} containers of {name}")
        return found

    return read


def _array_of_maps(
    held: str, length: int, source: Source, seen: tuple[str, ...]
) -> Callable[[Buffer], list[Any]]:
    """One record holding ``length`` maps, ``map<int,A> f[2]``: the pair's version once, then
    each map's count and its pairs as columns, or each map whole."""
    columns = _pair_columns(held, source, seen)
    whole = _held_whole(held, source, seen)

    def read(buf: Buffer) -> list[Any]:
        version, end = buf.header()
        if version & MEMBER_WISE:
            _versioned(buf)
            found = [_pairs_in_columns(buf, columns) for _ in range(length)]
        else:
            found = [whole(buf) for _ in range(length)]
        _ended(buf, end, f"the {length} maps of {held}")
        return found

    return read


def _parsed_step(member: Member, node: Any, named: str) -> Step:
    """How a member whose type name parses into a string or a container reads.

    A name that says one container is one container, unless the declaration gave it an
    array, and then the whole array stands in one record: ``vector<double> f[4]`` is four
    counts and their items in turn, and ``TString fNames[12]`` is twelve strings, each a
    length byte and its characters. A member that is
    no array at all is described with a length of one, ROOT's maximum index, or none.
    """
    if isinstance(node, Str) and member.length > 1:
        # ``TString fNames[12]``: ROOT describes an array of strings, ``std::string``'s too, as
        # the one string element with the array offset on its type, exactly as it describes
        # ``vector<double> f[4]``, and writes the twelve where the declaration said.
        return _plainly(_recorded(member.length, _string))
    if member.stype == STL_ARRAY and isinstance(node, Seq):
        # ``vector<double> f[4]``: the whole array in one record, each element's count
        # and items in turn - which is one reading per element and not one for the lot.
        return _plainly(_array_of(_counted_items(node.item), member.length, named))
    if isinstance(node, Seq) and isinstance(node.item, Pair) and not isinstance(node.item, Complex):
        return _plainly(_pair_run(node.item, _pair_mapped(named)))
    return _plainly(_reader(node))


def _array_of_objects(member: Member) -> bool:
    """Is ``member`` an array of containers of anything its name alone does not spell?"""
    return member.stype == STL_ARRAY and not isinstance(parse(member.typename), (Str, Seq))


def _container_step(member: Member, source: Source, seen: tuple[str, ...]) -> Step | None:
    """How a string or container member reads, or ``None`` if it is neither.

    What the type's name parses into covers strings and containers of numbers
    or strings; what is left is a container of one class, held by value or by
    pointer, which reads as a list of whole objects. An array of pointers to
    containers is neither - its elements share one record - and is asked first.

    The name asked is :func:`_held_container`'s rather than the member's own, because a
    class that derives from a container is described with the container as the element's
    name and no type name of its own: ``UShortVector`` is a ``vector<unsigned short>``.
    """
    member = _settled(member)
    if member.stype == STL_POINTERS or _array_of_objects(member):
        return _plainly(_containers_held(member, source, seen))
    named = _held_container(member)
    held = _class_held(named)
    if held is not None and held[1]:
        return _plainly(_objects(_pointed_item(held[0], source, seen)))
    node = parse(named)
    if node is not None:
        return _parsed_step(member, node, named)
    if held is None:
        return (
            _pointer_map(named, source, seen)
            or _pair_map(named, source, seen)
            or _pair_sequence(named, source, seen)
            or _nested_containers(named, source, seen)
        )
    return _objects_step(member, held[0], source, seen)


def _pointed_item(name: str, source: Source, seen: tuple[str, ...]) -> Callable[[Buffer], Any]:
    """One item of a container of pointers: an *object*, the class it names and then the object
    - but a string's pointer is followed to the string and nothing else is written, so
    ``list<string*>`` reads as the ``list<string>`` beside it does."""
    if _is_text(name):
        return _string
    classes = _Described(source, seen)
    return lambda buf: buf.any(classes)


def _objects_step(member: Member, name: str, source: Source, seen: tuple[str, ...]) -> Step:
    """How a container of objects of the class ``name`` reads."""
    # A class the file describes can also be written field by field; one that streams
    # itself, such as a TArrayD or a TH1F, only ever comes whole - one record per item,
    # with no member-wise bit in front, which is how such a container's own key holds its
    # items and how a branch of them is written here. Its columns answer ``None``, which
    # is what refuses a member-wise one at read time; each item whole comes back dressed
    # as the object its class is in this kit. The warning a comparison earns is ROOT's for a
    # member of a member-wise record only: the collection a branch or a key holds whole is
    # one ROOT compares with the class in memory when the file is opened, and says what it
    # found of it there rather than again for each read.
    reconciled = _columns(name, _read_by_memory(source, name), seen)
    return _plainly(
        _objects(
            _dressed_object(name, source, seen),
            reconciled,
            (
                _divergence(source, name) if seen else _never,
                _byte_count(member.typename, source),
            ),
            _member_wise_choice(name, source, seen, reconciled),
        )
    )


def _member_wise_choice(
    name: str, source: Source, seen: tuple[str, ...], reconciled: list[tuple[str, Fill]] | None
) -> Callable[[tuple[int, int | None]], tuple[list[tuple[str, Fill]] | None, bool]]:
    """The columns a member-wise record's own head picks for its items.

    A record written by a class that carries no version of its own - no ``ClassDef`` -
    holds a checksum where a version would be, and the checksum names the very layout
    the file recorded: ROOT looks the streamer info up by it and reads the items by that
    layout, whatever the class has become in memory by then, converting each row into
    the class it has now once the row is read. A record that carries a plain version -
    the shape a ``ClassDef``'d class writes - leaves the layout to the class in memory,
    which is :func:`_read_by_memory`'s answer and the warning that goes with it.

    ``reconciled`` is that answer, so a head that names no layout the file has falls
    back to it and says so with the second answer.
    """
    on_file: dict[str, list[Described]] | None = None
    made: dict[int, list[tuple[str, Fill]] | None] = {}

    def choose(head: tuple[int, int | None]) -> tuple[list[tuple[str, Fill]] | None, bool]:
        nonlocal on_file
        _version, checksum = head
        if checksum is None:
            return reconciled, True
        if checksum not in made:
            if on_file is None:
                on_file = _on_file(source) or {}
            layout = next((one for one in on_file.get(name, ()) if one[0] == checksum), None)
            made[checksum] = (
                None
                if layout is None
                else _columns(name, cast("Source", _Recorded(source, name, layout)), seen)
            )
        found = made[checksum]
        return (reconciled, True) if found is None else (found, False)

    return choose


def _telling_pair(pair: str, source: Source) -> Source:
    """``source``, made to describe ``pair`` by its two types where it says nothing of it -
    unless one of them is a class it does not describe either, which nothing can lay out."""
    from .wdeclared import Catalogue, Declaration

    if source.streamers().get(pair) is not None:
        return source
    described = {name: Declaration(name, 1, False, (), ()) for name in source.streamers()}
    try:
        layout = Catalogue(described).info(pair)
    except UnsupportedFeatureError:
        return source
    return cast("Source", _Recorded(source, pair, layout))


class _Recorded:
    """A source that lays one class out as a checksum on file records it, and every other
    class as the file does - so the columns a member-wise record's checksum picks read the
    members of the very layout that wrote them."""

    def __init__(self, source: Source, name: str, layout: Described) -> None:
        self._source = source
        self.name = getattr(source, "name", "")
        self._name, self._layout = name, layout

    def streamers(self) -> dict[str, dict[str, Member]]:
        found = dict(self._source.streamers())
        found[self._name] = _members_of(self._layout)
        return found


def _dressed_object(name: str, source: Source, seen: tuple[str, ...]) -> Callable[[Buffer], Any]:
    """One object of a class read where it stands, made the object its class is in this kit:
    a ``TH1F`` in a container comes back the histogram its own key would answer, where a
    class the kit has no object of stays the members it read as."""
    from . import kinds

    one = _embedded(name, source, seen)
    return lambda buf: kinds.dress(name, one(buf))


class _MemberWise:
    """A source whose classes are laid out as the program has them in memory.

    ROOT reads a collection written member by member straight into objects it has already
    made, so what it reads an item by is the class in memory and not the layout the file
    recorded for it: a class versioned on since the file was written takes the bytes it takes
    today, and the record then ends somewhere other than its own byte count said - which
    :func:`_byte_count` reports, as ROOT does.
    """

    def __init__(self, source: Source) -> None:
        self._source = source
        self.name = getattr(source, "name", "")

    def streamers(self) -> dict[str, dict[str, Member]]:
        found = dict(self._source.streamers())
        found.update({name: _members_of(layout) for name, layout in DECLARED.items()})
        return found


class _AtVersion:
    """A source describing one class the way a record says it was written.

    ROOT's ``hadd`` copies every input's streamer information into the file it writes, so a
    merged file can hold several descriptions of one class - a ``TStreamerInfo`` for each
    version and checksum an input had - and :func:`read_streamers` keeps only the last. A
    record carries the version it was written by in the word after its byte count, so the
    description to read it with is the one that word names.
    """

    def __init__(self, source: Source, name: str, layout: Described) -> None:
        self._source = source
        self._name = name
        self._layout = layout
        self.name = getattr(source, "name", "")

    def __getattr__(self, what: str) -> Any:
        return getattr(self._source, what)

    def streamers(self) -> dict[str, dict[str, Member]]:
        return {**self._source.streamers(), self._name: _members_of(self._layout)}


def _at_version(source: Source, name: str, version: int) -> Described | None:
    """The file's description of ``name`` at ``version``, if it describes it at that version.

    A source that is no file describes the program's classes and has nothing older to offer.
    """
    if not hasattr(source, "info"):
        return None
    for layout in read_layouts(source).get(name, ()):
        if layout[1] == version:
            return layout
    return None


def _members_of(layout: Described) -> dict[str, Member]:
    """One layout as the reader takes it: a member by its name, in declaration order."""
    from .rdobjects import _member  # the one place an element becomes a reader's member

    return {element[1]: _member(element) for element in layout[2]}


def _on_file(source: Source) -> dict[str, list[Described]] | None:
    """What the file records for each class, or ``None`` for a source that is no file.

    A reader of the program's own objects is answered from the description in memory, which
    is the one a substitution would put in its place: there is nothing to reconcile, and
    nothing that could say what another vintage of the class recorded.
    """
    return read_layouts(source) if hasattr(source, "info") else None


def _read_by_memory(source: Source, name: str) -> Source:
    """The source a member-wise collection of ``name`` reads its items through.

    ROOT reads them straight into objects it has already made, and only when the class in
    memory is the very version the file recorded under a different checksum
    (:func:`reconcile`): then the objects take the bytes the class has today. A class the file
    records at another version is read by that version's layout, as a record of it anywhere
    else is, so the file's source stands.
    """
    mine = DECLARED.get(name)
    on_file = _on_file(source)
    if mine is None or on_file is None:
        return source
    chosen, _warning = reconcile(name, mine, on_file.get(name, []), getattr(source, "name", ""))
    return cast("Source", _MemberWise(source)) if chosen is mine else source


def _never() -> None:
    """Say nothing: the collection a branch or a key holds is reported at file open instead."""


def _older_checksum(name: str, on_file: list[Described], mine: Described) -> bool:
    """Whether the file's checksum for ``name`` was tied by an older algorithm than this kit's.

    ROOT tied a class's checksum differently before the 6.00 series, so a file 5.34 wrote records
    a number today's ``TStreamerInfo::GetCheckSum`` does not reproduce from the very elements it
    describes beside it. ``TClass::MatchLegacyCheckSum`` accepts such a number as matching the
    class in memory, and ROOT then builds its member-wise read actions without a word - which its
    own reference output for the 5.34 files shows, and which the block would otherwise be wrong
    about. A file 6 wrote ties its checksum the way the elements describe it, and is reported.
    """
    from pyrootfile.wclasses import checksum

    return any(
        checksum(name, elements) != recorded for recorded, at, elements in on_file if at == mine[1]
    )


def _divergence(source: Source, name: str) -> Callable[[], None]:
    """ROOT's ``CreateReadMemberWiseActions`` warning, said once per class and file.

    ROOT builds a class's member-wise read actions the first time a collection of it is read,
    and compares there the layout the file has of that version with the one the class has in
    memory. The byte count ROOT reports next (:func:`_byte_count`) is the consequence the
    warning predicts, so the two belong to the same record being read.
    """
    mine = DECLARED.get(name)
    filename = getattr(source, "name", "")
    said = False

    def report() -> None:
        nonlocal said
        if mine is None or said:
            return
        said = True
        on_file = _on_file(source) or {}
        layouts = on_file.get(name, [])
        _layout, warning = reconcile(name, mine, layouts, filename)
        if warning and not _older_checksum(name, layouts, mine):
            sys.stdout.write(f"Warning in <CreateReadMemberWiseActions>: {warning}\n")

    return report


#: The maps a reader of pairs with objects for values knows.
POINTER_MAPS = ("map", "unordered_map", "multimap", "unordered_multimap")


def _pointer_map(typename: str, source: Source, seen: tuple[str, ...]) -> Step | None:
    """How a map whose values are pointers to objects reads - ``map<string,T0Result*>`` - or
    ``None`` for anything else: member-wise, the keys as a block and then each value an object
    naming its class, read as the pairs it holds."""
    from .cxx import _split

    head, angle, rest = typename.replace("std::", "").strip().partition("<")
    halves = _split(rest[:-1]) if angle and head in POINTER_MAPS else None
    key = parse(halves[0]) if halves is not None else None
    if halves is None or key is None or not halves[1].strip().endswith("*"):
        return None
    classes = _Described(source, seen)

    def read(buf: Buffer) -> list[tuple[Any, Any]]:
        version, end = buf.header()
        if not version & MEMBER_WISE:
            found = [(_single(key, buf), buf.any(classes)) for _ in range(buf.u32())]
        else:
            _versioned(buf)
            count = buf.u32()
            keys = _block(key, buf, count)
            found = list(zip(keys, [buf.any(classes) for _ in range(count)], strict=True))
        buf.resume(end)
        return found

    return _plainly(read)


#: The class a map is written as a container *of*: a map has no bytes of its own, only the
#: pairs its contents are iterated into.
PAIR_CLASS = "pair"


def _pair_map(typename: str, source: Source, seen: tuple[str, ...]) -> Step | None:
    """How a map whose *key* is an object reads - ``map<TNamed*,int>``, which is what the
    bigevent roottest's ``Event`` keeps its named counters in - or ``None`` for anything else.

    A map is written as a container of pairs, and a container of objects goes member-wise, so
    its pairs are a column of ``first``s and then a column of ``second``s under the version of
    the pair's class. How each of those is written is what the file's description of
    ``pair<K,V>`` says: :func:`_columns` reads it, which is the same reading a member-wise
    ``vector`` of an object uses, so a key held by value and one held by pointer need nothing
    here that the pair's own members do not already describe.

    The description is looked up only once a map has a pair to read: an empty one is a count
    and no more, and the writer of a file that holds no pairs never describes them. ROOT
    leaves out some that it does write - one whose value is a class of the program's - and
    there the pair is laid out as ROOT emulates it, from the two types its name spells.
    """
    if not _pair_mapped(typename) or not typename.strip().endswith(">"):
        return None
    columns = _pair_columns(typename, source, seen)

    def read(buf: Buffer) -> list[tuple[Any, Any]]:
        version, end = buf.header()
        if version & MEMBER_WISE:
            _versioned(buf)
            pairs = _pairs_in_columns(buf, columns)
        else:
            pairs = _held_whole(typename, source, seen)(buf)
        _ended(buf, end, f"{len(pairs)} pairs of {typename}")
        return pairs

    return _plainly(read)


class _Pairs(NamedTuple):
    """How the pairs of a map written a member at a time read."""

    #: The column of every key, then that of every value.
    plan: list[tuple[str, Fill]]
    #: The pair's members that are a class held by value - a map's ``TH1F`` value - which read
    #: back dressed as the objects they are, the way the same class's own key answers one.
    by_value: list[tuple[str, str]]


def _pair_columns(typename: str, source: Source, seen: tuple[str, ...]) -> Callable[[], _Pairs]:
    """The columns of a map's pairs, worked out when a map first has a pair to read."""
    pair = f"{PAIR_CLASS}<{typename.strip().partition('<')[2][:-1]}>"
    found: list[_Pairs] = []

    def columns() -> _Pairs:
        if not found:
            told = _telling_pair(pair, source)
            members = told.streamers().get(pair)
            plan = _columns(pair, told, seen)
            if plan is None or len(plan) != 2:
                raise UnsupportedFeatureError(
                    f"a {typename} is written as a container of {pair}, and this file's "
                    f"streamer information does not describe a pair well enough to read "
                    f"one: read the file with a reader that has ROOT's own description of "
                    f"{pair} instead"
                )
            by_value = [
                (member.name, member.typename)
                for member in (members or {}).values()
                if member.stype in OBJECTS_HELD_BY_VALUE
            ]
            found.append(_Pairs(plan, by_value))
        return found[0]

    return columns


def _pairs_in_columns(buf: Buffer, columns: Callable[[], _Pairs]) -> list[tuple[Any, Any]]:
    """One map's pairs: how many, then every key and every value."""
    count = buf.i32()
    if not count:
        return []
    plan, by_value = columns()
    rows: list[dict[str, Any]] = [{} for _ in range(count)]
    for _label, column in plan:
        column(buf, rows)
    _dress_held(rows, by_value)
    key, value = (label for label, _column in plan)
    return [(row[key], row[value]) for row in rows]


def _is_text(name: str) -> bool:
    """Is ``name`` the standard library's string?"""
    return name.removeprefix("std::") in ("string", "basic_string")


def _held_whole(
    typename: str, source: Source, seen: tuple[str, ...]
) -> Callable[[Buffer], list[Any]]:
    """What a container whose member is marked ``//||`` holds: a count, then each item as it
    stands - of a map, each key and its value with no pair round them."""
    from .cxx import _split

    head, _angle, rest = typename.replace("std::", "").strip().partition("<")
    inside = rest.strip()[:-1]
    if head not in POINTER_MAPS:
        one = _side(inside, source, seen)
        return lambda buf: [one(buf) for _ in range(buf.u32())]
    key, value = (_side(part, source, seen) for part in cast("tuple[str, str]", _split(inside)))
    return lambda buf: [(key(buf), value(buf)) for _ in range(buf.u32())]


def _side(spelled: str, source: Source, seen: tuple[str, ...]) -> Callable[[Buffer], Any]:
    """One part of an item of such a container: a number, a string, an object by itself or by
    pointer, or a container of its own with no record in front of it."""
    name = spelled.strip()
    node = parse(name)
    if name.endswith("*"):
        return _pointed_item(name.rstrip("* "), source, seen)
    if node is not None:
        return lambda buf: _single(node, buf)
    if _inside_container(f"vector<{name}>") is not None:
        return _held_whole(name, source, seen)
    return _dressed_object(name, source, seen)


def _dress_held(rows: list[dict[str, Any]], held: list[tuple[str, str]]) -> None:
    """Each row's members that are a class held by value, made the objects that class's own
    key would answer - a pair's ``TH1F`` side, which a comparison against the map in memory
    compares against the histogram it is."""
    from . import kinds

    for row in rows:
        for label, classname in held:
            row[label] = kinds.dress(classname, row[label])


#: The streamer type of a ``TStreamerLoop``: ``x[n]`` of a class.
STREAM_LOOP = 501


def _loop_step(
    member: Member, source: Source, seen: tuple[str, ...], before: dict[str, tuple[str, ...]]
) -> Step | None:
    """How a ``TStreamerLoop`` reads, or ``None`` for a member that is not one.

    It is ``MyClass* x; //[n]`` - ``TH2Poly`` keeps a ``TList`` per cell of
    its partition that way - and ROOT writes it as one record holding the
    ``n`` objects, each streaming itself, or for ``MyClass**`` each a pointer
    naming its class. ``TString *name //[n]`` - ``Event::fTstringp`` - holds the
    strings themselves rather than objects, so each of the ``n`` is one string.
    """
    if member.stype != STREAM_LOOP:
        return None
    where = before.get(member.count)
    if where is None:
        raise _Unreadable(f"{member.name!r}, which is counted by a member written after it")
    inside = member.typename.rstrip("*")
    if member.typename.endswith("**"):
        classes = _Described(source, ())
        one: Callable[[Buffer], Any] = lambda buf: buf.any(classes)  # noqa: E731
    elif isinstance(parse(inside), Str):
        one = _string
    else:
        one = _embedded(inside, source, seen)

    def step(buf: Buffer, row: dict[str, Any]) -> list[Any]:
        _version, end = buf.header()
        #: An array that was null when it was written is the record with nothing in it,
        #: whatever its counter says: ``TFoam::fCells`` before ``Initialize`` made any.
        null = end is not None and buf.pos >= end
        items = [one(buf) for _ in range(0 if null else int(_counted(row, where)))]
        buf.resume(end)
        return items

    return step


#: ``kCharStar``: a ``char *`` member that no ``//[n]`` counts - a C string.
CHAR_STAR = 7


def _char_star(buf: Buffer) -> str:
    """``TBuffer::ReadCharStar``: how many characters, then the characters."""
    return buf.take(buf.i32()).decode("utf-8", "surrogateescape")


def _step(
    member: Member, source: Source, seen: tuple[str, ...], before: dict[str, tuple[str, ...]]
) -> Step:
    """How to read one member, or a refusal to read the class it belongs to.

    A member is numbers, a whole object, or a string or container, asked in
    that order; one that is none of them is refused by the kind it is.
    """
    if member.stype == CHAR_STAR:
        return _plainly(_char_star)
    step = _numeric_step(member, before) or _loop_step(member, source, seen, before)
    if step is None:
        step = _object_step(member, source, seen)
    if step is None:
        step = _container_step(member, source, seen)
    if step is None:
        raise _Unreadable(
            f"{member.name!r}, which is {KINDS.get(member.stype, 'of a kind')} that "
            f"this reader does not decode inside an entry"
        )
    return step


def _steps(name: str, source: Source, seen: tuple[str, ...] = ()) -> list[tuple[str, Step]]:
    """Every member of one class, in the order the class declares them."""
    if name in seen:
        raise _Unreadable(f"{name}, which is written inside itself")
    described = None if name in MISDESCRIBED else _description(source, name)
    if described is None:
        raise _Unreadable(
            f"a member of type {name or 'with no name'}, which this file's streamer "
            f"information does not describe"
        )
    steps: list[tuple[str, Step]] = []
    before: dict[str, tuple[str, ...]] = {}
    for member in described.values():
        steps.append((member.name, _step(member, source, (*seen, name), before)))
        if member.stype == 0:  # a base, whose own members are inside its own name
            for inner in _description(source, member.name) or ():
                before[inner] = (member.name, inner)
        before[member.name] = (member.name,)
    return steps


def _members(
    name: str, source: Source, seen: tuple[str, ...] = ()
) -> Callable[[Buffer], dict[str, Any]]:
    """How every member of one class reads, in the order the class declares."""
    plan = _plan(_steps(name, source, seen))

    def read(buf: Buffer) -> dict[str, Any]:
        row: dict[str, Any] = {}
        for step in plan:
            step(buf, row)
        return row

    return read


def _special_whole(name: str, source: Source, named: bool) -> Column | None:
    """A whole object of a class that is not its members: a ``TDatime``, whose word is the
    whole entry; a ``TClonesArray``, which names its class once and then each object - or each
    field of every object; a ``TList`` or ``TObjArray``, whose objects each name theirs; and a
    ``TArrayD`` and its kin, whose own ``Streamer`` writes the count and the values with no
    record round them and no marker before them.

    A ``TArrayD`` branch of ROOT's own is a ``TBranchElement`` of the whole array - measured on
    the 6.40 oracle, ``Branch("arrD", &arrD)`` is sixty bytes an entry for seven doubles: the
    ``TArray`` base's count word and then the values, which is what :func:`_embedded` reads for
    these classes wherever they stand.
    """
    if name == "TDatime":
        read: Callable[[Buffer], Any] = _datime
        kind = "datetime"
    elif name in CLONES + LISTS + OBJECT_ARRAYS:
        read, kind = _embedded(name, source, ()), "object"
    elif name in ARRAYS:
        read, kind = _embedded(name, source, ()), "array"
    else:
        return None
    return Values(kind, _named(name, read) if named else read)


def _whole(name: str, source: Source, streamed: bool = False, named: bool = False) -> Column:
    """A whole C++ object written into the entry, rather than split into branches.

    Nothing about it is in the file except its bytes and the layout the file's
    streamer information gives for the class, so this walks that layout member
    by member and gives back a :class:`dict` per entry - the same shape a split
    object comes back as, from a file that was written the other way.

    ``streamed`` is for the class that wrote itself rather than being written
    out by the file's streamer information, which puts a record in front of the
    members; ``named`` is for the older branch that writes the class name in
    front of every entry as well.
    """
    special = _special_whole(name, source, named)
    if special is not None:
        return special
    container = _whole_container(name, source)
    if container is not None:
        return container
    if _description(source, name) is None:
        return Refused(
            f"{name or 'an unnamed type'}, which is a C++ type this reader does not "
            f"decode: this file's streamer information does not describe its layout, "
            f"and a file written split would have its members as branches of their own"
        )
    try:
        read: Callable[[Buffer], Any] = _members(name, source)
    except _Unreadable as why:
        return Refused(f"{name or 'an unnamed type'}, which holds {why.reason}")
    if streamed:
        read = _streamed(read)
    if named:
        read = _named(name, read)
    return Values("dict", read)


def _whole_container(name: str, source: Source) -> Column | None:
    """An entry that is one container, rather than one object of a class.

    ``TTree::Branch("v", &v)`` writes a ``std::vector`` unsplit as the
    container itself: its byte count, its version and how many it holds, then
    what it holds. Nothing in the file says the container is a class, and
    nothing describes it as one - a file describes the class the items are
    of - so :func:`_whole`'s member walk has nothing to walk, and the items are
    read by the member-wise columns :func:`_container_step` already lays out
    for a member of that type.

    A map of objects is such a container too - its pairs are a class the file
    describes - where a map of numbers is not: that is a type its name spells,
    which the column the leaf's type builds reads without a description.

    ``None`` for a name that is no container of one class, which is what says the
    entry is an object of a class after all, and for one whose items this
    reader cannot read - a class the file does not describe, or an array of
    pointers to containers - which the caller refuses by name. A container
    whose items are containers is one of these: its own count, then each
    item the entry its own whole branch would take, is what the writer of a
    branch of one lays out.
    """
    if _class_held(name) is None and (parse(name) is not None or not _pair_mapped(name)):
        if _inside_container(name) is None:
            return None
    try:
        step = _container_step(Member("", "", STL, name, 0), source, ())
    except _Unreadable:
        return None
    # A container of one class is one of the shapes `_container_step` lays out - it answers
    # `None` only for a member that is no container at all, which this name has just said it is.
    return Values("list", lambda buf: cast(Step, step)(buf, {}))


def _pair_sequence(named: str, source: Source, seen: tuple[str, ...]) -> Step | None:
    """``vector<pair<TObject*,string> >``, as a ``RooPlot`` keeps what it draws: a pair whose
    parts are not both values its name spells, read by the file's description of it.

    Each item is the tuple of its parts, as a pair of values is; ``None`` for anything else.
    """
    head, _angle, rest = named.replace("std::", "").strip().partition("<")
    pair = rest.removesuffix(">").strip()
    if head not in SEQUENCES or not pair.startswith("pair<"):
        return None
    columns = _columns(pair, source, seen)
    if columns is None:
        return None
    rows = _objects(_members(pair, source, seen), columns)
    return _plainly(lambda buf: [tuple(row.values()) for row in rows(buf)])


def _nested_containers(named: str, source: Source, seen: tuple[str, ...]) -> Step | None:
    """A container whose items are containers: one count of its own, then each item the
    entry its own whole branch would take - the same shape whatever the branch's split
    level, which is the freedom this writer's unsplit containers keep, and what makes a
    nesting of any depth one rule: the item's own read is this very walk one level in.

    ``None`` for a name whose content is no container, which the caller refuses as the
    member it could not read.
    """
    inside = _inside_container(named)
    if inside is None:
        return None
    # `_container_step` answers no step only for a member that is no container, and
    # `_inside_container` has just said this one is - a nesting of any depth one rule.
    inner = cast(Step, _container_step(Member("", "", STL, inside, 0), source, seen))
    bare = _pointer_items(inside, source, seen) or _record_items(inside, source, seen)
    whole = _held_whole(inside, source, seen)

    def read(buf: Buffer) -> Any:
        if not _begins_a_record(buf):
            if bare is not None:
                return bare(buf, buf.u32())
            return whole(buf)
        return inner(buf, {})

    return _plainly(_objects(read))


def _begins_a_record(buf: Buffer) -> bool:
    """Is what comes next a record's byte count, rather than how many items a container in a
    member marked ``//||`` has, which is written with no record and is never so large?"""
    at = buf.pos
    word = buf.u32()
    buf.pos = at
    return bool(word & BYTE_COUNT_MASK)


def _record_items(
    name: str, source: Source, seen: tuple[str, ...]
) -> Callable[[Buffer, int], list[Any]] | None:
    """ROOT writes an inner vector as a count followed by individually streamed records."""
    held = _class_held(name)
    if held is not None:
        read = _dressed_object(held[0], source, seen)
        return lambda buf, count: [read(buf) for _ in range(count)]
    nested = _inside_container(name)
    items = _record_items(nested, source, seen) if nested is not None else None
    if items is None:
        return None
    return lambda buf, count: [items(buf, buf.u32()) for _ in range(count)]


def _pointer_items(
    name: str, source: Source, seen: tuple[str, ...]
) -> Callable[[Buffer, int], list[Any]] | None:
    """Nested pointer collections can start with a count alone, sharing the outer record.

    All pointers must go through the enclosing buffer so class tags and repeated
    references still refer to the same objects across the inner collections.
    """
    held = _class_held(name)
    if held is not None and held[1]:
        classes = _Described(source, seen)
        return lambda buf, count: [buf.any(classes) for _ in range(count)]
    nested = _inside_container(name)
    if nested is None:
        return None
    items = _pointer_items(nested, source, seen)
    if items is None:
        return None
    return lambda buf, count: [items(buf, buf.u32()) for _ in range(count)]


def _inside_container(typename: str) -> str | None:
    """The spelling of what a container holds, when that is a container of its own.

    ``vector<map<int,TH1F>>`` holds maps, whose own entries this reader lays out by the
    same walk as a branch of one; a ``vector<TH1F>`` holds a class, which is the arm before
    this one, and a map of a container goes by its pairs. ``None`` for anything else.
    """
    from .cppstd.containers import is_container_class

    head, angle, rest = typename.replace("std::", "").strip().partition("<")
    if not angle or not rest.endswith(">") or head not in SEQUENCES:
        return None
    inside = rest[:-1].strip()
    return inside if "<" in inside and is_container_class(inside) else None


def _pair_mapped(name: str) -> bool:
    """Whether a name is one of the maps, whose items are the pairs a file describes."""
    head, angle, _rest = name.replace("std::", "").strip().partition("<")
    return bool(angle) and head in POINTER_MAPS


def _key_container(name: str, source: Source | None = None) -> Callable[[Buffer], Any] | None:
    """One whole standard container, as a key holds it: its length and then each item.

    ``WriteObject`` of a ``std::vector<int>`` puts ``[u32 count]`` and then the items in the key
    - no byte count and no version, which an *entry* of a branch of the same container carries -
    and the key's class is the container's own name, ``vector<int>``. The items are in the
    container's own order: a ``std::set``'s sorted, a ``std::map``'s a key and then its value.

    An item that is a class is written as its own record - ``[u32 byte count][u16 0][u32
    checksum]`` and then its members, which is one value of :func:`whole_object` - so the
    container is read through the same step the file's description of that class gives.

    ``None`` for a name that is no standard container, and for one whose items this reader cannot
    read - a container of a class the file does not describe - which the caller then refuses as
    the class it is.
    """
    found = _key_container_type(name)
    if found is None:
        return None
    listed = _kinds_of(found)
    steps = [_key_item(one, source) for one in listed]
    if any(step is None for step in steps):
        return None
    reads = [step for step in steps if step is not None]

    def read(buf: Buffer) -> Any:
        count = buf.u32()
        if len(reads) == 1:
            return found(_whole_run(buf, count, listed[0], reads[0]))
        return found([tuple(step(buf) for step in reads) for _ in range(count)])

    return read


def _key_container_type(name: str) -> type | None:
    """The container class a key's class name names, or ``None`` for a ``std::array``, whose
    record ROOT writes with its own byte count and checksum rather than a container count."""
    from .cppstd import containers
    from .wdeclared import ARRAY_TEMPLATES, parse_type

    if parse_type(name).name in ARRAY_TEMPLATES:
        return None
    found = containers.class_for(name)
    if found is None or not _a_container(found):
        return None
    return found


def _a_container(found: type) -> bool:
    """Is this C++ name a standard container, which a key holds as a length and its items?

    Asked of :func:`_kinds_of`, which is what a key's reader actually walks: a factory answers a
    class for ``complex<double>`` too, and that one has no item kind at all.
    """
    from .cppstd.containers import _Pair

    # A pair is one versioned object. Its byte count is not a container length.
    return not issubclass(found, _Pair) and any(one is not None for one in _kinds_of(found))


def _kinds_of(found: type) -> tuple[Any, ...]:
    """What one item of a container class is: a map's key and its value, a set's or a sequence's
    one kind, and a sequence of numbers its dtype."""
    pairs = getattr(found, "kinds", None)
    if pairs is not None:
        return tuple(pairs)
    one = getattr(found, "element", None) or getattr(found, "kind", None)
    one = one or getattr(found, "dtype", None)
    return (one,)


def _whole_run(buf: Buffer, count: int, kind: Any, one: Callable[[Buffer], Any]) -> list[Any]:
    """``count`` items of a key, read as one block when they are numbers.

    A ``std::vector<int>`` of twenty-five million - what ``io/TFile/FlipOver`` writes nineteen of -
    is one array and not twenty-five million calls, and the count says how many there are.
    """
    if not isinstance(kind, np.dtype):
        return [one(buf) for _ in range(count)]
    size = kind.itemsize
    if count * size > buf.remaining:
        raise FormatError(
            f"a container says it holds {count} values of {size} bytes, which do not fit in the "
            f"{buf.remaining} bytes left"
        )
    return [value.item() for value in np.frombuffer(buf.take(count * size), kind.newbyteorder(">"))]


def _key_item(kind: Any, source: Source | None = None) -> Callable[[Buffer], Any] | None:
    """How one item of a container key reads: a number, a string, one object's record - or,
    for an item that is a container of its own, the very key that item would be."""
    from .cppstd.containers import string as text

    if kind is text:
        return lambda buf: buf.take(buf.u8()).decode("utf-8", "surrogateescape")
    if isinstance(kind, np.dtype):
        outer = kind.newbyteorder(">")
        return lambda buf: np.frombuffer(buf.take(kind.itemsize), dtype=outer)[0].item()
    nested = _key_container(str(getattr(kind, "__cpp_name__", "")), source)
    if nested is not None:  # a container of containers: a map's value a vector holds
        return nested
    return _key_object(kind, source)


def _key_object(kind: Any, source: Source | None) -> Callable[[Buffer], Any] | None:
    """One item of a key that is a class, read as the record its own class streams.

    A ``std::complex`` is answered as the complex it is rather than as the two numbers the
    record holds, because that is what the container's items are and what a comparison against
    the container in memory compares. A class the kit has an object of - a histogram, which a
    ``map<int,TH1F>`` holds one of per item - is answered as that object, dressed by the same
    table a key of its own is, so an item met inside a container is the object it would be
    read alone. Any other class is answered as its members by name.
    """
    from . import kinds
    from .cppstd import containers

    spelled = str(getattr(kind, "__cpp_name__", ""))
    if source is None or not spelled or source.streamers().get(spelled) is None:
        return None
    described = _streamed(_members(spelled, source))
    if not spelled.startswith("complex<"):
        return lambda buf: kinds.dress(spelled, described(buf))
    made = containers.class_for(spelled)
    assert made is not None, spelled
    return lambda buf: made(*_complex_parts(described(buf)))


def _complex_parts(row: Any) -> tuple[Any, ...]:
    """A class read as its members in declaration order: a ``std::complex``'s two numbers."""
    return tuple(row.values()) if isinstance(row, dict) else tuple(row)


def _self_describing(name: str, source: Source) -> Values | None:
    """A key whose class streams itself, so the file describing it would not help.

    A string key is its length and its bytes; a ``TDatime`` is one number; an array of numbers
    and a collection each stream a count and their elements, with nothing member-like to walk.
    """
    if isinstance(parse(name), Str):
        return Values("str", _string)
    if name == "TDatime":
        return Values("datetime", _datime)
    if name in ARRAYS:
        return Values(ARRAYS[name].typename, _embedded(name, source, ()))
    if name in LISTS + OBJECT_ARRAYS + CLONES:
        return Values("list", _embedded(name, source, ()))
    return None


def _laid_out(source: Source, name: str, version: int | None) -> Source:
    """The source to read ``name`` from: the file's description of it at ``version``, if any.

    A merged file carries a ``TStreamerInfo`` per version and checksum its inputs had, and the
    record says which one wrote it, so the reading is done against that description.
    """
    chosen = None if version is None else _at_version(source, name, version)
    return source if chosen is None else cast("Source", _AtVersion(source, name, chosen))


def _described_object(name: str, source: Source) -> Values | Refused:
    """One class read member by member, or by the rule its own header lays its members out with."""
    try:
        by_hand = _by_hand(name, source, ())
        if by_hand is not None:
            return Values("dict", by_hand)
        if source.streamers().get(name) is None:
            return Refused("this file's streamer information does not describe its layout")
        return Values("dict", _streamed(_members(name, source)))
    except _Unreadable as why:
        return Refused(f"it holds {why.reason}")


def whole_object(name: str, source: Source, version: int | None = None) -> Values | Refused:
    """One object standing on its own, the way a key in a file holds one.

    ``version`` is the class version the record says it was written by, which decides
    between the descriptions a merged file carries of one class (see :class:`_AtVersion`).

    A key's bytes are the object and nothing else: the record its class puts
    in front of itself, and then its members in the order the file's streamer
    information declares them - the same walk an unsplit branch entry takes.
    """
    special = _self_describing(name, source)
    if special is not None:
        return special
    held = _key_container(name, source)
    if held is not None:
        return Values("list", held)
    return _described_object(name, _laid_out(source, name, version))


def _plain(leaf: LeafRecord) -> Column:
    """A ``TLeafI`` and its kind: the type is the class of the leaf itself."""
    if leaf.classname == "TLeafC":
        return Values("str", _string)
    prim = Prim(str(leaf.typename), leaf.typecode, leaf.itemsize)
    if leaf.count is not None:
        return Rows(prim, 0, False)
    return Flat(prim, leaf.length)


def _declared(branch: BranchRecord, leaf: LeafRecord, source: Source) -> Column:
    """A column whose type is a class name the file has to spell out."""
    declared = _declared_name(branch, leaf, source)
    if isinstance(declared, Refused):
        return declared
    name, header = declared
    if header and leaf.ltype in OBJECTS_INLINE + OBJECTS_POINTED:
        column = _pointer_member(name, leaf.ltype, source)
    elif header and leaf.ltype - OFFSET_L in OBJECTS_HELD_BY_VALUE:
        # A fixed-size array of a class: ``kObject`` or ``kAny`` with ``kOffsetL``.
        column = _fixed_member(name, leaf.length, source)
    else:
        column = _declared_node(parse(name), name, header, branch, source)
    return _per_object(column, leaf)


def _pointer_member(name: str, ltype: int, source: Source) -> Column:
    """An object member ROOT left unsplit, read the way ROOT writes it.

    One held by value, or one the class promises is never null, is written in
    place: the record that says where it ends, then its members as the file's
    streamer information has them. Any other pointer is written the way ROOT
    writes any pointer - a null tag, or the class and then the object.
    """
    if ltype in OBJECTS_INLINE:
        return Values("object", _embedded(name.rstrip("*"), source, ()))
    classes = _Described(source, ())
    return Values("object", lambda buf: buf.any(classes))


def _fixed_member(name: str, count: int, source: Source) -> Column:
    """A fixed-size array of a class a member's branch holds whole - ``T m[N]``, the
    ``std::array<T,N>`` a dictionary lays out as one - each entry the array's records
    one after another with no count between them, which is how ``WriteFastArray`` writes
    the array ``TStreamerElement::CannotSplit`` refuses to split.

    The leaf's own length says the count, as it does for the numbers a fixed array of
    them holds.
    """
    one = _embedded(name.rstrip("*"), source, ())
    return Values("list", lambda buf: [one(buf) for _ in range(count)])


def _per_object(column: Column, leaf: LeafRecord) -> Column:
    """A column as it is, or one of a member held by each object of a split collection.

    Such an entry is one object's value after another's with no count in
    front of them, so only a value that says where it ends - a string, an
    object - can be read that way, one after another until the entry ends.
    """
    if leaf.count is None or isinstance(column, Refused):
        return column
    if isinstance(column, Values):
        return Each(column)
    return Refused(
        f"a {column.typename} in each object of the split collection {leaf.count.name}, "
        f"whose values are written one after another with nothing to say where each ends"
    )


def _declared_name(
    branch: BranchRecord, leaf: LeafRecord, source: Source
) -> tuple[str, bool] | Refused:
    """Resolve the class name and whether a member record precedes it."""
    if leaf.ltype < 0 or branch.whole:
        return branch.classname, False  # a whole object: the branch names it
    member = source.streamers().get(branch.classname, {}).get(member_name(leaf))
    if member is None:
        return Refused(
            f"a member of {branch.classname or 'a class'} that this file's streamer "
            f"information does not describe, so its type is not knowable"
        )
    return member.typename, True


def _declared_node(
    node: object | None, name: str, header: bool, branch: BranchRecord, source: Source
) -> Column:
    """Turn a parsed declared C++ type into its column interpreter."""
    if node is None:
        return _unparsed(name, header, branch, source)
    if isinstance(node, Str):
        return Values("str", _member_string if header and node.record else _string)
    if isinstance(node, Seq) and isinstance(node.item, Prim):
        return Rows(node.item, RECORD + 4, True)
    if isinstance(node, Pair) and not header:
        return _declared_pair(name, branch, source)
    return _container(node)


def _declared_pair(name: str, branch: Any, source: Source) -> Column:
    """A ``std::pair`` standing on its own: a whole object whose record is its two members,
    as the file's streamer information describes one, which is what a branch of one holds at
    a split level below one - the writer's ``PairWhole``, ROOT's own ``TestPairNS``. A pair a
    leaf's title spells is no branch, and only the branch shape reads.
    """
    if _description(source, name) is None:
        return Refused("a pair standing on its own, which only a whole branch of one reads")
    return _whole(name, source, branch.streamed)


def _unparsed(name: str, header: bool, branch: BranchRecord, source: Source) -> Column:
    """A declared type that is not a string or container: a class, or nothing.

    A branch that names the class itself holds the whole object; a member of a
    split class whose own type is a class would have been split in turn, so
    finding one here means a shape this reader does not decode - but for a
    container of objects, ``vector<Top*> fValues``, which the branch of the
    member holds whole.
    """
    if not header:
        return _whole(name, source, branch.streamed)  # the whole object
    # At split level one a collection member still has its own count and
    # member-wise record, just as it does in a branch of its own.
    held = _whole_container(name.rstrip("*"), source)
    if held is not None:
        return held
    return Refused(
        f"{name or 'an unnamed type'}, which is a C++ type this reader does not "
        f"decode; a split file has its members as branches of their own"
    )


def _container(node: object) -> Column:
    """A map or a sequence of anything but plain numbers, one value per entry."""
    reason = _unusable(node)
    if reason:
        return Refused(reason)
    if isinstance(node, Mapping):
        return Values(py_name(node), _mapping(node))
    assert isinstance(node, Seq)
    return Values(py_name(node), _sequence(node.item))


def build(branch: BranchRecord, leaf: LeafRecord, source: Source) -> Column:
    """What this column is, or why it cannot be read.

    Everything else in this module is reached through here: a branch record
    and one of its leaves go in, and a :class:`Column` comes out - a readable
    one, or a :class:`Refused` carrying the sentence that says why not.
    """
    from .objects import LEAF_TYPES, PACKED_LEAVES

    if leaf.classname == "TLeafElement":
        return _element(branch, leaf, source)
    if leaf.classname in LEAF_TYPES:
        return _plain(leaf)
    if leaf.classname in PACKED_LEAVES:
        return _packed(leaf)
    if leaf.classname == "TLeafObject" and branch.classname:
        return _whole(branch.classname, source, streamed=True, named=True)
    return Refused(leaf.reason)


#: ``fType`` of a member of a split ``TClonesArray``'s objects, and of an STL collection's.
IN_OBJECTS = (31, 41)
#: The members that are always in one shape, which needs no description, by streamer type: a
#: ``char *`` and a ``TString``, with no header, a ``TObject`` and a ``TNamed``.
_ITSELF: dict[int, tuple[str, Callable[[Buffer], Any]]] = {
    CHAR_STAR: ("str", _char_star), 65: ("str", _string), TOBJECT: ("dict", _bookkeeping),
    TNAMED: ("dict", _titled),
}  # fmt: skip


def element_named(branch: BranchRecord, source: Source) -> str:
    """The member or base a branch of a split object is, by its place among its class's
    elements: ROOT names a base's branch for the object, and not for the base, when the
    object's name has a dot in it. Nothing for a branch that is no element of a class the
    file describes."""
    elements = list(source.streamers().get(branch.classname, {}))
    at = branch.element[4] if branch.element is not None else -1
    return elements[at] if 0 <= at < len(elements) else ""


def _base_member(branch: BranchRecord, source: Source) -> Column:
    """A base held whole in a branch of its own, as split level 1 leaves one - ``kBase``."""
    if branch.element is None:  # no record of which element of its class it is
        return Refused(f"{KINDS[0]}, which this reader does not decode")
    name = element_named(branch, source)
    if not name:
        return Refused(
            f"a base class of {branch.classname or 'a class'} that this file's streamer "
            f"information does not describe, so which it is is not knowable"
        )
    try:
        return Values("dict", _embedded(name, source, ()))
    except _Unreadable as why:
        return Refused(f"{name}, which holds {why.reason}")


def _held_itself(leaf: LeafRecord) -> Column | None:
    """A member always in one shape, or a fixed array of them; nothing for any other."""
    if leaf.ltype in _ITSELF:
        return _per_object(Values(*_ITSELF[leaf.ltype]), leaf)
    if leaf.ltype - OFFSET_L in _ITSELF and leaf.count is None:
        return Values("list", _recorded(leaf.length, _ITSELF[leaf.ltype - OFFSET_L][1]))
    return None


def _element(branch: BranchRecord, leaf: LeafRecord, source: Source) -> Column:
    """Interpret a ``TLeafElement`` from its ROOT type code."""
    if leaf.ltype == 0 and not branch.whole:
        return _base_member(branch, source)
    found = _held_itself(leaf) or _arrays_of_each(branch, leaf, source)
    found = found or _primitive_element(branch, leaf, source)
    if found is not None:
        return found
    # ROOT 4 left the code at zero on a branch holding a whole
    # collection, where a later ROOT writes -1; that the branch points
    # at no member of its class is what says the class is the column.
    if branch.whole or leaf.ltype not in KINDS or leaf.ltype in OBJECTS_INLINE + OBJECTS_POINTED:
        return _declared(branch, leaf, source)
    return Refused(f"{KINDS[leaf.ltype]}, which this reader does not decode")


def _primitive_element(branch: BranchRecord, leaf: LeafRecord, source: Source) -> Column | None:
    """A primitive, packed primitive, or pointer element when its code says so.

    A plain or fixed-size member whose leaf has a counter is a member of
    the objects of a split collection - a ``TClonesArray`` or a vector of a
    class - so an entry holds one value per object, or ``length`` of them
    for an array member, one object's after another's.
    """
    member = leaf.name.rsplit(".", 1)[-1] if branch.classname == "TObject" else ""
    for base in (0, OFFSET_L, OFFSET_P):
        kind = leaf.ltype - base
        prim = BASIC.get(kind)
        if prim is not None:
            shape = _primitive_shape(leaf, prim, base)
            if member == "fBits":
                return _in_memory(shape)
            return _numbered_column(shape) if member == "fUniqueID" else shape
        if kind in PACKED:
            return _packed_member(branch, leaf, source, kind, base == OFFSET_P)
    return None


def _arrays_of_each(branch: BranchRecord, leaf: LeafRecord, source: Source) -> Column | None:
    """A counted array in every object of a split collection; nothing for any other member."""
    in_objects = branch.element is not None and branch.element[5] in IN_OBJECTS
    if not in_objects or not OFFSET_P < leaf.ltype < OFFSET_P + OFFSET_L:
        return None
    member = source.streamers().get(branch.classname, {}).get(member_name(leaf))
    if member is None or not member.count:
        return Refused(
            f"an array in each object of a split collection, and this file does not describe "
            f"which member of {branch.classname or 'its class'} says how long each is"
        )
    one = _numeric_step(member, {member.count: (member.count,)})
    assert one is not None  # an array of numbers, as its leaf's type says
    return Arrays(member.count, one)


def _primitive_shape(leaf: LeafRecord, prim: Prim, base: int) -> Column:
    """A primitive member as one value, a fixed array, a counted one, or one per object.

    A counted array's leaf names the member that counts it; any other
    member with a counter is one of a split collection's objects.
    """
    if base == OFFSET_P:
        return Rows(prim, 1, False)  # one marker byte, then the counted values
    if leaf.count is not None:
        return Rows(prim, 0, False)
    return Flat(prim, leaf.length)


class HeapRows(Rows):
    """A ``TObject``'s bits, one per object of a split collection, as the object holds them.

    ROOT masks ``kIsOnHeap|kNotDeleted`` out of ``fBits`` when it writes and sets them again on
    the object its reader fills, so a split collection's ``fBits`` column is the word the file
    holds with those two bits on - which is what ``TTree::Show`` prints for each object, and
    what a ``TObject`` made from the row carries.
    """

    __slots__ = ()

    def decode(self, raw: bytes) -> np.ndarray[Any, Any]:
        return _with_heap_bits(super().decode(raw))

    def taken(
        self, data: bytes, at: np.ndarray[Any, Any], end: np.ndarray[Any, Any]
    ) -> tuple[np.ndarray[Any, Any], bytes]:
        """Each entry's words, read as ``TStreamerInfo`` reads a split ``fBits``: four bytes,
        and two more naming the process that numbered an object a reference names
        (``kIsReferenced``) - which are no value of the member, and are left out here."""
        words = [_bit_words(data[int(low) : int(high)]) for low, high in zip(at, end, strict=True)]
        counts = np.asarray([len(one) for one in words], dtype=np.int64)
        return counts, b"".join(one.astype(">u4").tobytes() for one in words)


#: ``TObject::kIsReferenced``: an object a ``TRef`` may name, whose bits a process's index follows.
REFERENCED = 1 << 4
#: The bytes of a split ``fBits`` with, and without, the process's index after it.
WORD, NAMED_WORD = 4, 6


def _bit_words(raw: bytes) -> np.ndarray[Any, Any]:
    """One entry's ``fBits`` words: every object plain, every one referenced - which a NumPy
    stride reads at once - or, in between, one at a time."""
    plain = np.frombuffer(raw[: len(raw) // WORD * WORD], ">u4")
    if len(raw) % WORD == 0 and not np.any(plain & REFERENCED):
        return plain
    named = np.frombuffer(raw[: len(raw) // NAMED_WORD * NAMED_WORD], [("w", ">u4"), ("p", ">u2")])
    if len(raw) % NAMED_WORD == 0 and np.all(named["w"] & REFERENCED):
        return named["w"]
    found, at = [], 0
    while at + WORD <= len(raw):
        word = struct.unpack_from(">I", raw, at)[0]
        found.append(word)
        at += NAMED_WORD if word & REFERENCED else WORD
    return np.asarray(found, dtype=">u4")


class HeapFlat(Flat):
    """A ``TObject``'s bits for an object held whole, one word per entry: see :class:`HeapRows`."""

    __slots__ = ()

    def decode(self, raw: bytes) -> np.ndarray[Any, Any]:
        return _with_heap_bits(super().decode(raw))


class NumberedRows(Rows):
    """A ``TObject``'s identifier, one per object of a split collection, as ROOT's reader leaves
    it: the number the file holds with the byte naming the process that numbered it.

    ``TTree::Show`` prints that word, so a collection whose objects a file's references number
    reads back as ``16777225`` rather than the ``9`` the file holds.
    """

    __slots__ = ()

    def decode(self, raw: bytes) -> np.ndarray[Any, Any]:
        return _numbered(super().decode(raw))


class NumberedFlat(Flat):
    """A ``TObject``'s identifier for an object held whole, one word per entry: see
    :class:`NumberedRows`."""

    __slots__ = ()

    def decode(self, raw: bytes) -> np.ndarray[Any, Any]:
        return _numbered(super().decode(raw))


def _numbered(values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """``values`` with the process's byte on every identifier a process numbered.

    Zero is not one of those: an object no reference names is in no process's numbering, and
    the oracle prints its identifier as ``0``, so only a number in the low bits earns a byte.
    An identifier that already carries one keeps it, because the byte is which process
    numbered the object and the file is the only thing that knows: ROOT's writer stores the
    byte when the object was numbered in a process other than the file's first, so folding
    this reader's ``1`` onto a ``0x02000009`` would name a third process no file holds.
    """
    numbered = (values & UID_MASK) != 0
    unstamped = (values & PID_MASK) == 0
    fresh = numbered & unstamped
    return values | ((fresh.astype(values.dtype) << 24) * PID_OFFSET)


def _with_heap_bits(values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """``values`` with the two bits ROOT's reader sets on every object it fills."""
    return values | HEAP_BITS


#: What ROOT's reader makes of a ``TObject``'s two words, by member name: a container written
#: a member at a time holds the file's word, and the object holds these - the identifier with
#: the byte of the process that numbered it, the bits with ``kIsOnHeap|kNotDeleted``. The same
#: two folds a split branch's column gets, so that a class read a member at a time carries what
#: the same object read branch by branch carries.
FOLDED: dict[str, Callable[[np.ndarray[Any, Any]], np.ndarray[Any, Any]]] = {
    "fBits": _with_heap_bits,
    "fUniqueID": _numbered,
}


def _as_prim(column: Numeric) -> Prim:
    """The width and decoding ``column`` already has, as the recipe copying it takes.

    A column that decorates another - the bits ROOT's reader sets, the process's byte - is
    made from a :class:`Prim` and the column it copies is known only by what it decoded, so
    what it decoded is said again.
    """
    assert column.typename is not None  # a column of numbers is named what it decodes as
    return Prim(column.typename, column.typecode, column.itemsize)


def _numbered_column(column: Column) -> Column:
    """``column`` given the byte ROOT's reader folds into a split ``TObject``'s ``fUniqueID``;
    any other column is itself, since no other member is an identifier a process numbered."""
    if isinstance(column, Rows):
        return NumberedRows(_as_prim(column), column.header, column.counted, column.unpack)
    if isinstance(column, Flat):
        return NumberedFlat(_as_prim(column), column.length, column.unpack)
    return column


def _in_memory(column: Column) -> Column:
    """``column`` given the bits ROOT's reader sets on every object it fills, when it is a
    split ``TObject``'s ``fBits``; any other column is itself."""
    if isinstance(column, Rows):
        return HeapRows(_as_prim(column), column.header, column.counted, column.unpack)
    if isinstance(column, Flat):
        return HeapFlat(_as_prim(column), column.length, column.unpack)
    return column
