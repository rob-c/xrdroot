"""Branches of C++ objects: ``TBranchElement`` and ``TBranchObject``, laid out as ROOT lays them.

A tree's object branch is one of a handful of shapes, each written here as
ROOT 6 writes it (``tests/data/object-branches-6.40.root`` holds one of every
kind, and each record is held to it field by field):

- a ``std::vector`` of numbers, or a whole object streamed by its class's
  streamer - a ``TBranchElement`` of ``fID`` -1 whose every entry is the
  object's bytes, its byte count and version in front, with a table of
  where each entry begins;
- an object of a class that streams itself its own way, unsplit - a
  ``TBranchObject``, every entry the class name and then the object;
- an object split member by member - a ``TBranchElement`` of ``fID`` -2
  holding no baskets of its own, a branch under it for each member (``fID``
  the member's place in the class, ``fStreamerType`` its type), and under a
  member that is itself an object a branch of ``fType`` 2 for it, with one
  branch per member of that;
- a ``std::vector`` of objects split as a collection - a ``TBranchElement``
  of ``fType`` 4 whose baskets hold how many objects each entry has, and a
  branch of ``fType`` 41 for each member, its rows that long;
- a ``TClonesArray`` split the same way - ``fType`` 3 and 31 - whose objects'
  ``TObject`` part is split into ``fUniqueID`` and ``fBits`` too, and whose
  ``TString`` members are rows of strings.

The numbers in a member's baskets are big-endian, packed by
:mod:`.wpacking` when the member is a ``Double32_t`` or ``Float16_t``.
Everything here is a branch-writer: :meth:`write` puts its record into the
tree's, :meth:`leaves` names what the tree's list of leaves points at, and
:meth:`columns` hands the tree the columns whose baskets it fills.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from .buffer import MAP_OFFSET
from .errors import UnsupportedFeatureError
from .wclasses import OBJECT, STL, Layout, Member, _mixed, harvested
from .wcolumns import (
    BitsRows,
    CountColumn,
    MemberColumn,
    MemberRows,
    PairsColumn,
    RecordsColumn,
    StreamedColumn,
    StringRows,
    TextsColumn,
    VectorColumn,
    _numbered,
    nested_members,
)
from .winfo import INFOS
from .wmeasure import Measuring, basket_slots, file_named, version
from .wobjects import IGNORED
from .wpacking import BASIC
from .writer import BITS, WBuffer, layout_of

__all__ = [
    "Spec",
    "Vector",
    "Whole",
    "Split",
    "Collection",
    "SplitClones",
    "LeafRefs",
    "column_keys",
    "clones_members",
]

#: The record versions written here: the 6.08 ``TBranchElement`` and ``TLeafElement``,
#: and the ``TBranchObject`` and ``TLeafObject`` the donors of :mod:`.winfo` have.
ELEMENT_VERSION = 10
LEAF_ELEMENT_VERSION = 1
OBJECT_VERSION = 1
LEAF_OBJECT_VERSION = 4
#: The versions of the records a leaf and a branch are built on, as :mod:`.wtree` writes them.
LEAF_VERSION = 2
BRANCH_VERSION = 13
OBJARRAY_VERSION = 3
ATTRIBUTE_VERSION = 2
#: How many basket slots a branch declares room for, as ROOT's does.
MIN_BASKETS = 10
#: What ROOT's ``TBranch`` constructor gives a branch that will hold no baskets: room
#: for a thousand entries' places, which a branch with baskets shrinks to fit.
NODE_OFFSET_LEN = 1000
#: The fill style every ``TBranch`` ROOT 6 makes carries.
FILL_STYLE = 1001
#: The bits ROOT 6.40's own branches of objects carry beyond every object's, kind by kind,
#: as the donor's do: a member or a vector of numbers, the top of a split object or of a
#: collection, a whole object, and a ``TBranchObject``.
ELEMENT_BITS, SPLIT_BITS, WHOLE_BITS, OBJECT_BITS = 0x500000, 0x520000, 0x101000, 0x408000


class ElementInfo(NamedTuple):
    """What a ``TBranchElement`` says beyond its ``TBranch``: whose member it is, and how."""

    classname: str
    parent: str
    clones: str
    checksum: int
    version: int
    fid: int
    btype: int
    stype: int
    maximum: int = 0
    #: The branch counting this one's rows - a split collection's, for its members - which
    #: is streamed before it, so this is a reference back to it.
    count: Any = None
    #: The branch counting the numbers each of those rows holds, for an array in a collection's
    #: objects: ``Double32_t *fPointValue; //[fNsp]`` of every track.
    inner: Any = None

    def write(self, buf: WBuffer, refs: LeafRefs) -> None:
        buf.string(self.classname)
        buf.string(self.parent)
        buf.string(self.clones)
        buf.u32(self.checksum)
        buf.i16(abs(self.version))  # a foreign class is of version -1, and ROOT says 1
        for value in (self.fid, self.btype, self.stype, self.maximum):
            buf.i32(value)
        refs.pointer(buf, self.count)  # fBranchCount
        refs.pointer(buf, self.inner)  # fBranchCount2


class LeafRefs:
    """Where each leaf and branch landed in the tree's record, so a pointer to one can say so.

    ROOT streams an object the first time anything points at it - a counted
    leaf's ``fLeafCount`` before the counter's own branch has listed it -
    and every pointer after that is a reference back to that place. It also
    carries what every branch of the tree says alike: how many entries it
    holds, and how the file compresses.
    """

    def __init__(self, origin: int, entries: int = 0, compress: int = 0) -> None:
        self.origin = origin
        self.entries, self.compress = entries, compress
        self.places: dict[int, int] = {}

    def pointer(self, buf: WBuffer, thing: Any) -> None:
        """A pointer to ``thing``: none, a reference back, or the thing itself, streamed here."""
        if thing is None:
            buf.u32(0)
            return
        place = self.places.get(id(thing))
        if place is None:
            thing.write(buf, self)
            return
        buf.u32(self.origin + place + MAP_OFFSET)

    def ref(self, leaf: Any) -> int:
        """What the tree's list of leaves holds for ``leaf``, once it has been written."""
        return self.origin + self.places[id(leaf)] + MAP_OFFSET


class ElementLeaf:
    """A ``TLeafElement``: what one branch of an object holds, by its ``fID`` and ``fType``."""

    def __init__(
        self,
        name: str,
        title: str,
        lentype: int,
        fid: int,
        ftype: int,
        count: Any = None,
        typename: str = "",
        length: int = 1,
        ranged: bool = False,
        counted: str = "",
    ) -> None:
        self.name, self.title, self.lentype = name, title, lentype
        #: ``fIsRange``: it counts the objects of a collection that is a member.
        self.ranged = ranged
        #: An array's name and what counts its numbers, ``fPointValue[fNsp]``, where the title
        #: says instead what counts the objects holding one.
        self.counted = counted or title
        self.fid, self.ftype, self.count = fid, ftype, count
        #: The member's class when the member is a whole object of its own - ``TRef`` - which
        #: ``TLeafElement::GetTypeName`` says of it. The branch's record cannot: ROOT writes
        #: the class that *owns* the member there, so the name is kept beside it, unwritten.
        self.typename = typename
        #: ``fLen``: one value, or a fixed array's N - ``UShort_t fEventTime[3]`` - per object.
        self.length = length

    def write(self, buf: WBuffer, refs: LeafRefs) -> None:
        at = buf.tag("TLeafElement")
        refs.places[id(self)] = at
        outer = buf.start(LEAF_ELEMENT_VERSION)
        inner = buf.start(LEAF_VERSION)
        buf.named(self.name, self.title)
        buf.i32(self.length)
        buf.i32(self.lentype)
        buf.i32(0)  # fOffset
        # fIsRange: an array's leaf is as long as this one says. ``TLeaf::GetLeafCounter`` marks
        # the one it finds by the bare name in the array's title, which a dotted one is not.
        buf.u8(int(self.ranged or (self.ftype == COUNTER and "." not in self.name)))
        buf.u8(int(_unsigned(self.ftype)))
        refs.pointer(buf, self.count)
        buf.end(inner)
        buf.i32(self.fid)
        buf.i32(self.ftype)
        buf.end(outer)
        buf.end(at)


#: The streamer types ``TLeafElement``'s constructor calls unsigned - ``kUChar`` to ``kULong``
#: and ``kULong64`` - once a fixed array's ``kOffsetL`` is taken off; ``kBits`` is not one.
UNSIGNED_TYPES = frozenset({11, 12, 13, 14, 17})
#: ``kOffsetL`` and ``kOffsetP``, which a fixed and a counted array's streamer type carry on
#: top of their numbers' type.
OFFSET_L, OFFSET_P = 20, 40
#: ``kCounter``: the ``Int_t`` a counted array's ``//[n]`` names.
COUNTER = 6


def _unsigned(stype: int) -> bool:
    """Does ``TLeafElement`` mark a leaf of this streamer type ``fIsUnsigned``? Only one of
    numbers is - ``kObject`` and above are not - once an array's offset is taken off."""
    bare = stype - OFFSET_P if stype > OFFSET_P else stype - OFFSET_L if stype > OFFSET_L else stype
    return bare in UNSIGNED_TYPES and stype < OBJECT


class ObjectLeaf:
    """A ``TLeafObject``: the leaf of a ``TBranchObject``, titled with the object's class."""

    #: A ``TLeafObject`` is titled with its class rather than typed by a member's.
    typename = ""

    def __init__(self, name: str, classname: str) -> None:
        self.name, self.classname = name, classname

    def write(self, buf: WBuffer, refs: LeafRefs) -> None:
        at = buf.tag("TLeafObject")
        refs.places[id(self)] = at
        outer = buf.start(LEAF_OBJECT_VERSION)
        inner = buf.start(LEAF_VERSION)
        buf.named(self.name, self.classname)
        for value in (1, 4, 0):  # fLen, fLenType - a pointer's four bytes - and fOffset
            buf.i32(value)
        buf.u8(0)  # fIsRange
        buf.u8(0)  # fIsUnsigned
        buf.u32(0)  # fLeafCount
        buf.end(inner)
        buf.u8(1)  # fVirtual: each entry names its class, as ROOT's always do here
        buf.end(outer)
        buf.end(at)


class NoBaskets:
    """What a branch holding nothing of its own reports in place of baskets."""

    tot_bytes = zip_bytes = 0
    offset_len = NODE_OFFSET_LEN
    file_name, home = "", None

    def __init__(self, basket_size: int) -> None:
        self.basket_size = basket_size
        self.seeks: list[int] = []
        self.sizes: list[int] = []
        self.starts = [0]

    @property
    def entry_offset_len(self) -> int:
        return self.offset_len


class Room(NamedTuple):
    """The room a branch keeps for its entries: the bytes of a basket, and how many entries a
    basket's table of where they begin starts with, nought for a branch with no such table."""

    size: int
    offsets: int


class Idle(NoBaskets):
    """A branch with a leaf of its own that no entry ever filled: its entries are none, however
    many the tree has."""

    offset_len = 0


def streamed_size(
    branch: Branch, entries: int, held: bool, basket_key: Callable[[str], int] | None = None
) -> int:
    """How long ROOT streams this branch on its own: what ``Print`` counts beyond its baskets -
    and, given ``basket_key``, the baskets still filling of a tree being filled with it."""
    buf = Measuring(held, basket_key=basket_key)
    # The branch itself is streamed by its TBranch part alone, with no place of its own in
    # the buffer: a branch under it pointing at it, as a collection's members point at what
    # counts them, streams it again, whole, where the pointer is - and so ROOT counts it twice.
    tbranch(buf, branch, LeafRefs(0, entries))
    return len(buf.data)


def _objarray(buf: WBuffer, count: int) -> int:
    index = buf.start(OBJARRAY_VERSION)
    buf.tobject()
    buf.string("")
    buf.i32(count)
    buf.i32(0)  # the lower bound
    return index


def _table(buf: WBuffer, values: list[int], width: int, code: str) -> None:
    buf.u8(1)
    buf.raw(struct.pack(f">{width}{code}", *values, *([0] * (width - len(values)))))


def tbranch(buf: WBuffer, branch: Branch, refs: LeafRefs) -> None:
    """The ``TBranch`` part of a branch, its branches and leaves streamed inside it."""
    index = buf.start(version(buf, "TBranch", BRANCH_VERSION))
    buf.named(branch.name, branch.title, BITS | branch.bits)
    fill = buf.start(ATTRIBUTE_VERSION)
    buf.i16(0)  # fFillColor
    buf.i16(FILL_STYLE)
    buf.end(fill)
    _counts(buf, branch, refs)
    for kids in (branch.children, branch.own):  # fBranches, then fLeaves
        listed = _objarray(buf, len(kids))
        for kid in kids:
            refs.pointer(buf, kid)  # one already streamed is a reference back to it
        buf.end(listed)
    _baskets(buf, branch.baskets)
    buf.string(file_named(buf, branch.baskets))
    buf.end(index)


def _counts(buf: WBuffer, branch: Branch, refs: LeafRefs) -> None:
    """A branch's sizes and counts, from its compression to how many bytes it zipped to."""
    baskets = branch.baskets
    node = isinstance(baskets, NoBaskets)
    written = len(baskets.seeks)
    for value in (refs.compress, baskets.basket_size, baskets.entry_offset_len, written):
        buf.i32(value)
    buf.i64(0 if node else refs.entries)  # fEntryNumber: a node fills nothing of its own
    buf.features()
    buf.i32(0)  # fOffset
    buf.i32(max(MIN_BASKETS, written + 1))  # fMaxBaskets
    buf.i32(branch.split)
    entries = 0 if isinstance(baskets, Idle) else refs.entries
    for count in (entries, 0, baskets.tot_bytes, baskets.zip_bytes):
        buf.i64(count)  # fEntries, fFirstEntry, fTotBytes, fZipBytes


def _baskets(buf: WBuffer, baskets: Any) -> None:
    """The branch's baskets - all on file, none in here - and its tables of them."""
    written = len(baskets.seeks)
    width = max(MIN_BASKETS, written + 1)
    slots = 0 if isinstance(baskets, NoBaskets) else written + 1
    if isinstance(buf, Measuring) and not buf.held:
        slots = 0  # a tree read from a file holds none of its baskets' places at all
    held = _objarray(buf, slots)
    basket_slots(buf, baskets, slots)
    buf.end(held)
    _table(buf, baskets.sizes, width, "i")  # fBasketBytes
    _table(buf, baskets.starts, width, "q")  # fBasketEntry
    _table(buf, baskets.seeks, width, "q")  # fBasketSeek


class Branch:
    """One branch of an object, and the branches under it: a ``TBranchElement``.

    ``baskets`` is the column whose baskets it fills, or :class:`NoBaskets`
    for one that only holds the branches under it; ``own`` is its leaves.
    """

    kind = "TBranchElement"

    def __init__(
        self,
        name: str,
        title: str,
        split: int,
        baskets: Any,
        own: list[Any],
        info: ElementInfo,
        children: list[Branch] | None = None,
        flags: int | None = None,
    ) -> None:
        self.name, self.title, self.split = name, title, split
        self.baskets, self.own, self.info = baskets, own, info
        self.children = children or []
        #: The bits the branch carries when whoever made it worked them out as ROOT does -
        #: ``kBranchObject`` or ``kBranchAny`` by its class - rather than by its kind alone.
        self.flags = flags

    @property
    def bits(self) -> int:
        """The bits ROOT's own branch of this kind carries beyond every object's."""
        if self.flags is not None:
            return self.flags
        from .cppstd.containers import is_container_class

        info = self.info
        if info.fid == TOP or info.btype == COLLECTION:
            return SPLIT_BITS
        if info.fid == WHOLE and not is_container_class(info.classname):
            return WHOLE_BITS
        return ELEMENT_BITS

    def write(self, buf: WBuffer, refs: LeafRefs) -> None:
        at = buf.tag(self.kind)
        refs.places[id(self)] = at  # where the branches under it find what counts them
        self._members(buf, refs)
        buf.end(at)

    def _members(self, buf: WBuffer, refs: LeafRefs) -> None:
        index = buf.start(ELEMENT_VERSION)
        tbranch(buf, self, refs)
        self.info.write(buf, refs)
        buf.end(index)

    def alone(self, origin: int, entries: int, compress: int) -> bytes:
        """The branch as a record of its own, behind a key ``origin`` bytes long."""
        buf = WBuffer(origin)
        buf.backrefs = True
        self._members(buf, LeafRefs(0, entries, compress))
        return bytes(buf.data)

    def walk(self) -> Iterator[Branch]:
        """This branch, and every branch under it."""
        yield self
        for child in self.children:
            yield from child.walk()

    def leaves(self) -> list[Any]:
        """Every leaf here and under here, in the order the tree's list has them."""
        return [*self.own, *(leaf for child in self.children for leaf in child.leaves())]

    def columns(self) -> list[Any]:
        """Every column here and under here whose baskets go on file."""
        mine = [] if isinstance(self.baskets, NoBaskets) else [self.baskets]
        return [*mine, *(column for child in self.children for column in child.columns())]


class ObjectBranch(Branch):
    """A ``TBranchObject``: whole objects of a class that streams itself its own way."""

    kind = "TBranchObject"

    @property
    def bits(self) -> int:
        return OBJECT_BITS

    def write(self, buf: WBuffer, refs: LeafRefs) -> None:
        at = buf.tag(self.kind)
        index = buf.start(OBJECT_VERSION)
        tbranch(buf, self, refs)
        buf.string(self.info.classname)
        buf.end(index)
        buf.end(at)


class CollectionBranch(Branch):
    """The top of a split collection, whose ``fMaximum`` is the most objects an entry held - or
    the member that counts an array's numbers, whose ``fMaximum`` is the most it said."""

    def write(self, buf: WBuffer, refs: LeafRefs) -> None:
        self.info = self.info._replace(maximum=self.baskets.maximum)
        super().write(buf, refs)


# -- what a tree is told a branch of objects is ----------------------------------------

#: ``TBranchElement``'s ``fID`` for the top of a split object, and for no member at all.
TOP, WHOLE = -2, -1
#: ``fType``: a member or a whole object, an object member split, a split collection
#: and one member of every object in it, and a whole object of a self-streaming class.
MEMBER, OBJECT_MEMBER, COLLECTION, COLLECTION_MEMBER, CUSTOM = 0, 2, 4, 41, -1
#: ``fStreamerType`` for a whole object, and for an object member split.
NOT_A_MEMBER, OBJECT_ANY = -1, 62
#: The version the dictionary gives every ``std::vector``.
VECTOR_CLASS_VERSION = 6
#: The C++ name of the numbers each :mod:`array` type code is.
#: The codes ``CXX`` has no C++ spelling for: a ``long`` is a platform width of its own.
_SPELLED = {"l": "long", "L": "unsigned long"}

CXX = {
    "b": "char",
    "B": "unsigned char",
    "h": "short",
    "H": "unsigned short",
    "i": "int",
    "I": "unsigned int",
    "q": "Long64_t",
    "Q": "ULong64_t",
    "f": "float",
    "d": "double",
    "?": "bool",
}


def find_counters(top: Branch, before: Iterable[str] = ()) -> None:
    """What ``TLeaf``'s constructor makes of each counted array's leaf, ``in.dd[k]``.

    It looks for the counter by its bare name, ``k``, among the leaves the tree has so far -
    ``before``, those of the branches made earlier, and this branch's own. Finding none, it
    leaves the array's leaf named with its brackets and of length -1, and ROOT's files have
    it so: the branch is what points at ``in.k``.
    """
    found = set(before)
    for leaf in top.leaves():
        if OFFSET_P < getattr(leaf, "ftype", 0) < OFFSET_P + OFFSET_L:
            if leaf.counted.partition("[")[2].rstrip("]") not in found:
                leaf.name, leaf.length = leaf.counted, -1
        found.add(leaf.name)


def column_keys(name: str, branch: Branch) -> list[str]:
    """What a tree calls each column a branch fills: the branch's own by its name, those
    under it by both names with a NUL between - which no branch's name holds - so two
    objects of one class cannot clash."""
    return [c.name if c is branch.baskets else f"{name}\0{c.name}" for c in branch.columns()]


def _collection_info(classname: str, clones: str, btype: int) -> ElementInfo:
    """A ``std::vector``'s element: its checksum is its name's, as ROOT 6.08's was."""
    checksum = _mixed(0, classname)
    return ElementInfo(
        classname, "", clones, checksum, VECTOR_CLASS_VERSION, WHOLE, btype, NOT_A_MEMBER
    )


@dataclass(frozen=True, kw_only=True)
class Spec:
    """What every kind of object branch is told: its split level, and its baskets' size
    when it is not the tree's - ``TTree::Branch``'s ``splitlevel`` and ``bufsize``. ``rooms``
    is the room of each branch, by its name, for a clone, whose branches keep that of the
    branches they copy."""

    split: int = 99
    basket_size: int | None = None
    rooms: Mapping[str, Room] = field(default_factory=dict)

    def build(self, name: str, basket_size: int) -> Branch:  # pragma: no cover - each has one
        """The branch, and the columns under it, a tree of baskets this size writes."""
        raise NotImplementedError

    def classes(self) -> tuple[str, ...]:
        """The classes the file has to describe for this branch to be read."""
        return ("TBranchElement", "TLeafElement")

    def declared(self) -> tuple[Any, ...]:
        """The macro's classes among them, described from their declarations."""
        return ()

    def _roomed(self, made: Branch) -> Branch:
        """The branch, it and those under it given the rooms this was told of."""
        for branch in (one for one in made.walk() if one.name in self.rooms):
            room, baskets = self.rooms[branch.name], branch.baskets
            baskets.basket_size = room.size
            if hasattr(baskets, "offset_len"):
                baskets.offset_len = room.offsets
        return made

    def _size(self, given: int) -> int:
        return self.basket_size or given


@dataclass(frozen=True)
class Vector(Spec):
    """A container of numbers per entry, of the :mod:`array` type ``code``.

    ``classname`` is the container's own C++ spelling when the address it was branched from
    knows it - ``list<double>``, ``set<int>`` - else the ``std::vector`` of ``code``: a
    branch's record names the container it was branched from, not the one ROOT writes most.
    """

    code: str
    classname: str = ""

    def build(self, name: str, basket_size: int) -> Branch:
        column = VectorColumn(name, self.code, self._size(basket_size))
        info = _collection_info(self.classname or f"vector<{CXX[self.code]}>", "", MEMBER)
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return Branch(name, name, self.split, column, [leaf], info)


@dataclass(frozen=True)
class Texts(Spec):
    """A container of strings per entry, whole whatever the branch's split level: ROOT cannot
    split one - its own ``vector<string>`` branch at level 99 is the same single branch of a
    collection - so each entry is the container as ``TStreamerSTL`` streams it.

    ``classname`` is the container's own C++ spelling - ``vector<string>``, ``set<string>`` -
    the name the branch's record and its leaf's type both carry.
    """

    classname: str = ""

    def build(self, name: str, basket_size: int) -> Branch:
        column = TextsColumn(name, self._size(basket_size))
        info = _collection_info(self.classname or "vector<string>", "", MEMBER)
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return Branch(name, name, self.split, column, [leaf], info)


@dataclass(frozen=True)
class Pairs(Spec):
    """A container of pairs per entry, its rows laid out member-wise.

    ``classname`` is the container's own C++ spelling when the address it was branched from
    knows it - ``map<int,double>``, ``forward_list<complex<double> >`` - and empty for the
    ``std::vector<std::pair<A,B>>`` a pair's members spell on their own.
    """

    members: tuple[tuple[str, str], ...]
    classname: str = ""

    def build(self, name: str, basket_size: int) -> Branch:
        spelled = self.classname or _pairs_spelled(self.members)
        column = _column_of(name, self.members, self._size(basket_size), spelled)
        info = _collection_info(spelled, "", MEMBER)
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return Branch(name, name, self.split, column, [leaf], info)

    def classes(self) -> tuple[str, ...]:
        """The classes the file has to describe for this branch to be read: the ones the
        records of its held members' objects reach, beside the branch's own.

        A held member that is a container reaches the classes its own items do - a map of a
        ``vector<TH1F>`` reaches the histograms the vector holds - which is the same chain
        its own branch would name.
        """
        chain: list[str] = []
        for _member, code in self.members:
            if not _numbered(code):
                chain += [name for name in _reached(code) if name not in chain]
        return (*super().classes(), *chain)

    def declared(self) -> tuple[Any, ...]:
        # The class the items are of, described in the file: ROOT's reader of a container
        # written member-wise looks the content class up by the checksum the head carries,
        # and finds it among the file's own records - a file without it ROOT reads as a
        # count it cannot say the length of, which is what the 6.40 oracle does with a
        # branch of pairs it was given no description for. A container of one class's
        # objects has no pair to describe: the class is ROOT's own, which ``classes`` names.
        # A container whose items are containers describes the pair a nested map's own
        # member-wise head carries, and nothing for a nested sequence, whose plain head
        # carries no checksum at all.
        if len(self.members) == 1:
            inner = nested_members(self.members[0][1])
            if inner is None or len(inner) == 1:
                return ()
            return (element_of(inner, self.members[0][1]),)
        return (element_of(self.members, self.classname),)


def _column_of(
    name: str, members: tuple[tuple[str, str], ...], basket_size: int, spelled: str = ""
) -> PairsColumn | RecordsColumn:
    """The column a container of these members is: the member-wise rows of a pair of them,
    or - when the one member is a class, or a container of its own - each item the record
    that class streams, or the entry its own whole branch would take."""
    if len(members) == 1:
        return RecordsColumn(name, basket_size, members[0][1])
    return PairsColumn(name, members, basket_size, element_of(members, spelled).checksum)


def element_of(members: tuple[tuple[str, str], ...], spelled: str = "") -> Layout:
    """The class a container of these members holds an item of - a ``std::pair`` of the two,
    or the ``std::complex`` its ``_real`` and ``_imag`` are - as a file has to describe it.

    Measured on the 6.40 oracle, this is the description ROOT's own dictionary gives both:
    ``pair<int,double>`` v1 checksum 3270786586 and ``complex<double>`` v1 3676533153, which
    :func:`~xrdroot.wclasses.checksum` reproduces from exactly these members - and that
    checksum is also what the member-wise head a whole container writes in front of its
    rows carries, as ``TBufferFile::WriteVersionMemberWise`` writes it for a class that
    has no class version of its own.

    ``spelled`` is the container's own C++ spelling, and the pair is named by its own
    text when it names a map - ``pair<long,TH1F>`` for a ``map<long,TH1F>`` - because that
    is the name the reader derives from the same spelling; the members' canonical spellings
    otherwise, which are the names a pair a leaf list spells is looked up by.
    """
    from .wclasses import checksum

    names = tuple(member for member, _ in members)
    kinds = tuple(_streamer_kind(code) for _, code in members)
    if names[0] == "_0":
        name = "tuple<" + ",".join(kind[1] for kind in kinds) + ">"
    elif names == ("first", "second"):
        name = _pair_name(spelled) or f"pair<{kinds[0][1]},{kinds[1][1]}>"
    else:
        assert names == ("_real", "_imag"), members
        name = f"complex<{kinds[0][1]}>"
    rows = tuple(
        Member(member, kind[0], kind[1], "", kind[2], _stl_extras(kind[1]))
        for member, kind in zip(names, kinds, strict=True)
    )  # fmt: skip
    made = Layout(name, 1, 0, rows)
    return Layout(name, 1, checksum(name, made.elements()), rows)


def _pair_name(spelled: str) -> str:
    """The pair a map's items are, named by the map's own spelling of them - or nothing
    for a spelling that is no map, whose pair the members' own spellings name."""
    head, angle, rest = spelled.replace("std::", "").strip().partition("<")
    if not angle or not rest.endswith(">"):
        return ""
    if head not in ("map", "multimap", "unordered_map", "unordered_multimap"):
        return ""
    return f"pair<{rest[:-1]}>"


def _stl_extras(spelled: str) -> tuple[int, ...]:
    """The two words a ``TStreamerSTL`` element's record carries: the container's kind and
    its content's type, as ROOT's ``ESTLType`` and ``EDataType`` number them.

    A number's content is the streamer type it reads as, a class is the object it is held
    by value as, and a container of its own is the STL type again. Nothing reads these back
    but the record that carries them, so the one rule is that they are the words the same
    spelling always gives.
    """
    from .cppstd.containers import is_container_class
    from .wcolumns import nested_members
    from .wdeclared import STL_KINDS

    if not is_container_class(spelled):
        return ()
    head, _angle, _rest = spelled.replace("std::", "").strip().partition("<")
    inner = nested_members(spelled) or ()
    code = inner[-1][1] if inner else ""
    content = STL if is_container_class(code) else OBJECT
    return (STL_KINDS.get(head, STL), content)


def _reached(code: str) -> list[str]:
    """The classes a held member's values reach: the class's own chain - or, for a member
    that is a container, the ones its own items reach, which is the chain its own branch
    would name. A spelling that is neither is the caller's to refuse."""
    from .cppstd.containers import is_container_class

    if not is_container_class(code):
        return _held(code)
    inner = nested_members(code) or ()
    found: list[str] = []
    for _name, one in inner:
        if not _numbered(one):
            found += [name for name in _reached(one) if name not in found]
    return found


def _streamer_kind(code: str) -> tuple[int, str, int]:
    """The streamer type, spelling and width of the numbers an :mod:`array` code names.

    Only the key that is the streamer's own spelling is taken - ``Long64_t``, not the
    ``long long`` that spells the same numbers - because that is the name a member's
    element carries, and so the one in its class's checksum. The platform's own eight-byte
    code - ``l``, which :mod:`array` gives a ``long`` and a pair member keeps - is spelled
    ``q`` first, as this kit spells every eight-byte integer
    (:data:`~xrdroot.pyroot.trees.tree.PLATFORM`); where a code still spells more than one
    streamer type - ``q`` is ``long`` and ``Long64_t`` alike - the last of them wins, which
    is the ``Long64_t``.

    A code that names a container is a ``TStreamerSTL`` of it, which is the element ROOT's
    own pair dictionary gives a member that is one.
    """
    from .cppstd.containers import is_container_class
    from .interp import BASIC
    from .wclasses import TYPES

    if code == "?":
        return TYPES["bool"]
    if is_container_class(code):
        return (STL, code, 24)
    code = {"l": "q", "L": "Q"}.get(code, code)
    found = None
    for spelled, entry in TYPES.items():
        if spelled != entry[1]:
            continue  # an alias of one already taken
        if entry[0] in BASIC and BASIC[entry[0]].typecode == code:
            found = entry
    if found is None:
        # A member that is a class - a map's ``TH1F`` value - is held by value as an object
        # of the class its code names, which is the element ROOT's own pair dictionary gives it.
        return (OBJECT, code, 0)
    return found


def _pairs_spelled(members: tuple[tuple[str, str], ...]) -> str:
    """The ``std::vector<std::pair<A,B>>`` a container of these members is, as ROOT spells
    it - every member's C++ type, and the closing bracket spaced as ROOT spaces it."""
    spelled = ",".join(_SPELLED.get(code) or CXX[code] for _member, code in members)
    return f"vector<pair<{spelled}> >"


@dataclass(frozen=True)
class Whole(Spec):
    """Whole objects of a class ROOT has, each entry already streamed to its bytes.

    ``custom`` is for a class whose streamer is its own (``TLorentzVector``),
    which ROOT marks with ``fType`` -1; ``object`` writes the ``TBranchObject``
    ROOT makes for an unsplit ``TObject`` of such a class (``TH2F``, a
    ``TClonesArray``), every entry its class's name and then the object.
    """

    classname: str
    custom: bool = False
    object: bool = False
    #: The classes it holds that its own description does not name: a clones array's.
    holds: tuple[str, ...] = ()

    def build(self, name: str, basket_size: int) -> Branch:
        column = StreamedColumn(name, self._size(basket_size))
        # A ``TArray`` of ROOT's own is described by a hand-written streamer the harvested table
        # does not hold, and the file still has to say what the class is: ``layout_of`` asks
        # the array table too, which is the one a file carrying an array is written from.
        found = layout_of(self.classname)
        assert found is not None  # every class a spec is made for has a layout this writer has
        checksum, version, _elements = found
        btype = CUSTOM if self.custom else MEMBER
        info = ElementInfo(self.classname, "", "", checksum, version, WHOLE, btype, NOT_A_MEMBER)
        if self.object:
            return ObjectBranch(name, name, self.split, column, [ObjectLeaf(name, self.classname)],
                                info)  # fmt: skip
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return Branch(name, name, self.split, column, [leaf], info)

    def classes(self) -> tuple[str, ...]:
        kinds = ("TBranchObject", "TLeafObject") if self.object else super().classes()
        return (*kinds, *(name for name in self._every() if name not in IGNORED))

    def declared(self) -> tuple[Any, ...]:
        """The classes written without their ``TObject``, described as written."""
        return tuple(_ignoring(name) for name in self._every() if name in IGNORED)

    def _every(self) -> list[str]:
        found = _held(self.classname)
        for held in self.holds:
            found += [name for name in _held(held) if name not in found]
        return found


@dataclass(frozen=True)
class DeclaredWhole(Spec):
    """Whole objects of a class a program declared, each entry its members streamed by the
    class's description - as ROOT writes an object it does not split - with the descriptions
    of the program's classes it reaches, and ROOT's classes among them, ``used``.

    ``flags`` is the bits the branch carries when its maker worked them out as ROOT does -
    ``kBranchObject`` for a class that derives from ``TObject``, ``kBranchAny`` for one that
    does not - and ``None`` keeps the whole-object branch's own.
    """

    classname: str
    checksum: int
    version: int
    described: tuple[Described, ...] = ()
    used: tuple[str, ...] = ()
    flags: int | None = None

    def build(self, name: str, basket_size: int) -> Branch:
        column = StreamedColumn(name, self._size(basket_size))
        info = ElementInfo(self.classname, "", "", self.checksum, self.version, WHOLE, MEMBER,
                           NOT_A_MEMBER)  # fmt: skip
        leaf = ElementLeaf(name, name, 0, WHOLE, NOT_A_MEMBER)
        return self._roomed(Branch(name, name, self.split, column, [leaf], info, flags=self.flags))

    def classes(self) -> tuple[str, ...]:
        return (*super().classes(), *self.used)

    def declared(self) -> tuple[Any, ...]:
        return self.described


class Described(NamedTuple):
    """A class described otherwise than the donors describe it, as a file has to say it."""

    name: str
    version: int
    checksum: int
    described: tuple[Any, ...]

    def elements(self) -> tuple[Any, ...]:
        return self.described


def _held(classname: str) -> list[str]:
    """A class, and every class its members are objects of, as the donors describe them.

    A ``TArray`` of ROOT's own has a hand-written streamer and no donor description, and holds
    no object at all, so it is the one class that is only itself.
    """
    found = [classname]
    layout = layout_of(classname)
    if layout is None:
        return found
    for kind, _name, _t, _s, _z, _a, _d, _m, typename, _x in layout[2]:
        if kind in ("TStreamerObject", "TStreamerObjectAny") and typename in INFOS:
            found += [name for name in _held(typename) if name not in found]
    return found


def _ignoring(classname: str) -> Described:
    """``IgnoreTObjectStreamer``: the class's ``TObject`` base given no type, as ROOT says so."""
    checksum, version, elements = INFOS[classname]
    changed = tuple(
        (*e[:3], NOT_A_MEMBER, *e[4:]) if e[0] == "TStreamerBase" and e[1] == "TObject" else e
        for e in elements
    )
    return Described(classname, version, checksum, changed)


def _member_info(owner: Layout, parent: str, fid: int, btype: int, stype: int) -> ElementInfo:
    return ElementInfo(owner.name, parent, "", owner.checksum, owner.version, fid, btype, stype)


def _basic(name: str, member: Member, info: ElementInfo, split: int, size: int) -> Branch:
    """One number of a split object: a branch, its column and its leaf."""
    column = MemberColumn(name, member.stype, member.title, size)
    leaf = ElementLeaf(name, name, BASIC[member.stype][1], info.fid, member.stype)
    return Branch(name, name, split, column, [leaf], info)


def _rows(
    name: str, title: str, member: Member, info: ElementInfo, count: ElementLeaf, size: int
) -> Branch:
    """One number of every object of a split collection: a row of them per entry,
    titled with the member's name and the count's, ``fX[tracks_]``."""
    title = f"{title}[{count.name}]"
    column = MemberRows(name, member.stype, member.title, size)
    leaf = ElementLeaf(name, title, BASIC[member.stype][1], info.fid, member.stype, count)
    return Branch(name, title, 0, column, [leaf], info)


def nested(member: Member) -> Layout:
    """The class of an object member, which ROOT has to have described it."""
    found = harvested(member.typename)
    if found is None:
        raise UnsupportedFeatureError(
            f"{member.name} is a {member.typename}, a class this writer has no description "
            f"of member by member, so it cannot be split; write the branch unsplit"
        )
    return found


@dataclass(frozen=True)
class Split(Spec):
    """An object split member by member, as ``TTree::Branch`` splits one at level 1 or more.

    ``own`` says the class is a macro's, described in the file as it was
    declared rather than as ROOT's donors describe it.
    """

    layout: Layout
    own: bool = False

    def build(self, name: str, basket_size: int) -> Branch:
        size, owner = self._size(basket_size), self.layout
        prefix = name if name.endswith(".") else ""
        children = [self._member(prefix, m, at, size) for at, m in enumerate(owner.members)]
        info = _member_info(owner, "", TOP, MEMBER, NOT_A_MEMBER)
        top = ElementLeaf(name, name, 0, TOP, NOT_A_MEMBER)
        return Branch(name, name, self.split, NoBaskets(size), [top], info, children)

    def _member(self, prefix: str, member: Member, fid: int, size: int) -> Branch:
        owner = self.layout
        name = prefix + member.name
        if member.stype != OBJECT_ANY:
            info = _member_info(owner, owner.name, fid, MEMBER, member.stype)
            return _basic(name, member, info, self.split - 1, size)
        inner = nested(member)
        children = [
            _basic(f"{name}.{m.name}", m, _member_info(inner, inner.name, at, MEMBER, m.stype),
                   0, size)
            for at, m in enumerate(inner.members)
        ]  # fmt: skip
        node = _member_info(owner, owner.name, fid, OBJECT_MEMBER, OBJECT_ANY)
        return Branch(name, name, self.split - 1, NoBaskets(size), [], node, children)

    def classes(self) -> tuple[str, ...]:
        mine = () if self.own else (self.layout.name,)
        inner = [m.typename for m in self.layout.members if m.stype == OBJECT_ANY]
        return (*super().classes(), *mine, *inner)

    def declared(self) -> tuple[Any, ...]:
        return (self.layout,) if self.own else ()


def vector_of(name: str) -> str:
    """``std::vector`` of a class, spelled as ROOT spells it: ``> >`` and all."""
    return f"vector<{name}{' >' if name.endswith('>') else '>'}"


def root_spelled(spelled: str) -> str:
    """A class's name as a ROOT file spells it: a closing bracket that follows another is
    spaced, the way ``TClass::GetName`` normalizes ``vector<vector<double>>`` to
    ``vector<vector<double> >`` - and a branch's record carries the normalized name."""
    return spelled.replace(">>", "> >")


@dataclass(frozen=True)
class Collection(Spec):
    """A container of objects of class ``element``, split as ROOT splits a collection.

    ``own`` says the class is a macro's, described as it was declared, and ``container``
    names a container that is not the ``std::vector`` the element's class alone spells -
    a ``map<int,double>``, whose element is the pair its items are.
    """

    element: Layout
    own: bool = False
    container: str = ""

    def build(self, name: str, basket_size: int) -> Branch:
        size, owner = self._size(basket_size), self.element
        count = ElementLeaf(f"{name}_", f"{name}_", 0, WHOLE, NOT_A_MEMBER)
        spelled = self.container or vector_of(owner.name)
        info = _collection_info(spelled, owner.name, COLLECTION)
        counts = CountColumn(name, size)
        top = CollectionBranch(name, f"{name}_", self.split, counts, [count], info)
        for fid, member in enumerate(owner.members):
            top.children += self._rows(top, member, fid, count, size)
        return top

    def _rows(
        self, top: Branch, member: Member, fid: int, count: ElementLeaf, size: int
    ) -> list[Branch]:
        owner, name = self.element, f"{top.name}.{member.name}"
        if member.stype != OBJECT_ANY:
            info = _member_info(owner, owner.name, fid, COLLECTION_MEMBER, member.stype)
            return [_rows(name, member.name, member, info._replace(count=top), count, size)]
        inner = nested(member)
        return [
            _rows(f"{name}.{m.name}", m.name, m,
                  _member_info(inner, owner.name, at, COLLECTION_MEMBER, m.stype)._replace(
                      count=top), count, size)
            for at, m in enumerate(inner.members)
        ]  # fmt: skip

    def classes(self) -> tuple[str, ...]:
        inner = [m.typename for m in self.element.members if m.stype == OBJECT_ANY]
        mine = () if self.own else (self.element.name,)
        return (*super().classes(), *mine, *inner)

    def declared(self) -> tuple[Any, ...]:
        return (self.element,) if self.own else ()


#: ``fType`` of a split ``TClonesArray``, and of one member of every object in it.
CLONES, CLONES_MEMBER = 3, 31
#: ``fStreamerType`` of a ``TString`` member, and of ``TObject``'s bits, whose
#: ``TLeafElement`` names no width.
TSTRING, BITS_TYPE = 65, 15
#: The element kinds that are one object held by value, which a split array writes as the
#: bytes the object's own streamer made of it: ``TRef``'s record.
WHOLE_OBJECT = ("TStreamerObject", "TStreamerObjectAny")
#: The one class ROOT streams itself that a split collection can hold as a member.
REFERENCE = "TRef"


#: ``TObject``'s class version, which ``TRef::Streamer`` writes in front of its ``TObject``
#: base: a ``TRef`` has no member of its own to write, so its record is the base's and then
#: which of the entry's process records numbered the object it refers to.
TOBJECT_VERSION = 1


def tref_record(ref: Any) -> bytes:
    """``TRef::Streamer``'s bytes for one reference, as a split collection holds one.

    ROOT writes a whole-object member of a split ``TClonesArray`` as its own class's
    record, so a ``TRef`` member goes out as ``TObject``'s version, the number of the
    object it refers to - kept in ``fUniqueID`` - the reference's bits, and ``fPID``: the
    index of the process record that numbered that object, which a file writes before
    the trees that refer to it. Checked byte for byte against the 6.40 oracle.
    """
    return _ref_bytes(int(ref.GetUniqueID()), int(ref._bitword()), _record_index(ref))


def _record_index(ref: Any) -> int:
    """The index, among the records of the file being written, of the process that numbered
    the object ``ref`` names - which is what ``fPID`` holds, and what
    :func:`tref_record` cannot take from the process itself.

    A process has no index of its own: ``TProcessID`` numbers the session's processes, while
    a file numbers the records it writes, in the order it meets the processes that have
    objects in it. The two are the same number only while the file's first record is the
    session's first process - and a clone carries the records of the file it copies ahead of
    its own, so they are not (roottest/root/io/tree/test-rcr2). Only ``TFile::WriteProcessID``
    can say which index a process has, and the clone that asks it leaves the answer on the
    process for the references written after it; a process no file has numbered keeps the
    index it has in the session, which is the one a file whose own process comes first gives
    it too.
    """
    process = getattr(ref, "_pid", None)
    if process is None:  # a reference that names no object is in no process's numbering
        return 0
    written = getattr(process, "_file_index", None)
    return int(process.GetUniqueID()) if written is None else int(written)


def _ref_bytes(number: int, bits: int, process: int) -> bytes:
    """One reference's record: ``TObject``'s version, the object it names, its bits, ``fPID``."""
    buf = WBuffer()
    buf.u16(TOBJECT_VERSION)
    buf.u32(number)
    buf.u32(bits)
    buf.u16(process)
    return bytes(buf.data)


class CloneMember(NamedTuple):
    """One member of the objects of a split ``TClonesArray``, and the class that declares it -
    the objects' class, or a base of it such as ``TObject`` - with that class's checksum and
    version, which each member's branch names instead of the objects' own."""

    owner: str
    fid: int
    name: str
    stype: int
    title: str
    checksum: int = 0
    version: int = 0
    #: The member's own class when the member is a whole object of its own - ``TRef`` - which
    #: ``TLeafElement::GetTypeName`` names and the branch's record does not: ROOT writes the
    #: class that owns the member there.
    typename: str = ""
    #: ``fLen``: one value per object, or the two of a fixed array - ``Int_t fMother[2]`` -
    #: whose branch names itself ``fMother[2]`` while its leaf is ``fMother``, as ROOT's is.
    length: int = 1


def clones_members(element: str | Layout) -> list[CloneMember]:
    """Every member a ``TClonesArray`` of ``element`` is split into, bases' first, as ROOT
    splits one: numbers, ``TString``s and whole objects - a ``TRef`` - a base's members by
    their place in the base.

    ``element`` is a class ROOT has, by name, or a macro's class as it was
    declared: the declaration is what says which of its members are base
    classes', and which are whole objects of their own.
    """
    if isinstance(element, Layout):
        return _layout_members(element)
    found: list[CloneMember] = []
    for fid, described in enumerate(_description(element)[2]):
        if described[0] == "TStreamerBase":
            found += clones_members(described[1])
        else:
            found.append(_plain(element, fid, described))
    return found


def _layout_members(layout: Layout) -> list[CloneMember]:
    """A macro's class as it was declared: each base's members first, then its own, each
    numbered by its place in the class's streamer elements - which is the ``fID`` ROOT
    writes on a member's branch, the base taking the first place and not its members."""
    found: list[CloneMember] = []
    for base in layout.bases:
        found += clones_members(base.name)
    for fid, member in enumerate(layout.members, start=len(layout.bases)):
        found.append(CloneMember(layout.name, fid, member.name, member.stype, member.title,
                                 layout.checksum, layout.version, member.typename))  # fmt: skip
    return found


def _published(classname: str) -> tuple[int, int, tuple[Any, ...]] | None:
    """The layout a class the program declared has in memory, as its dictionary published it.

    Nothing below ``pyroot`` can reach a class a macro declared, so the layer that knows
    the class's declaration publishes the description it made of it in
    :data:`~.interp.DECLARED`, which is where a read of another file's objects takes the
    class from too. A clone of a split ``TClonesArray`` of such a class is written by it:
    the class the cloned file describes is the class this program has, and ROOT splits the
    array by the description in memory rather than by the file's own account of it.
    """
    from .interp import DECLARED

    return DECLARED.get(classname)


def _description(classname: str) -> tuple[int, int, tuple[Any, ...]]:
    """What a class is described as: its checksum, version and elements."""
    found = INFOS.get(classname)
    if found is None:
        found = _published(classname)
    if found is None:
        raise UnsupportedFeatureError(
            f"a TClonesArray of {classname} is split here only for a class this writer "
            f"carries a description of - one of ROOT's, or one the program declared - and "
            f"this is neither; give the branch split level 0 and it is written whole"
        )
    return found


def _plain(owner: str, fid: int, element: Any) -> CloneMember:
    """One member of a class a description gives, as a branch of a split array holds it."""
    kind, name, title, stype = element[:4]
    # References and spatial vectors each keep a complete record inside the split array.
    held = stype == OBJECT and kind in WHOLE_OBJECT and element[8] in (REFERENCE, "TVector3")
    bare, _offset = _array_of(stype)
    if not held and (
        kind not in ("TStreamerBasicType", "TStreamerString")
        or (bare != TSTRING and bare not in BASIC)
    ):
        raise UnsupportedFeatureError(
            f"{owner}::{name} is a {kind[9:]} member, and a TClonesArray is split here when "
            f"each member of its objects is a number, a TString or an object whose class "
            f"streams itself; give the branch split level 0 and it is written whole"
        )
    checksum, version, _elements = _description(owner)
    # A whole object's branch names no class of its own - ``fClonesName`` is the array's -
    # so the leaf is what says the member is a ``TRef`` rather than a number.
    return CloneMember(owner, fid, name, stype, title, checksum, version,
                       element[8] if held else "", _length(element))  # fmt: skip


def _array_of(stype: int) -> tuple[int, int]:
    """The streamer type of the numbers a member holds, and the offset its own type carries
    when it is a fixed array of them.

    ``Int_t fMother[2]`` is described as ``kOffsetL + kInt`` - 23 - as ``TStreamerElement``
    packs an array of a basic type; anything else is its own type, with no offset.
    """
    if OFFSET_L < stype < OFFSET_P:
        return int(stype - OFFSET_L), OFFSET_L
    return int(stype), 0


def _length(element: Any) -> int:
    """How many numbers one object contributes for a member: ``fLen`` of its leaf, and the
    dimension its branch's name carries - one, unless it is a fixed array."""
    dimensions, maxima = int(element[6]), element[7]
    return int(maxima[0]) if dimensions else 1


@dataclass(frozen=True)
class SplitClones(Spec):
    """A ``TClonesArray`` of objects of class ``element`` split as ``TTree::Branch`` splits one:
    a ``TBranchElement`` of ``fType`` 3 counting the objects each entry holds, and one of
    ``fType`` 31 per member, its rows that long."""

    element: str | Layout

    def build(self, name: str, basket_size: int) -> Branch:
        size = self._size(basket_size)
        count = ElementLeaf(f"{name}_", f"{name}_", 0, WHOLE, NOT_A_MEMBER)
        checksum, version, _elements = INFOS["TClonesArray"]
        clones = self.element if isinstance(self.element, str) else self.element.name
        info = ElementInfo("TClonesArray", "", clones, checksum, version, 0, CLONES,
                           NOT_A_MEMBER)  # fmt: skip
        top = CollectionBranch(name, f"{name}_", self.split, CountColumn(name, size), [count], info)
        top.children = [self._member(top, member, count, size) for member in self.members()]
        return top

    def members(self) -> list[CloneMember]:
        return clones_members(self.element)

    def _member(self, top: Branch, member: CloneMember, count: ElementLeaf, size: int) -> Branch:
        clones = self.element if isinstance(self.element, str) else self.element.name
        info = ElementInfo(member.owner, clones, "", member.checksum, member.version, member.fid,
                           CLONES_MEMBER, member.stype, count=top)  # fmt: skip
        name, title = f"{top.name}.{member.name}", f"{member.name}[{count.name}]"
        bare, _offset = _array_of(member.stype)
        width = 0 if bare in (TSTRING, BITS_TYPE, OBJECT) else BASIC[bare][1]
        column: Any = _column(name, member, size)
        leaf = ElementLeaf(name, title, width, member.fid, member.stype, count, member.typename,
                           length=member.length)  # fmt: skip
        return Branch(f"{name}{_dimensions(member)}", title, 0, column, [leaf], info)

    def classes(self) -> tuple[str, ...]:
        members = self.members()
        owners = dict.fromkeys(member.owner for member in members)
        #: A macro's own class is not one the file *uses*: the description it is written by
        #: is carried in the file's streamer record instead, as a split class of a branch of
        #: objects writes its own - otherwise the writer looks it up among ROOT's and fails.
        own = self._own
        if own is not None:
            owners.pop(own, None)
        for described in self._carried(members):
            owners.pop(described.name, None)
        return (*super().classes(), "TClonesArray", *_held("TClonesArray")[1:], *owners)

    def declared(self) -> tuple[Any, ...]:
        """The classes carried rather than looked up among ROOT's."""
        own = () if self._own is None else (self.element,)
        return (*own, *self._carried(self.members()))

    def _carried(self, members: list[CloneMember]) -> list[Described]:
        """The classes this write must describe itself, because no donor here describes one.

        A split array's element class is usually one ROOT has, which :data:`~.winfo.INFOS`
        describes; a class the program declared is not among them, and the file's streamer
        record carries the layout published for it instead - as a branch of whole objects
        carries the description of the file it was cloned from.
        """
        if self._own is not None:
            return []  # a macro's class, carried as the declaration it was made from
        kept: dict[str, Described] = {}
        for member in members:
            if member.owner in INFOS:
                continue
            checksum, version, elements = _description(member.owner)
            kept.setdefault(member.owner, Described(member.owner, version, checksum, elements))
        return list(kept.values())

    @property
    def _own(self) -> str | None:
        """The name of the class a macro declared, if this array's objects are one of them."""
        return self.element.name if isinstance(self.element, Layout) else None


def _column(name: str, member: CloneMember, size: int) -> Any:
    """The rows of one member of a split collection: numbers, strings, or the whole objects
    of a class that streams itself, each row the bytes its streamer made of one.

    A fixed array of numbers - ``Int_t fMother[2]`` - is a row of its own length per object,
    which ``MemberRows`` packs as the numbers' own type: the leaf's ``fLen`` is what says how
    many of them each object contributed.
    """
    if member.stype == TSTRING:
        return StringRows(name, size)
    if member.stype == BITS_TYPE:
        return BitsRows(name, size)
    if member.stype == OBJECT:
        return WholeRows(name, member.typename, size)
    return MemberRows(name, _array_of(member.stype)[0], member.title, size)


def _dimensions(member: CloneMember) -> str:
    """A fixed array's dimensions after its branch's name, as ``GetFullName`` puts them: the
    branch is ``particles.fMother[2]`` where its leaf is ``particles.fMother``."""
    return "" if member.length == 1 else f"[{member.length}]"


class WholeRows(StreamedColumn):
    """One member of a split collection that is an object of its own - ROOT writes each row
    as the object's own record rather than as a column of numbers.

    An entry's rows are the bytes the object's streamer made of them when the objects were
    in memory. A clone reads the rows back out of the source's baskets instead, where a file
    has described them as the values its record holds - a ``TRef`` as ``TObject``'s version
    and the object it refers to, its bits and its ``fPID`` - and those are that record again.
    """

    #: The class whose described value is written back as a record of its own, which is the
    #: one class ROOT streams itself that a split collection holds: a reference.
    classname: str

    def __init__(self, name: str, classname: str, basket_size: int) -> None:
        super().__init__(name, basket_size)
        self.classname = classname

    def pack(self, value: Any) -> bytes:
        if self.classname == REFERENCE and _described_rows(value):
            return b"".join(_ref_record(row) for row in value)
        return super().pack(value)  # the bytes the streamer made, or refused


def _described_rows(value: Any) -> bool:
    """Is this one entry's rows as a reader made them from the file's own description?"""
    return isinstance(value, (list, tuple)) and all(isinstance(row, dict) for row in value)


def _ref_record(described: dict[str, Any]) -> bytes:
    """A ``TRef`` as a reader describes one, back as the record :func:`tref_record` writes."""
    base = described.get("TObject") or {}
    return _ref_bytes(
        int(base.get("fUniqueID", 0)), int(base.get("fBits", 0)), int(described.get("fPID", 0))
    )
