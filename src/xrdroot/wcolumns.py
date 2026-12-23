"""The columns an object branch fills: members, counts, rows and whole objects.

Each is one of :mod:`.wtree`'s columns - it gathers entries into baskets and
sends them out by the same rule, with or without a table of where each
entry begins - whose entries are what a ``TBranchElement`` or
``TBranchObject`` holds rather than a leaf list's numbers. See
:mod:`.wbranch` for the branches they are the baskets of.
"""

from __future__ import annotations

import struct
from bisect import bisect_right
from typing import Any, NoReturn

import numpy as np

from .errors import UnsupportedFeatureError
from .interp import MEMBER_WISE
from .wpacking import BASIC, pack_member, packed_size
from .writer import Placed
from .wtree import _Column, _rows_of, _Variable

__all__ = [
    "MemberColumn",
    "MemberRows",
    "StringRows",
    "CountColumn",
    "HeldCount",
    "StreamedColumn",
    "PairsColumn",
    "RecordsColumn",
    "VectorColumn",
]

#: The bits ROOT sets in a byte count to say that is what it is.
BYTE_COUNT = 0x40000000
#: A container of pairs: byte count, version, whether the pair has a version of its own, length.
HEAD_BYTES = 16
#: A container of one class's objects: byte count, version, length - each item a whole
#: record of its own, so there is no member-wise bit and no checksum to say.
COUNTED_HEAD_BYTES = 10
#: The version a ``std::vector`` writes in front of its values: ``TStreamerInfo``'s own
#: version, which every ROOT reads past, and which is 10 in the ROOT 6.40 this writer's
#: baskets are measured against - so they compress to the bytes ROOT's do.
VECTOR_VERSION = 10
#: The ``TLeafElement`` of a whole object or a count says its values are this wide: nothing.
NO_WIDTH = 0


class _ElementColumn:
    """What every column of an object branch says of itself, whatever its entries are."""

    __slots__ = ()

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        return "TLeafElement", "", NO_WIDTH, False

    @property
    def typename(self) -> str:
        return "object"

    @property
    def described(self) -> str:
        return "object"


class MemberColumn(_ElementColumn, _Column):
    """One number of a split object per entry, packed as its streamer type packs it."""

    __slots__ = ("stype", "comment")

    def __init__(self, name: str, stype: int, comment: str, basket_size: int) -> None:
        self.stype, self.comment = stype, comment
        super().__init__(name, "d", 1, basket_size)
        self.size = packed_size(stype, comment)

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        return "TLeafElement", "", BASIC[self.stype][1], False

    @property
    def typename(self) -> str:
        return BASIC[self.stype][2]

    @property
    def described(self) -> str:
        return self.typename

    def pack(self, value: Any) -> bytes:
        return pack_member(self.stype, self.comment, np.asarray([value], dtype=np.float64))

    def pack_many(self, values: Any) -> tuple[bytes, None]:
        given = np.asarray(values)
        if given.ndim != 1:
            raise ValueError(
                f"{self.name!r} takes one number per entry, and these are shaped {given.shape}"
            )
        return pack_member(self.stype, self.comment, given), None


class MemberRows(_ElementColumn, _Variable):
    """One member of every object in a split collection: a row of numbers per entry."""

    __slots__ = ("stype", "comment", "width")

    def __init__(self, name: str, stype: int, comment: str, basket_size: int) -> None:
        self.stype, self.comment = stype, comment
        super().__init__(name, "d", basket_size)
        self.width = packed_size(stype, comment)

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        return "TLeafElement", "", BASIC[self.stype][1], False

    def pack(self, value: Any) -> bytes:
        return pack_member(self.stype, self.comment, np.asarray(value).reshape(-1))

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        content, counts = _rows_of(self.name, values)
        return pack_member(self.stype, self.comment, content), counts * self.width


class StringRows(_ElementColumn, _Variable):
    """One ``TString`` member of every object in a split collection: a row of them per entry,
    each its length - one byte, or 255 and four - and its bytes, as ``TString`` streams."""

    __slots__ = ()

    def __init__(self, name: str, basket_size: int) -> None:
        super().__init__(name, "B", basket_size)

    def pack(self, value: Any) -> bytes:
        return b"".join(_tstring(str(text)) for text in value)

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        pieces = [self.pack(row) for row in values]
        return b"".join(pieces), np.asarray([len(piece) for piece in pieces], dtype=np.int64)


class BitsRows(_ElementColumn, _Variable):
    """One ``TObject::fBits`` member of every object in a split collection: a row of them per
    entry, each the word the object holds - and, for an object a ``TRef`` names, the index of
    the process that numbered it after the word, as ``TStreamerInfo``'s ``kBits`` write does.

    A row is already the bytes of each object's word, made where the objects are: the layer
    that packs numbers cannot know which process numbered an object, and the two bytes are no
    number the leaf's own type names.
    """

    __slots__ = ()

    def __init__(self, name: str, basket_size: int) -> None:
        super().__init__(name, "B", basket_size)

    def pack(self, value: Any) -> bytes:
        return b"".join(bytes(one) for one in value)

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        pieces = [self.pack(value) for value in values]
        return b"".join(pieces), np.asarray([len(piece) for piece in pieces], dtype=np.int64)


def _tstring(text: str) -> bytes:
    raw = text.encode()
    if len(raw) < LONG_STRING:
        return bytes([len(raw)]) + raw
    return bytes([LONG_STRING]) + struct.pack(">i", len(raw)) + raw


#: The length byte that says a longer ``TString``'s length follows in four bytes.
LONG_STRING = 255


class CountColumn(_ElementColumn, _Variable):
    """How many objects a split collection holds each entry, the most of them kept."""

    __slots__ = ("maximum",)

    def __init__(self, name: str, basket_size: int) -> None:
        super().__init__(name, "i", basket_size)
        self.maximum = 0

    def pack(self, value: Any) -> bytes:
        return struct.pack(">i", int(value))

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        counts = np.asarray(values, dtype=np.int64).reshape(-1)
        return bytes(counts.astype(">i4").tobytes()), np.full(len(counts), 4, np.int64)

    def note(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        found = np.frombuffer(raw, ">i4")
        self.maximum = max(self.maximum, int(found.max(initial=0)))


class CounterColumn(MemberColumn):
    """The member that says how long an array beside it is - ``Int_t n`` of ``Float_t *x;
    //[n]`` - and the most it ever said, which ROOT refuses to read an entry past."""

    __slots__ = ("maximum",)

    def __init__(self, name: str, stype: int, comment: str, basket_size: int) -> None:
        super().__init__(name, stype, comment, basket_size)
        self.maximum = 0

    def _leaf_class(self) -> tuple[str, str, int, bool]:
        return "TLeafElement", "", NO_WIDTH, False

    def note(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        found = np.frombuffer(raw, ">i4")
        self.maximum = max(self.maximum, int(found.max(initial=0)))


class HeldCount(_ElementColumn, _Column):
    """How many objects a ``TClonesArray`` member of a split object holds each entry: four bytes
    an entry and no table of where each begins, since ``TBranchElement::Init`` gives the branch
    counting a member's array no ``fEntryOffsetLen`` - where a ``TClonesArray`` that is a
    branch of its own, :class:`CountColumn`, keeps one."""

    __slots__ = ("maximum",)

    #: One count: a four-byte ``Int_t``.
    WIDTH = 4

    def __init__(self, name: str, basket_size: int) -> None:
        super().__init__(name, "i", 1, basket_size)
        self.size = self.WIDTH
        self.maximum = 0

    def pack(self, value: Any) -> bytes:
        return struct.pack(">i", int(value))

    def pack_many(self, values: Any) -> tuple[bytes, None]:
        counts = np.asarray(values, dtype=np.int64).reshape(-1)
        return bytes(counts.astype(">i4").tobytes()), None

    def note(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        found = np.frombuffer(raw, ">i4")
        self.maximum = max(self.maximum, int(found.max(initial=0)))


class StreamedColumn(_ElementColumn, _Variable):
    """Whole objects, each entry the bytes their class's streamer made of one."""

    __slots__ = ("refs", "shape")

    def __init__(self, name: str, basket_size: int) -> None:
        super().__init__(name, "B", basket_size)
        #: Where in the bytes gathered an entry refers back to a place of its own.
        self.refs: list[int] = []
        #: The bytes one entry takes, as ``(the count in front of the values, a value's width)``,
        #: for the one kind of member whose rows a counter sizes - a ``double *fX; //[fN]``, whose
        #: streamed bytes are the count and then the values. ``None`` for every other object, whose
        #: entry no counter can size and whose basket therefore keeps its table.
        self.shape: tuple[int, int] | None = None

    def row_shape(self) -> tuple[int, int] | None:
        """The bytes one entry takes when a counter says how many values it holds."""
        return self.shape

    def keep(self, raw: bytes, sizes: np.ndarray[Any, Any] | None) -> None:
        self.refs += [len(self.buffer) + ref for ref in getattr(raw, "refs", ())]
        super().keep(raw, sizes)

    def payload(self, keylen: int) -> bytes:
        """The entries, each reference counted from the start of the basket's key."""
        for ref in self.refs:
            begins = self.offsets[bisect_right(self.offsets, ref) - 1]
            (found,) = struct.unpack_from(">I", self.buffer, ref)
            struct.pack_into(">I", self.buffer, ref, found + keylen + begins)
        self.refs = []
        return super().payload(keylen)

    def pack(self, value: Any) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(
                f"{self.name!r} holds objects already streamed, and this entry is a "
                f"{type(value).__name__} rather than their bytes"
            )
        return value if isinstance(value, bytes) else bytes(value)

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        pieces = [self.pack(value) for value in values]
        return Placed.joined(pieces), np.asarray([len(piece) for piece in pieces], dtype=np.int64)


class VectorColumn(StreamedColumn):
    """A ``std::vector`` of numbers per entry: byte count, version, length, then the values."""

    __slots__ = ("dtype",)

    def __init__(self, name: str, code: str, basket_size: int) -> None:
        super().__init__(name, basket_size)
        self.dtype = np.dtype(code).newbyteorder(">")

    def pack(self, value: Any) -> bytes:
        raw, _sizes = self.pack_many([value])
        return raw

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        content, counts = _rows_of(self.name, values)
        data = content.astype(self.dtype).view(np.uint8)
        sizes = 10 + counts * self.dtype.itemsize
        heads = np.zeros((len(counts), 10), dtype=np.uint8)
        heads[:, :4] = ((sizes - 4) | BYTE_COUNT).astype(">u4").view(np.uint8).reshape(-1, 4)
        heads[:, 4:6] = np.full(len(counts), VECTOR_VERSION, ">u2").view(np.uint8).reshape(-1, 2)
        heads[:, 6:] = counts.astype(">u4").view(np.uint8).reshape(-1, 4)
        return _interleaved(heads, data, counts * self.dtype.itemsize), sizes


class TextsColumn(StreamedColumn):
    """A container of strings per entry: byte count, version, how many, then the strings, each
    its length - one byte, or 255 and four - and its bytes, as ``TStreamerSTL`` streams a
    collection of ``std::string`` - measured on the 6.40 oracle's own ``vector<string>``
    branch, byte for byte."""

    __slots__ = ()

    def pack(self, value: Any) -> bytes:
        return self.pack_many([value])[0]

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        bodies = [b"".join(_tstring(str(text)) for text in row) for row in values]
        rows = list(values)
        counts = np.fromiter((len(row) for row in rows), dtype=np.int64, count=len(rows))
        widths = np.fromiter((len(body) for body in bodies), dtype=np.int64, count=len(bodies))
        sizes = 10 + widths
        heads = np.zeros((len(counts), 10), dtype=np.uint8)
        heads[:, :4] = ((sizes - 4) | BYTE_COUNT).astype(">u4").view(np.uint8).reshape(-1, 4)
        heads[:, 4:6] = np.full(len(counts), VECTOR_VERSION, ">u2").view(np.uint8).reshape(-1, 2)
        heads[:, 6:] = counts.astype(">u4").view(np.uint8).reshape(-1, 4)
        data = np.frombuffer(b"".join(bodies), dtype=np.uint8)
        return _interleaved(heads, data, widths), sizes


class PairsColumn(StreamedColumn):
    """A container of pairs per entry, written member-wise as ROOT collects one.

    ``TStreamerSTL`` writes the container's byte count, its version and how many it holds,
    and then **one member of every element at a time** - all the ``first``s, then all the
    ``second``s - which is the same order ``writer._pairs`` gives a vector of pairs inside
    an object.

    ``element`` is the checksum of the class the items are of. The head carries it, as
    ``TBufferFile::WriteVersionMemberWise`` writes a class that has no class version of its
    own: a zero where a version would be, then the checksum - which is what the reader of a
    map takes, where a version it could not match would leave it reading at the wrong place.

    A member that is a class - a map's ``TH1F`` value - is not a number a block can hold:
    each of its values is the record the class streams for itself, so the block is those
    records one after another and the entry's size is measured rather than counted.
    """

    __slots__ = ("members", "held", "itemsize", "element")

    def __init__(self, name: str, members: Any, basket_size: int, element: int) -> None:
        super().__init__(name, basket_size)
        self.members = tuple((one, code) for one, code in members if _numbered(code))
        self.held = tuple((one, code) for one, code in members if not _numbered(code))
        for _member, code in self.held:
            _require_laid_out(code)
        self.itemsize = sum(np.dtype(code).itemsize for _member, code in self.members)
        self.element = int(element)

    def pack(self, value: Any) -> bytes:
        return self.pack_many([value])[0]

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        rows = [list(row) for row in values]
        bodies = [_row_body(row, self.members, self.held) for row in rows]
        sizes = np.asarray([HEAD_BYTES + len(body) for body in bodies], dtype=np.int64)
        pieces = [
            _row_bytes(body, self.element, int(size), len(row))
            for row, body, size in zip(rows, bodies, sizes, strict=True)
        ]
        return b"".join(pieces), sizes


def _require_laid_out(code: str) -> None:
    """A held member of the items a pair holds has to be a shape both sides take: a
    class this writer streams, or a container laid out by its own members - and neither
    a map, which this kit's reader reads only at the top of a branch or as a sequence's
    item, never inside another container, nor a container of numbers anywhere below,
    which no record holds. Writing either would put a shape in the file nothing reads
    back."""
    from .cppstd.containers import is_container_class

    if not is_container_class(code):
        return  # a class: the record it streams is what the member holds
    if code.replace("std::", "").strip().partition("<")[0] in MAPPED:
        raise UnsupportedFeatureError(
            f"a map - {code} - held by the items of a branch here is a shape this kit's "
            f"reader does not take: it reads a map at the top of a branch or as a sequence's "
            f"item, not inside another container; hold the numbers or the classes it holds "
            f"in the outer container instead"
        )
    _require_item(code)  # a sequence: the one member it holds, by the item's own rule


def _require_item(code: str) -> None:
    """The item a nested sequence holds, and an item of that, one level in at a time: a
    class or a laid-out container is taken, and a container of numbers - a run of values
    no record holds - is refused wherever it sits below the top."""
    from .cppstd.containers import is_container_class

    if not is_container_class(code):
        return
    members = nested_members(code)
    if members is None:
        _refuse_unlaid_numbers(code)
    for _name, one in members:
        _require_item(one)


def _refuse_unlaid_numbers(code: str) -> NoReturn:
    """The refusal a container whose members cannot be laid out gets: this writer lays out
    the items a nested container holds by their members - a pair's two, a class's one -
    and numbers have none."""
    raise UnsupportedFeatureError(
        f"a container of numbers - {code} - held by the items of a branch here has no "
        f"members of its own to lay out: give the branch the {code} itself, or hold "
        f"classes or pairs in the outer container instead"
    )


def _row_bytes(body: bytes, element: int, size: int, count: int) -> bytes:
    """One entry: the container's head, then the members' values across every element."""
    head = struct.pack(">IHHII", (size - 4) | BYTE_COUNT, VECTOR_VERSION | MEMBER_WISE, 0,
                       element, count)
    return head + body


def _row_body(row: list[Any], members: Any, held: Any) -> bytes:
    """One entry's members: every number's values across every element, then the bytes
    each held member's values are.

    A member that is a class - a map's ``TH1F`` value - has sizes of its own, so it is not a
    number a block holds: each of its values is the record the class streams for itself,
    written one after another the way a member-wise block collects them. A member that is a
    container - a map of a ``vector<TH1F>`` - is the entry its own whole branch would take,
    which is the shape the reader of a nested item reads it by.
    """
    body = b"".join(
        np.asarray([getattr(one, member) for one in row], dtype=code)
        .astype(np.dtype(code).newbyteorder(">"))
        .tobytes()
        for member, code in members
    )
    return body + b"".join(
        held_bytes(code, getattr(one, member)) for one in row for member, code in held
    )


def record_bytes(value: Any) -> bytes:
    """The record one object of a class streams for itself: what a member of a container of
    classes holds. A pyroot wrapper is unwrapped to the engine object it stands for, which
    is the thing the writer streams."""
    from .writer import object_payload

    return object_payload(getattr(value, "_xrd", value))[1]


#: The containers whose items are a key and a value, which a nested container may be.
MAPPED = frozenset({"map", "multimap", "unordered_map", "unordered_multimap"})


def nested_members(spelled: str) -> tuple[tuple[str, str], ...] | None:
    """The members one nested container's own entry is laid out by, from its spelling.

    A container a branch holds as an item is written the way its own whole branch would
    write it - a map as its pairs' members, a sequence as its one class's records - so the
    members its own column lays them out by have to be read out of the spelling the address
    named, before a single entry exists: ``map<int,TH1F>`` is a ``first`` of ``int`` and a
    ``second`` of ``TH1F``, and ``list<TH1F>`` is the one class a ``RecordsColumn`` writes.

    ``None`` for a spelling that is no standard container, or one whose members are
    neither numbers, classes this writer streams, nor containers of their own - and for a
    sequence of numbers, whose own entry is a run of values no record holds: the nested
    arm is for containers whose items carry a size of their own.
    """
    from .cppstd.containers import is_container_class

    head, angle, rest = spelled.replace("std::", "").strip().partition("<")
    if not angle or not rest.endswith(">") or not is_container_class(spelled):
        return None
    parts = _spelled_parts(rest[:-1])
    if len(parts) != (2 if head in MAPPED else 1):
        return None
    codes = _codes_of(parts)
    if codes is None:
        return None
    return _members_laid_out(head, codes)


def _codes_of(parts: list[str]) -> tuple[str, ...] | None:
    """Each argument's code, or ``None`` where one has none a record holds."""
    codes = tuple(_nested_code(one) for one in parts)
    if any(code is None for code in codes):
        return None
    return tuple(str(code) for code in codes)


def _members_laid_out(head: str, codes: tuple[str, ...]) -> tuple[tuple[str, str], ...] | None:
    """The members a nested container's items are laid out by: a map's pair, or the one
    class a sequence holds - a sequence of numbers being no record, refused here."""
    laid = tuple(str(code) for code in codes)
    if head in MAPPED:
        return (("first", laid[0]), ("second", laid[1]))
    if any(_numbered(code) for code in laid):
        return None
    return ((ITEM, laid[0]),)


def _spelled_parts(inside: str) -> list[str]:
    """The arguments of a template spelling, split at the commas its own brackets do not hold."""
    parts: list[str] = []
    depth, start = 0, 0
    for at, one in enumerate(inside):
        if one == "<":
            depth += 1
        elif one == ">":
            depth -= 1
        elif one == "," and depth == 0:
            parts.append(inside[start:at].strip())
            start = at + 1
    parts.append(inside[start:].strip())
    return parts


def _nested_code(spelled: str) -> str | None:
    """The code one member of a nested container is: a number's :mod:`array` code, the name
    of a class this writer streams, or the spelling of a container of its own."""
    from .cppstd.containers import is_container_class
    from .cppstd.objects import DTYPES
    from .winfo import INFOS

    found = DTYPES.get(spelled)
    if found is not None:
        return str(np.dtype(found).char)
    if spelled in INFOS or is_container_class(spelled):
        return spelled
    return None


def held_bytes(code: str, value: Any) -> bytes:
    """The bytes one held member's value is: the record its class streams - or, for a member
    that is a container, the entry its own whole branch would take, laid out by the members
    its spelling names and read back by the same shapes the reader of a nested item has."""
    from .cppstd.containers import is_container_class

    if not is_container_class(code):
        return record_bytes(value)
    return _nested_column(code).pack(value)


def _nested_column(code: str) -> StreamedColumn:
    """The column one nested container's own entry is, built once from its spelling. Its
    members the caller has already required laid out: the pair gate at the column build
    refused what no record holds."""
    from typing import cast

    from .wbranch import element_of

    members = cast("tuple[tuple[str, str], ...]", nested_members(code))
    if len(members) == 1:
        return RecordsColumn(code, 0, members[0][1])
    return PairsColumn(code, members, 0, element_of(members, code).checksum)


#: The name of the one member a container of one class's objects is: the item itself, which
#: no attribute of it names - so no name does, and the column writes each item whole.
ITEM = ""


def _numbered(code: str) -> bool:
    """Whether a member's code is the :mod:`array` code of a number, rather than the name of
    the class a member that is an object holds."""
    try:
        np.dtype(code)
    except (TypeError, ValueError):
        return False
    return True


class RecordsColumn(StreamedColumn):
    """A container of one class's objects per entry: its head, then each item's record.

    A class that streams itself - a ``TH1F`` is one - carries sizes no row of numbers can
    hold, so the container is written the way its own key is: how many it holds and then one
    record per item, with no member-wise bit and no checksum in front, which is the shape
    the reader of a whole container of such objects takes. A container whose items are
    containers - a ``vector`` of maps - takes the same head with each item the entry its
    own whole branch would be, so both sides of a nesting are the one shape.
    """

    __slots__ = ("code",)

    def __init__(self, name: str, basket_size: int, code: str = "") -> None:
        super().__init__(name, basket_size)
        #: The one member's code: the class its items are, or the spelling of a container.
        self.code = code

    def pack(self, value: Any) -> bytes:
        return self.pack_many([value])[0]

    def pack_many(self, values: Any) -> tuple[bytes, np.ndarray[Any, Any]]:
        rows = [list(row) for row in values]
        bodies = [[held_bytes(self.code, one) for one in row] for row in rows]
        sizes = np.asarray(
            [COUNTED_HEAD_BYTES + sum(map(len, body)) for body in bodies], dtype=np.int64
        )
        pieces = [
            struct.pack(">IHI", (size - 4) | BYTE_COUNT, VECTOR_VERSION, len(row))
            + b"".join(body)
            for row, body, size in zip(rows, bodies, sizes, strict=True)
        ]
        return b"".join(pieces), sizes


def _interleaved(heads: np.ndarray[Any, Any], data: np.ndarray[Any, Any], lengths: Any) -> bytes:
    """Each entry's header and then its values, for every entry, in one pass."""
    starts = np.cumsum(lengths) - lengths
    out = np.empty(heads.size + data.size, dtype=np.uint8)
    begins = np.arange(len(lengths)) * heads.shape[1] + starts
    out[(begins[:, None] + np.arange(heads.shape[1])).reshape(-1)] = heads.reshape(-1)
    mask = np.ones(len(out), dtype=bool)
    mask[(begins[:, None] + np.arange(heads.shape[1])).reshape(-1)] = False
    out[mask] = data
    return bytes(out.tobytes())
