"""A program's class split into a branch per member, as ``TBranchElement::Unroll`` splits one.

``T->Branch("event", "JetEvent", &event, 8000, 2)`` makes a branch for the object and, under
it, a branch for each element of its class - a base, a number, a string, an object, a
``TClonesArray`` - and under some of those the branches of *their* elements. The rules are
ROOT 6.40's, read from ``TBranchElement::Init`` and both of its ``Unroll`` overloads:

- each element of the top branch's class is a branch, one split level down;
- a base with data members is a branch of ``fType`` 1 holding its elements' branches, named
  without the base's name when the branch above it names nothing, prefixed otherwise;
- an object member held by value is a branch of ``fType`` 2 directly under the top, and
  anywhere deeper, at a split level above one, its members' branches stand in its place;
- a ``TClonesArray`` member is a branch of ``fType`` 3 counting the objects each entry
  holds, and each member of their class - its bases left out - a branch of ``fType`` 31;
- a member of a class that streams itself (``TString``, ``TVector3``, ``TRefArray``), or a
  pointer to anything but a ``TClonesArray``, is one branch holding the member whole.

The branches are worked out once, as :class:`Node` data, from the catalogue of the program's
classes and from one object the branch was given - which is where a ``TClonesArray`` says the
class of what it holds. :class:`SplitDeclared` builds the writer's branches from them, and
takes each entry's values for their columns out of an :class:`~.wdobjects.Instance`.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Container, Mapping
from dataclasses import dataclass
from functools import cached_property, partial
from typing import Any, NamedTuple

import numpy as np

from .errors import UnsupportedFeatureError
from .wbranch import (
    COUNTER,
    ELEMENT_BITS,
    NOT_A_MEMBER,
    TOP,
    WHOLE_BITS,
    Branch,
    CollectionBranch,
    Described,
    ElementInfo,
    ElementLeaf,
    Idle,
    NoBaskets,
    Spec,
)
from .wcolumns import CounterColumn, HeldCount, MemberColumn, MemberRows, StreamedColumn, StringRows
from .wdeclared import CHAR_STAR, STL, Catalogue
from .wdobjects import Clones, Instance, _Writer, holds_objects
from .winfo import Element
from .wpacking import BASIC
from .writer import Record, WBuffer

__all__ = ["Node", "SplitDeclared", "unrolled"]

#: ``fType``: a member, a base, an object member split, a split ``TClonesArray`` and one
#: member of every object in it.
MEMBER, BASE, OBJECT_NODE, CLONES, CLONES_MEMBER = 0, 1, 2, 3, 31
#: The ``fType`` an STL collection's members would have, which ROOT treats as 31's twin.
STL_MEMBER = 41
#: Streamer types: ``kBits``, the offset of a fixed array and of a counted one, ``kObject``,
#: ``kAny`` and ``kTString``.
BITS, OFFSET_L, OFFSET_P, OBJECT, ANY, TSTRING = 15, 20, 40, 61, 62, 65
#: The fixed arrays of objects, strings and ``TObject``s that ``CannotSplit`` refuses outright.
UNSPLIT_ARRAYS = frozenset({ANY + OFFSET_L, OBJECT + OFFSET_L, 66 + OFFSET_L, TSTRING + OFFSET_L,
                            67 + OFFSET_L})  # fmt: skip
#: ``kTObject`` and ``kTNamed``: a member of one of these classes is a branch of its own whole,
#: where ROOT splits an object of any other.
ITSELF = (66, 67)
#: The arrays written as one record, which is one for every object of a ``TClonesArray`` too -
#: a form this writer has not.
RECORDED = frozenset(stype + OFFSET_L for stype in (TSTRING, *ITSELF))
#: The streamer types of a pointer to an object, which ROOT does not split but to a clones array.
POINTERS = frozenset({63, 64, 68, 69})
#: The elements of a member that is one of C++'s containers, ``std::string`` among them.
CONTAINERS = ("TStreamerSTL", "TStreamerSTLstring")
#: ROOT's one array of objects that splits.
CLONES_CLASS = "TClonesArray"
#: The classes of ROOT's a member of which is written whole: each streams itself by hand, and
#: ``TClass::CanSplit`` says no to a class with a streamer of its own.
SELF_STREAMING = frozenset({
    "TString", "TVector3", "TVector2", "TLorentzVector", "TRef", "TRefArray",
    "TDatime", "TArrayC", "TArrayS", "TArrayI", "TArrayL", "TArrayL64", "TArrayF", "TArrayD",
    "TObjArray", "TList", "THashList", "TMap", "TUUID",
})  # fmt: skip
#: The classes of ROOT's that stream by their description, and so split as a program's do.
SPLITTABLE = frozenset({"TObject", "TNamed", CLONES_CLASS, "TBits"})
#: Where a path through an object steps into every object of a ``TClonesArray``.
EACH = "*"
#: The streamer types ``TBranchElement::Init`` flags as able to point back at themselves:
#: ``kObject``, ``kBase``, ``kTNamed``, ``kTObject``, ``kObjectp`` and ``kObjectP``; and the
#: one a top branch counts as, a base's.
SELF_REFERENCING = frozenset({61, 0, 67, 66, 63, 64})
BASE_TYPE = 0
#: ``TBranch::kBranchObject`` and ``kBranchAny``, over the bits every element branch carries.
BRANCH_OBJECT, BRANCH_ANY = 0x1000, 0x20000
#: ``TObject::kIsReferenced``: an object a ``TRef`` names, whose ``fBits`` the process
#: numbering it follows.
REFERENCED = 1 << 4
#: ``kIsOnHeap | kNotDeleted``, which ``TStreamerInfo`` masks out of the ``fBits`` it writes.
MEMORY_BITS = 0x03000000


class Node(NamedTuple):
    """One branch of a split object, as ``TBranchElement`` records it, and where in an object of
    the top class its element is found.

    ``path`` is the members leading from the top object to the one whose class declares
    ``element`` - a base by its own name - with :data:`EACH` where it steps into every object a
    ``TClonesArray`` holds.
    """

    name: str
    owner: str
    parent: str
    fid: int
    btype: int
    split: int
    element: Element
    path: tuple[str, ...]
    children: tuple[Node, ...] = ()
    clones: str = ""
    title: str = ""
    leafy: bool = True
    #: A base or an object whose branches a clone left out: it has no leaf, and is filled with
    #: the object whole.
    bare: bool = False
    #: A member switched off too deep for a clone to leave out: its branch is never filled.
    idle: bool = False

    @property
    def stype(self) -> int:
        return int(self.element[3])

    @property
    def shown(self) -> str:
        """The branch's title: its name, or what ``BuildTitle`` made of it."""
        return self.title or self.name


def unrolled(
    catalogue: Catalogue, sample: Instance, name: str, split: int
) -> tuple[Node, ...]:
    """The branches under a top branch ``name`` of ``sample``'s class split at ``split``."""
    return _Unroller(catalogue, sample).top(name, sample.classname, split)


#: How far down ``TTree::CloneTree`` looks for a branch to leave out: one of the top's own, and
#: one under those.
REMOVED_LEVELS = 2


def kept(nodes: tuple[Node, ...], off: Container[str], level: int = 1) -> tuple[Node, ...]:
    """The branches ``TTree::CloneTree`` makes of ``nodes`` where those named ``off`` are switched
    off: it takes each out of the branch holding it, but looks no deeper than
    :data:`REMOVED_LEVELS`, so one further down stays, and is never filled. A base or an object
    left with none under it is a branch ``Fill`` streams the object into."""
    found = []
    for node in nodes:
        leaf = node.leafy or node.btype == CLONES
        if leaf and node.name in off and level <= REMOVED_LEVELS:
            continue
        below = kept(node.children, off, level + 1)
        found.append(node._replace(
            children=below, bare=not leaf and not below, idle=leaf and node.name in off
        ))  # fmt: skip
    return tuple(found)


def _full_name(element: Element) -> str:
    """``TStreamerElement::GetFullName``: the name, and a fixed array's dimensions after it."""
    dims, maxima = int(element[6]), element[7]
    return str(element[1]) + "".join(f"[{size}]" for size in maxima[:dims])


def _joined(name: str, member: str) -> str:
    """A member's branch name under ``name``: ``name.member``, or ``member`` under nothing."""
    if not name:
        return member
    return f"{name}{'' if name.endswith('.') else '.'}{member}"


def _top_name(name: str, element: Element) -> str:
    """What ``Unroll`` under the top branch names an element's branch: its full name alone
    unless the top's name has a dot in it, as a name ending in one asks for."""
    full = _full_name(element)
    if "." not in name:
        return full
    if name.endswith("."):
        return name + full
    return name if element[0] == "TStreamerBase" else f"{name}.{full}"


def _class_of(element: Element) -> str | None:
    """The class an element names, or ``None`` for one of numbers."""
    kind = element[0]
    if kind == "TStreamerBase":
        return str(element[1])
    if kind == "TStreamerString":
        return "TString"
    if kind in ("TStreamerBasicType", "TStreamerBasicPointer"):
        return None
    return str(element[8]).rstrip("*").strip()


def _streams_an_object(catalogue: Catalogue, node: Node) -> bool:
    """Is it an object every entry adds to the buffer's map of them?"""
    if node.stype <= OBJECT:
        return False
    if node.element[0] in CONTAINERS:
        return holds_objects(catalogue, node.element[8])
    return _class_of(node.element) != "TString"


def _a_pointer(element: Element) -> bool:
    return int(element[3]) in POINTERS or str(element[8]).endswith("*")


class _Unroller:
    """``TBranchElement``'s splitting, over the descriptions of one catalogue."""

    def __init__(self, catalogue: Catalogue, sample: Instance) -> None:
        self.catalogue, self.sample = catalogue, sample

    def elements(self, classname: str) -> tuple[Element, ...]:
        return self.catalogue.info(classname)[2]

    def top(self, name: str, classname: str, split: int) -> tuple[Node, ...]:
        """``Unroll(name, cl, sinfo, ...)``: every element of the top class a branch."""
        made = []
        for fid, element in enumerate(self.elements(classname)):
            if element[0] == "TStreamerBase" and not self.has_data(str(element[1])):
                continue
            branch = _top_name(name, element)
            made.append(self.member(branch, classname, fid, split - 1, MEMBER, classname, ()))
        return tuple(made)

    def has_data(self, classname: str) -> bool:
        """Does the class hold any data member, itself or through a base?"""
        return any(
            element[0] != "TStreamerBase" or self.has_data(str(element[1]))
            for element in self.elements(classname)
        )

    # -- TBranchElement::Init ---------------------------------------------------------------

    def member(
        self, name: str, owner: str, fid: int, split: int, btype: int, parent: str,
        path: tuple[str, ...],
    ) -> Node:  # fmt: skip
        """The branch ``TBranchElement::Init`` makes for element ``fid`` of ``owner``."""
        element = self.elements(owner)[fid]
        node = Node(name, owner, parent, fid, btype, split, element, path)
        if split <= 0:
            return self.held_whole(node)
        if self.cannot_split(element):
            return self.held_whole(node._replace(split=0))
        if element[0] == "TStreamerBase":
            return self.base(node)
        if _class_of(element) == CLONES_CLASS:
            return self.clones(node)
        if element[0] in CONTAINERS:
            return self.container(node)
        if node.stype in (OBJECT, ANY) and not _a_pointer(element):
            return self.object_member(node)
        return self.held_whole(node)

    def container(self, node: Node) -> Node:
        """A container member's branch: one, of split level 0, for numbers, strings, pointers
        and containers, which ``TBranchElement::Init`` finds nothing to split in."""
        held = str(node.element[8])  # which the element of a base does not give
        if not held or holds_objects(self.catalogue, held):
            raise UnsupportedFeatureError(
                f"{node.owner}::{node.element[1]} is a container of objects, or a base that is a "
                f"container, which is not split here yet; give the branch split level 0 and the "
                f"object is written whole"
            )
        return self.held_whole(node._replace(split=0))

    def base(self, node: Node) -> Node:
        """A base's branch: its elements' branches under it, ``fType`` 1."""
        base = str(node.element[1])
        path = (*node.path, base)
        if node.name == base:  # under a branch naming nothing: the base's name is dropped
            kids = self.unroll("", node.owner, base, node.split, MEMBER, path)
            return node._replace(btype=BASE, children=kids, leafy=False)
        kids = self.unroll(node.name, base, base, node.split, MEMBER, path)
        name = node.name if "." in node.name or kids else _joined(node.name, base)
        return node._replace(name=name, btype=BASE, children=kids, leafy=False)

    def clones(self, node: Node) -> Node:
        """A ``TClonesArray`` member's branch: a count, and a branch per member of what it holds,
        titled as ``BuildTitle`` titles them - ``fPx[fTracks_]``."""
        member = str(node.element[1])
        held = self.held_class(node.path, member)
        path = (*node.path, member, EACH)
        kids = self.unroll(node.name, held, held, node.split, CLONES_MEMBER, path)
        index = node.name.rstrip(".") + "_"
        return node._replace(btype=CLONES, children=tuple(_counted(kid, index) for kid in kids),
                             clones=held, title=index)  # fmt: skip

    def object_member(self, node: Node) -> Node:
        """An object member directly under the top: ``fType`` 2, its members' branches under it."""
        held = str(node.element[8])
        path = (*node.path, str(node.element[1]))
        kids = self.unroll(node.name, held, held, node.split, MEMBER, path)
        return node._replace(btype=OBJECT_NODE, children=kids, leafy=False)

    def held_class(self, path: tuple[str, ...], member: str) -> str:
        """The class the sample object's ``TClonesArray`` at ``path`` holds, which only the
        array itself says."""
        found = _at(self.sample, path)
        value = _members(found).get(member) if found is not None else None
        if not isinstance(value, Clones):
            raise UnsupportedFeatureError(
                f"{member} is a TClonesArray the object given to the branch holds no array "
                f"in, so what class it holds is not known; make the array before the branch, "
                f"as ROOT needs too"
            )
        return value.classname

    # -- TBranchElement::Unroll, element by element ------------------------------------------

    def unroll(
        self, name: str, parent: str, classname: str, split: int, btype: int,
        path: tuple[str, ...],
    ) -> tuple[Node, ...]:  # fmt: skip
        """The branches ``Unroll(name, clParent, cl, ...)`` adds for the elements of ``classname``,
        flattened where ROOT flattens them."""
        made: list[Node] = []
        for fid, element in enumerate(self.elements(classname)):
            where = _Where(name, parent, classname, fid, split, btype, path)
            if element[0] == "TStreamerBase":
                made += self.unrolled_base(where, element)
            else:
                made += self.unrolled_member(where, element)
        return tuple(made)

    def unrolled_base(self, at: _Where, element: Element) -> list[Node]:
        """A base met while unrolling: elided into the objects of a collection, a branch of its
        own anywhere else - when it has data members."""
        base = str(element[1])
        path = (*at.path, base)
        if at.btype in (CLONES_MEMBER, STL_MEMBER):
            if not self.cannot_split(element) or base == "TObject":
                return list(self.unroll(at.name, at.parent, base, at.split, at.btype, path))
            return [self.member(_joined(at.name, _full_name(element)), at.owner, at.fid, 0,
                                at.btype, at.parent, at.path)]  # fmt: skip
        if not self.has_data(base):
            return []
        if not at.name:
            branch = self.member(_full_name(element), at.owner, at.fid, at.split, at.btype,
                                 at.parent, at.path)  # fmt: skip
            return [branch]
        branch = self.member(at.name, at.owner, at.fid, at.split, at.btype, at.parent, at.path)
        return [branch._replace(name=_joined(at.name, _full_name(element)))]

    def unrolled_member(self, at: _Where, element: Element) -> list[Node]:
        """A data member met while unrolling: split in place, a branch to split, or whole."""
        branch = _joined(at.name, _full_name(element))
        held = _class_of(element)
        if at.split > 1 and element[0] in ("TStreamerObject", "TStreamerObjectAny"):
            return self.split_object(at, element, branch)
        if element[0] in CONTAINERS:
            return [self.member(branch, at.owner, at.fid, 0 if at.btype else at.split - 1,
                                at.btype, at.parent, at.path)]  # fmt: skip
        if at.btype not in (CLONES_MEMBER, STL_MEMBER) and held == CLONES_CLASS:
            return [self.member(branch, at.owner, at.fid, at.split - 1, at.btype, at.parent,
                                at.path)]  # fmt: skip
        whole = self.member(branch, at.owner, at.fid, 0, at.btype, at.parent, at.path)
        return [whole._replace(btype=at.btype)]

    def split_object(self, at: _Where, element: Element, branch: str) -> list[Node]:
        """An object member held by value, at a split level above one: whole if it cannot be
        split, a branch of its own if it is a ``TClonesArray``, else its members in its place."""
        held = str(element[8])
        if self.cannot_split(element):
            return [self.member(branch, at.owner, at.fid, 0, at.btype, at.parent, at.path)]
        if held == CLONES_CLASS:
            level = 0 if at.btype in (CLONES_MEMBER, STL_MEMBER) else at.split - 1
            return [self.member(branch, at.owner, at.fid, level, at.btype, at.parent, at.path)]
        path = (*at.path, str(element[1]))
        return list(self.unroll(branch, at.parent, held, at.split - 1, at.btype, path))

    # -- TStreamerElement::CannotSplit and TClass::CanSplit -----------------------------------

    def cannot_split(self, element: Element) -> bool:
        """``TStreamerElement::CannotSplit``: a member ROOT writes whole whatever the level."""
        if str(element[2]).startswith("||"):
            return True
        held = _class_of(element)
        if held is None or element[0] in CONTAINERS:  # see :meth:`container`
            return False
        if _a_pointer(element) and held != CLONES_CLASS:
            return True
        if int(element[3]) in UNSPLIT_ARRAYS:
            return True
        return not self.can_split(held)

    def can_split(self, classname: str) -> bool:
        """``TClass::CanSplit``: ``TObject``, ``TNamed`` and ``TClonesArray`` do, a class
        streaming itself does not, and a class of the program's does when it holds anything."""
        if classname in SPLITTABLE:
            return True
        if classname in SELF_STREAMING:
            return False
        if self.catalogue.declared(classname) is None:
            raise UnsupportedFeatureError(
                f"a split object holds a {classname}, one of ROOT's classes this writer does "
                f"not know how ROOT splits; give the branch split level 0 and it is written "
                f"whole"
            )
        return bool(self.elements(classname))

    def held_whole(self, node: Node) -> Node:
        """A branch holding its member whole, when the member is one this writer has written
        as ROOT does: a number, a fixed array of them or as many as another member says, a
        base at split level 1, a ``TString``, one of
        :data:`WRITTEN_WHOLE`, or a class the program declared held by value - which is the
        branch ROOT gives a class member at split level 1, where it splits the object's
        members and each member's own members stay whole inside it. A *fixed array* of a
        program's classes is the same shape with the array's records one after another in
        it - ``TStreamerElement::CannotSplit`` refuses the array, and the branch holds the
        whole of it - measured on the 6.40 oracle: the branch named with its dimensions,
        ``a4[42]``, one leaf typed the class, and ``kBranchAny``, the first fill's bit for a
        childless sub-branch whose streamer type is past ``kObject``. A container is one
        record. Anything else, a pointer, keeps the whole object unsplit, which is how it
        was written before."""
        if _counts_numbers(node):
            title = "" if node.btype == CLONES_MEMBER else f"{node.name}[{_counter(node.element)}]"
            return node._replace(title=title)
        if _itself(node) or _a_container(node) or self._an_object(node) or _one_pointed_at(node):
            return node
        raise UnsupportedFeatureError(
            f"{node.owner}::{node.element[1]} is a member this writer does not write into a branch "
            f"of its own yet; give the branch split level 0 and the object is written whole"
        )


    def _an_object(self, node: Node) -> bool:
        """Is it an object held by value, or a fixed array of them, this writer lays out?"""
        stype, held = node.stype, _class_of(node.element)
        if stype in (OBJECT, ANY) and held in WRITTEN_WHOLE:
            return True
        if stype in UNSPLIT_ARRAYS:
            if node.btype == CLONES_MEMBER and stype in RECORDED:
                return False
            stype -= OFFSET_L
        declared = stype in (OBJECT, ANY) and _declared_class(self.catalogue, node.element)
        return declared or stype in (TSTRING, *ITSELF)


#: The classes of ROOT's a member of a split object is written whole by here, each as its own
#: streamer writes it - checked against ROOT 6.40's own baskets.
WRITTEN_WHOLE = frozenset({"TVector3", "TRef", "TRefArray"})


def _declared_class(catalogue: Catalogue, element: Element) -> bool:
    """Is the class of ``element`` one the program declared - a member, or a fixed array of
    them, a branch of its own holds whole, as ROOT holds a class member at split level 1
    and the array ``CannotSplit`` refuses?

    The stype gate that brings a call here - ``61`` or ``62``, ``kObject`` or ``kAny``, by
    value, or either with ``kOffsetL`` for the array - has already settled the element's
    kind and its not being a pointer, exactly as the ``WRITTEN_WHOLE`` arm beside it trusts
    the same gate."""
    held = _class_of(element)
    return held is not None and catalogue.declared(held) is not None


class _Where(NamedTuple):
    """Where ``Unroll`` is in its walk: the branch's name so far, the class the branches are
    parented to, the class being unrolled and its element's place, the split level, the
    ``fType`` its branches get and the path to the object holding the element."""

    name: str
    parent: str
    owner: str
    fid: int
    split: int
    btype: int
    path: tuple[str, ...]


def _counted(node: Node, index: str) -> Node:
    """A member of the objects of a ``TClonesArray`` as ``BuildTitle`` leaves it: ``fType`` 31,
    titled with its own name - no dimensions - and the array's count, ``fX[fHits_]``."""
    own = node.shown.rpartition(".")[2].partition("[")[0]
    return node._replace(btype=CLONES_MEMBER, title=f"{own}[{index}]")


def _members(value: Any) -> Mapping[str, Any]:
    """The members of an object as plain data holds it: an instance's, or a row's own."""
    if isinstance(value, (Instance, Record)):
        return value.members
    return value if isinstance(value, Mapping) else {}


def _at(value: Any, path: tuple[str, ...]) -> Any:
    """The object ``path`` leads to from ``value``, before any step into a collection."""
    for step in path:
        value = _members(value).get(step)
    return value


def _objects(value: Any, path: tuple[str, ...]) -> list[Any]:
    """Every object ``path`` leads to: one, or each object of the ``TClonesArray`` it steps into."""
    if EACH not in path:
        return [_at(value, path)]
    at = path.index(EACH)
    held = _at(value, path[: at - 1])
    clones = _members(held).get(path[at - 1])
    items = clones.items if isinstance(clones, Clones) else []
    found: list[Any] = []
    for item in items:
        found += _objects(item, path[at + 1 :])
    return found


# -- the branches, and each entry's values for their columns ---------------------------------


def _number(stype: int) -> bool:
    """Is a member of this streamer type one plain number, which a column packs itself?"""
    return stype in BASIC and stype != BITS


def _numbers(stype: int) -> bool:
    """Is it a fixed array of plain numbers, ``UShort_t fEventTime[3]``?"""
    return OFFSET_L < stype < OFFSET_P and _number(stype - OFFSET_L)


def _itself(node: Node) -> bool:
    """Is it a number, a fixed array of them, or a base not in a collection's objects?"""
    kind = node.element[0]
    if kind == "TStreamerBase":
        return node.btype != CLONES_MEMBER
    return kind == "TStreamerBasicType" and (node.stype in BASIC or _numbers(node.stype))


def _a_container(node: Node) -> bool:
    """Is it one container or ``std::string``, held by value and not by a collection's objects?"""
    return node.btype != CLONES_MEMBER and node.stype == STL and bool(node.element[8])


def _one_pointed_at(node: Node) -> bool:
    """Is it a pointer to one object, or to C's characters, ``TRefArray *fHighPt``? Each entry
    holds what is pointed at whole. Not in a collection's objects: ROOT's buffer names a class
    once for all of an entry's rows, where the rows are streamed here each on its own."""
    return node.stype == CHAR_STAR or (node.btype != CLONES_MEMBER and node.stype in (63, 64))


def _counts_numbers(node: Node) -> bool:
    """Is it as many plain numbers as another member says, ``Float_t *fX; //[fN]``?"""
    return node.element[0] == "TStreamerBasicPointer" and _number(node.stype - OFFSET_P)


def _counter(element: Element) -> str:
    """The member a counted array's comment names."""
    return str(element[9][1])


def _counter_branch(node: Node) -> str:
    """The branch of a counted array's counter: the one named beside it."""
    prefix, dot, _name = node.name.rpartition(".")
    return f"{prefix}{dot}{_counter(node.element)}"


def _column(node: Node, size: int) -> Any:
    """The column a leaf's branch fills: numbers packed by their type, rows of them for every
    object of a collection, strings, or what the member's own writer made of it."""
    stype, comment = node.stype, str(node.element[2])
    if node.btype != CLONES_MEMBER:
        if stype == COUNTER:
            return CounterColumn(node.name, stype, comment, size)
        if _number(stype):
            return MemberColumn(node.name, stype, comment, size)
        column = StreamedColumn(node.name, size)
        if _counts_numbers(node):  # as long as its counter says, behind the count it streams
            column.shape = (1, BASIC[stype - OFFSET_P][1])
        return column
    if _number(stype):
        return MemberRows(node.name, stype, comment, size)
    if _numbers(stype):
        return MemberRows(node.name, stype - OFFSET_L, comment, size)
    if stype == TSTRING:
        return StringRows(node.name, size)
    return StreamedColumn(node.name, size)


def _width(stype: int) -> int:
    """The ``fLenType`` ``TLeafElement`` gives a member: its numbers' width, else nothing -
    a counter's included, which ``TLeafElement`` has no width for."""
    if stype == COUNTER:
        return 0
    offset = OFFSET_P if OFFSET_P < stype < OBJECT else OFFSET_L if _numbers(stype) else 0
    bare = stype - offset
    return BASIC[bare][1] if _number(bare) else 0


def _leaf(node: Node, count: Any = None) -> ElementLeaf:
    """The ``TLeafElement`` of a member's branch, named as the branch was before ``BuildTitle``
    titled it - without a fixed array's dimensions - and holding the array's length."""
    length = max(1, int(node.element[5]))
    name = node.name.partition("[")[0]
    held = _class_of(node.element) if node.stype >= OBJECT and node.stype != TSTRING else None
    held = "BASE" if node.element[0] == "TStreamerBase" else held  # TStreamerBase's type name
    held = str(node.element[8]) if node.stype in POINTERS else held  # with its star
    counted = f"{name}[{_counter(node.element)}]" if _counts_numbers(node) else ""
    return ElementLeaf(name, node.shown, _width(node.stype), node.fid, node.stype, count,
                       held or "", length=length, counted=counted)  # fmt: skip


@dataclass(frozen=True)
class SplitDeclared(Spec):
    """An object of a program's class split as ``TTree::Branch`` splits one: :func:`unrolled`'s
    branches, the descriptions the file carries of the program's classes, and ROOT's classes it
    uses besides.

    ``processes`` gives, for a referenced object's ``fUniqueID``, the index the file being
    written numbers that object's process by - what ``TStreamerInfo`` writes after the
    ``fBits`` of an object a ``TRef`` names, and only the layer that knows the processes knows.
    """

    classname: str
    checksum: int
    version: int
    nodes: tuple[Node, ...]
    catalogue: Catalogue
    described: tuple[Described, ...] = ()
    used: tuple[str, ...] = ()
    processes: Callable[[int], int] | None = None

    def build(self, name: str, basket_size: int) -> Branch:
        size = self._size(basket_size)
        info = ElementInfo(self.classname, "", "", self.checksum, self.version, TOP, MEMBER,
                           NOT_A_MEMBER)  # fmt: skip
        top = ElementLeaf(name, name, 0, TOP, NOT_A_MEMBER)
        made: dict[str, Branch] = {}
        children = [self._branch(node, size, made) for node in self.nodes]
        return self._roomed(Branch(name, name, self.split, NoBaskets(size), [top], info, children,
                                   self._top_flags()))  # fmt: skip

    def classes(self) -> tuple[str, ...]:
        """ROOT's classes the file describes for this branch: those an entry reached, and
        each one a member is written whole as - a ``TRefArray`` the catalogue never lays out.
        The program's own classes are not here: a class the catalogue declares is described
        by ``described`` instead, and a name in ``classes`` is looked up among ROOT's."""
        whole = (_class_of(node.element) for node in _walk(self.nodes)
                 if node.stype in (OBJECT, ANY, 63, 64))  # fmt: skip
        held = (n for n in whole if n and self.catalogue.declared(n) is None)
        return tuple(dict.fromkeys((*super().classes(), *self.used, *held)))

    def declared(self) -> tuple[Any, ...]:
        """The program's classes, each ``TClonesArray`` split here titled with what it holds."""
        held: dict[tuple[str, int], str] = {
            (node.owner, node.fid): node.clones for node in _walk(self.nodes)
            if node.btype == CLONES
        }  # fmt: skip
        return tuple(_holding(one, held) for one in self.described)

    def _info(self, node: Node, count: Any = None, inner: Any = None) -> ElementInfo:
        checksum, version, _elements = self.catalogue.info(node.owner)
        return ElementInfo(node.owner, node.parent, node.clones, checksum, version, node.fid,
                           node.btype, node.stype, count=count, inner=inner)  # fmt: skip

    def _flags(self, node: Node) -> int:
        """The bits a branch carries, as ROOT's own two passes leave them.

        The constructor's ``Init`` sets ``kBranchObject`` on a base's branch or an object's,
        when the class *declaring* it derives from ``TObject`` - it is the branch's class, and
        so what ROOT asks. The first fill's ``InitializeOffsets`` then leaves ``kBranchAny``,
        whatever the class, only on a branch with none under it whose streamer type is past
        ``kObject``: a member without a ``ClassDef``, an array of objects, ``TObject``,
        ``TNamed`` or an unsplit vector of objects. Writing an entry of a leaf with either
        puts its object in the buffer's map, which is the end of ``kDoNotUseBufferMap``.
        Measured on the 6.40 oracle over every kind of member and base of owners of both
        sorts, at split levels 1 to 99."""
        own = node.stype in SELF_REFERENCING and self.catalogue.tobject(node.owner)
        alone = node.leafy and not node.children
        past = alone and _streams_an_object(self.catalogue, node)
        kept = ELEMENT_BITS if not alone or not (own or past) else WHOLE_BITS & ~BRANCH_OBJECT
        return kept | (BRANCH_OBJECT if own else 0) | (BRANCH_ANY if past else 0)

    def _top_flags(self) -> int:
        """The top's: of the class it holds, which is its own."""
        return ELEMENT_BITS | (
            BRANCH_OBJECT if self.catalogue.tobject(self.classname) else BRANCH_ANY
        )

    def _branch(
        self, node: Node, size: int, made: dict[str, Branch], holder: Branch | None = None
    ) -> Branch:
        """One node's branch, and the branches under it. What counts its rows is ``holder``, and
        an array's numbers the branch of its counter, among those ``made`` before it."""
        if node.btype == CLONES:
            return self._clones(node, size)
        if not node.leafy:
            kids = [self._branch(kid, size, made, holder) for kid in node.children]
            own = StreamedColumn(node.name, size) if node.bare else NoBaskets(size)
            return Branch(node.name, node.shown, node.split, own, [], self._info(node), kids,
                          self._flags(node))  # fmt: skip
        return self._leafy(node, size, made, holder)

    def _leafy(
        self, node: Node, size: int, made: dict[str, Branch], holder: Branch | None
    ) -> Branch:
        """A branch with a leaf of its own, kept among those ``made``."""
        inner = made.get(_counter_branch(node)) if _counts_numbers(node) else None
        if holder is None:
            holder, inner = inner, None  # what counts the numbers is all that counts anything
        count = holder.own[0] if holder is not None else None
        column = Idle(size) if node.idle else _column(node, size)
        kind = CollectionBranch if isinstance(column, CounterColumn) else Branch
        leaf = _leaf(node, count)
        branch = kind(node.name, node.shown, node.split, column, [leaf],
                      self._info(node, holder, inner), flags=self._flags(node))  # fmt: skip
        made[node.name] = branch
        return branch

    def _clones(self, node: Node, size: int) -> Branch:
        """A ``TClonesArray`` member: a branch counting its objects - ``fMaximum`` the most an
        entry held - and its members' branches, each pointing back at it."""
        leaf = ElementLeaf(node.title, node.title, 0, node.fid, node.stype, ranged=True)
        made: dict[str, Branch] = {}
        top = CollectionBranch(node.name, node.title, node.split, HeldCount(node.name, size),
                               [leaf], self._info(node),
                               flags=self._flags(node))
        top.children = [self._branch(kid, size, made, top) for kid in node.children]
        return top

    # -- one entry ------------------------------------------------------------------------

    def taken(self, instance: Instance) -> tuple[Any, ...]:
        """One entry: the value of every column, in the order the branches hold them."""
        return tuple(take(instance) for take in self._takers)

    @cached_property
    def _takers(self) -> list[Callable[[Instance], Any]]:
        """Each column's way into an entry, made once: the nodes are the same for every entry."""
        return [_taker(node, self) for node in _walk(self.nodes)]

    def whole(self, instance: Instance) -> dict[str, Any]:
        """What an entry of each branch filled with a base or an object whole holds."""
        return {node.name: _taker(node, self)(instance) for node in _walk(self.nodes) if node.bare}

    def placed_bits(self) -> list[tuple[str, tuple[str, ...]]]:
        """The ``fBits`` branch of every collection's objects, and the path to those objects."""
        return [(node.name, node.path) for node in _walk(self.nodes)
                if node.btype == CLONES_MEMBER and node.stype == BITS]  # fmt: skip

    def written(self, element: Element, row: Any) -> bytes:
        """One member of one object, as its element's writer streams it - a record of one of
        ROOT's own classes with its ``TObject``'s bits as ROOT 6.40 streams them into an entry,
        without the two only memory has."""
        members = dict(_members(row))
        members[element[1]] = _bare(members.get(element[1]))
        buf = WBuffer()
        buf.backrefs = True  # an entry names each class once
        _Writer(buf, self.catalogue).element(element, members)
        return buf.entry()

    def bits(self, row: Any) -> bytes:
        """``TObject::fBits`` as ``TStreamerInfo`` writes it into a split branch: masked of the
        two bits only memory has, and - for an object a reference names - the index of the
        process that numbered it after them."""
        members = _members(row)
        bits = int(members.get("fBits", 0)) & ~MEMORY_BITS
        if not bits & REFERENCED:
            return struct.pack(">I", bits)
        unique = int(members.get("fUniqueID", 0))
        process = self.processes(unique) if self.processes is not None else 0
        return struct.pack(">IH", bits, process)


def _holding(described: Described, held: Mapping[tuple[str, int], str]) -> Described:
    """A class's description as ``TBranchElement::Init`` leaves it once it has split the
    ``TClonesArray`` members ``held`` names: ``tracks (Track)``, the class on the end of the
    title. Nothing else in the file says it to a reader that has no dictionary, whose
    ``TStreamerInfo::New`` makes the array from it - and which, told nothing, makes an array
    of no class and crashes on the first entry."""
    elements = tuple(
        _titled(element, held.get((described.name, fid), ""))
        for fid, element in enumerate(described.described)
    )
    return described._replace(described=elements)


def _titled(element: Element, held: str) -> Element:
    title = str(element[2])
    if not held or f"({held})" in title:
        return element
    return (*element[:2], f"{title} ({held})", *element[3:])


def _walk(nodes: tuple[Node, ...]) -> list[Node]:
    """Every node whose branch fills a column, in the order the branches hold their columns."""
    found: list[Node] = []
    for node in nodes:
        if (node.leafy or node.btype == CLONES or node.bare) and not node.idle:
            found.append(node)
        found += _walk(node.children)
    return found


def _taker(node: Node, spec: SplitDeclared) -> Callable[[Instance], Any]:
    """How one column's value comes out of an entry's object."""
    name = str(node.element[1])
    if node.btype == CLONES:
        return lambda instance: len(_held(instance, node.path, name))
    if node.btype == CLONES_MEMBER:
        return _rows_taker(node, spec)
    if _number(node.stype):
        return lambda instance: _members(_at(instance, node.path)).get(name, 0)
    if node.stype == BITS:
        return lambda instance: spec.bits(_at(instance, node.path))
    return lambda instance: spec.written(node.element, _at(instance, node.path))


def _held(instance: Instance, path: tuple[str, ...], member: str) -> list[Any]:
    clones = _members(_at(instance, path)).get(member)
    return clones.items if isinstance(clones, Clones) else []


def _rows_taker(node: Node, spec: SplitDeclared) -> Callable[[Instance], Any]:
    """How one member of every object of a collection comes out of an entry."""
    each = _row_values(node, spec)
    return lambda instance: each(_objects(instance, node.path))


def _row_values(node: Node, spec: SplitDeclared) -> Callable[[list[Any]], Any]:
    """One member of each of an entry's objects: numbers, a fixed array's numbers one object's
    after another's, strings, or the bytes each object's member streams to, end to end."""
    name, stype = str(node.element[1]), node.stype
    if _number(stype):
        return partial(_row_numbers, name)
    if _numbers(stype):
        return partial(_row_arrays, name)
    if stype == TSTRING:
        return partial(_row_strings, name)
    if stype == BITS:
        return partial(_row_bytes, spec.bits)
    return partial(_row_bytes, partial(spec.written, node.element))


def _row_numbers(name: str, rows: list[Any]) -> list[Any]:
    return [_members(row).get(name, 0) for row in rows]


def _row_arrays(name: str, rows: list[Any]) -> list[Any]:
    return [value for row in rows for value in _flat(_members(row).get(name))]


def _row_strings(name: str, rows: list[Any]) -> list[str]:
    return [str(_members(row).get(name) or "") for row in rows]


def _row_bytes(written: Callable[[Any], bytes], rows: list[Any]) -> bytes:
    return b"".join(written(row) for row in rows)


def _flat(value: Any) -> list[Any]:
    """A fixed array's values, however an object holds them: none for an array not there."""
    return [] if value is None else np.ravel(np.asarray(value)).tolist()


def _bare(value: Any) -> Any:
    """A record of one of ROOT's classes - a ``TRefArray`` - its ``TObject``'s bits without
    ``kIsOnHeap`` and ``kNotDeleted``, which ``TObject::Streamer`` leaves out of what it writes;
    any other value as it is."""
    held = value.members if isinstance(value, Record) else None
    base = held.get("TObject") if isinstance(held, Mapping) else None
    if not isinstance(base, Mapping):
        return value
    bits = int(base.get("fBits", 0)) & ~MEMORY_BITS
    members = {**held, "TObject": {**base, "fBits": bits}}  # type: ignore[dict-item]
    return Record(value.classname, members, value.title, value.name)
