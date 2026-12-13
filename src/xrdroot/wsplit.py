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
- a counted array of numbers (``Float_t *fX; //[fN]``) is one branch pointing at its
  counter's, with a marker byte before each entry's values;
- a member of a class that streams itself (``TString``, ``TVector3``, ``TRefArray``), or a
  pointer to anything but a ``TClonesArray``, is one branch holding the member whole.

The branches are worked out once, as :class:`Node` data, from the catalogue of the program's
classes and from one object the branch was given - which is where a ``TClonesArray`` says the
class of what it holds. :class:`SplitDeclared` builds the writer's branches from them, and
takes each entry's values for their columns out of an :class:`~.wdobjects.Instance`.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cached_property, partial
from typing import Any, NamedTuple

import numpy as np

from .errors import UnsupportedFeatureError
from .wbranch import (
    ELEMENT_BITS,
    NOT_A_MEMBER,
    TOP,
    Branch,
    CollectionBranch,
    Described,
    ElementInfo,
    ElementLeaf,
    NoBaskets,
    Spec,
)
from .wcolumns import (
    CounterColumn,
    HeldCount,
    MemberColumn,
    MemberRows,
    StreamedColumn,
    StringRows,
)
from .wdeclared import Catalogue
from .wdobjects import Clones, Instance, _Writer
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
#: The streamer types of a pointer to an object, which ROOT does not split but to a clones array.
POINTERS = frozenset({63, 64, 68, 69})
#: ROOT's one array of objects that splits.
CLONES_CLASS = "TClonesArray"
#: The classes of ROOT's a member of which is written whole: each streams itself by hand, and
#: ``TClass::CanSplit`` says no to a class with a streamer of its own.
SELF_STREAMING = frozenset({
    "TString", "TVector3", "TVector2", "TLorentzVector", "TRef", "TRefArray", "TBits",
    "TDatime", "TArrayC", "TArrayS", "TArrayI", "TArrayL", "TArrayL64", "TArrayF", "TArrayD",
    "TObjArray", "TList", "THashList", "TMap", "TUUID",
})  # fmt: skip
#: ``kTObject``: the streamer type of a ``TObject`` base.
TOBJECT_BASE = 66
#: ``kCounter``: the streamer type of an ``Int_t`` another member's length is.
COUNTER = 6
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
        if element[0] == "TStreamerSTL":
            raise UnsupportedFeatureError(
                f"{owner}::{element[1]} is a container, and a container member of a split "
                f"object is not split here yet; give the branch split level 0 and it is "
                f"written whole"
            )
        if node.stype in (OBJECT, ANY) and not _a_pointer(element):
            return self.object_member(node)
        return self.held_whole(node)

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
        if element[0] == "TStreamerSTL":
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
        if held is None or element[0] == "TStreamerSTL":  # a container: see :meth:`member`
            return False
        if _a_pointer(element) and held != CLONES_CLASS and element[0] != "TStreamerSTL":
            return True
        if int(element[3]) in UNSPLIT_ARRAYS:
            return True
        return not self.can_split(held)

    def can_split(self, classname: str) -> bool:
        """``TClass::CanSplit``: ``TObject`` and ``TClonesArray`` do, a class streaming itself
        does not, and a class of the program's does when it holds anything at all."""
        if classname in ("TObject", CLONES_CLASS):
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

    def counted_array(self, node: Node) -> bool:
        """Is the member ``Float_t *fX; //[fN]``, ``fN`` a member of the same class before it,
        and one such for the whole object? One array per object of a ``TClonesArray`` is
        counted twice over - ``fBranchCount2`` - and is not written here."""
        element = node.element
        if element[0] != "TStreamerBasicPointer" or not _counted_numbers(node.stype):
            return False
        before = [str(other[1]) for other in self.elements(node.owner)[: node.fid]]
        return node.btype == MEMBER and str(element[9][1]) in before

    def held_whole(self, node: Node) -> Node:
        """A branch holding its member whole, when the member is one this writer has written
        as ROOT does: a number or a fixed array of them, a ``TString``, one of
        :data:`WRITTEN_WHOLE`, or a class the program declared held by value - which is the
        branch ROOT gives a class member at split level 1, where it splits the object's
        members and each member's own members stay whole inside it. A *fixed array* of a
        program's classes is the same shape with the array's records one after another in
        it - ``TStreamerElement::CannotSplit`` refuses the array, and the branch holds the
        whole of it - measured on the 6.40 oracle: the branch named with its dimensions,
        ``a4[42]``, one leaf typed the class, and ``kBranchAny``, the first fill's bit for a
        childless sub-branch whose streamer type is past ``kObject``. A base is whole in its
        branch at split level 1 too, the record it is in the object. Anything else, a
        container or a pointer, keeps the whole object unsplit, which is how it was
        written before."""
        element = node.element
        if self.counted_array(node):
            return node._replace(title=f"{node.name}[{element[9][1]}]")
        if self.written_alone(element):
            return node
        raise UnsupportedFeatureError(
            f"{node.owner}::{element[1]} is a member this writer does not write into a branch "
            f"of its own yet; give the branch split level 0 and the object is written whole"
        )

    def written_alone(self, element: Element) -> bool:
        """Is this a member, or a base, whose own bytes are what its branch holds: see
        :meth:`held_whole`?"""
        stype = int(element[3])
        if stype in OBJECT_MEMBERS:
            ours = stype in (OBJECT, ANY) and _class_of(element) in WRITTEN_WHOLE
            return ours or _declared_class(self.catalogue, element)
        numbers = element[0] == "TStreamerBasicType" and (stype in BASIC or _numbers(stype))
        return numbers or stype in (TSTRING, TOBJECT_BASE)


#: An object held by value, a fixed array of them, or a base: an object where it stands.
OBJECT_MEMBERS = frozenset({OBJECT, ANY, OBJECT + OFFSET_L, ANY + OFFSET_L, BASE_TYPE})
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
    if isinstance(value, Instance):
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


def _counted_numbers(stype: int) -> bool:
    """Is it an array of plain numbers another member counts, ``Float_t *fX; //[fN]``?"""
    return OFFSET_P < stype < OBJECT and _number(stype - OFFSET_P)


def _column(node: Node, size: int) -> Any:
    """The column a leaf's branch fills: numbers packed by their type, rows of them for every
    object of a collection, strings, or what the member's own writer made of it."""
    stype, comment = node.stype, str(node.element[2])
    if node.btype != CLONES_MEMBER:
        if _number(stype):
            kind = CounterColumn if stype == COUNTER else MemberColumn
            return kind(node.name, stype, comment, size)
        return StreamedColumn(node.name, size)
    if _number(stype):
        return MemberRows(node.name, stype, comment, size)
    if _numbers(stype):
        return MemberRows(node.name, stype - OFFSET_L, comment, size)
    if stype == TSTRING:
        return StringRows(node.name, size)
    return StreamedColumn(node.name, size)


def _width(stype: int) -> int:
    """The ``fLenType`` ``TLeafElement`` gives a member: its numbers' width, else nothing -
    and nothing for a ``kCounter``, which its constructor's list of types leaves out."""
    if stype == COUNTER:
        return 0
    bare = stype - OFFSET_L if _numbers(stype) else stype
    bare = bare - OFFSET_P if _counted_numbers(bare) else bare
    return BASIC[bare][1] if _number(bare) else 0


def _leaf(node: Node, count: Any = None) -> ElementLeaf:
    """The ``TLeafElement`` of a member's branch, named as the branch was before ``BuildTitle``
    titled it - without a fixed array's dimensions - and holding the array's length."""
    length = max(1, int(node.element[5]))
    name = node.name.partition("[")[0]
    held = _class_of(node.element) if node.stype >= OBJECT and node.stype != TSTRING else None
    if node.element[0] == "TStreamerBase":
        held = "BASE"  # a base's TStreamerElement::GetTypeName, whatever its class
    return ElementLeaf(name, node.shown, _width(node.stype), node.fid, node.stype, count,
                       held or "", length=length)  # fmt: skip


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
        children = [self._branch(node, size) for node in self.nodes]
        _count_arrays(children)
        return Branch(name, name, self.split, NoBaskets(size), [top], info, children,
                      self._flags(self.classname, top=True))  # fmt: skip

    def classes(self) -> tuple[str, ...]:
        """ROOT's classes the file describes for this branch: those an entry reached, and
        each one a member is written whole as - a ``TRefArray`` the catalogue never lays out.
        The program's own classes are not here: a class the catalogue declares is described
        by ``described`` instead, and a name in ``classes`` is looked up among ROOT's."""
        whole = (_class_of(node.element) for node in _walk(self.nodes)
                 if node.stype in (OBJECT, ANY))  # fmt: skip
        held = (n for n in whole if n and self.catalogue.declared(n) is None)
        return tuple(dict.fromkeys((*super().classes(), *self.used, *held)))

    def declared(self) -> tuple[Any, ...]:
        return self.described

    def _info(self, node: Node, count: Any = None) -> ElementInfo:
        checksum, version, _elements = self.catalogue.info(node.owner)
        return ElementInfo(node.owner, node.parent, node.clones, checksum, version, node.fid,
                           node.btype, node.stype, count=count)  # fmt: skip

    def _flags(self, owner: str, stype: int = BASE_TYPE, children: tuple[Node, ...] = (),
               top: bool = False) -> int:  # fmt: skip
        """The bits a branch carries, as ROOT's own two passes leave them.

        The constructor's ``Init`` sets ``kBranchObject`` - or for a class not deriving from
        ``TObject`` ``kBranchAny`` - on the top and on a base or an object member, an object
        pointer among them, whose class may point back at itself; the first fill's
        ``InitializeOffsets`` then sets ``kBranchAny``, whatever the class, on a sub-branch
        with no branches under it whose member's streamer type is past ``kObject``, and takes it
        off any other: a base that is no ``TObject`` has neither bit - which is
        how a class member without a ``ClassDef`` held whole (``kAny``) comes to carry the
        bit, the branch a level-1 split gives it. ``owner`` is the branch's own class - for
        the top the class it holds, for a member the class the member is - because ROOT asks
        ``CanSelfReference`` of the branch's class, not of the class that declared the member."""
        if stype in (ANY, ANY + OFFSET_L, OBJECT + OFFSET_L) and not children:
            # InitializeOffsets' law, whatever the class: every class that reaches here is a
            # plain one that may point back at itself, because CanSelfReference's two
            # exclusions live outside the callers - a ``TString`` member's ``kTString`` is not
            # in SELF_REFERENCING, and a container member is refused a split before this.
            # The array's own stype - ``kAny`` or ``kObject`` with ``kOffsetL`` - is past
            # ``kObject`` too and childless, so it carries the same bit even when the class
            # derives from ``TObject``, whose ``kBranchObject`` the constructor's list never
            # gives an array.
            return ELEMENT_BITS | BRANCH_ANY
        if stype not in SELF_REFERENCING:
            return ELEMENT_BITS
        if self.catalogue.tobject(owner):
            return ELEMENT_BITS | BRANCH_OBJECT
        return ELEMENT_BITS | BRANCH_ANY * top

    def _branch(self, node: Node, size: int, holder: Any = None, count: Any = None) -> Branch:
        """One node's branch, and the branches under it."""
        if node.btype == CLONES:
            return self._clones(node, size)
        flags = self._flags(_class_of(node.element) or node.owner, node.stype, node.children)
        if not node.leafy:
            kids = [self._branch(kid, size, holder, count) for kid in node.children]
            return Branch(node.name, node.shown, node.split, NoBaskets(size), [], self._info(node),
                          kids, flags)  # fmt: skip
        # A counter's branch keeps the most it counted, as the count of a collection's does.
        kind = CollectionBranch if node.stype == COUNTER else Branch
        return kind(node.name, node.shown, node.split, _column(node, size), [_leaf(node, count)],
                    self._info(node, holder), flags=flags)  # fmt: skip

    def _clones(self, node: Node, size: int) -> Branch:
        """A ``TClonesArray`` member: a branch counting its objects - ``fMaximum`` the most an
        entry held - and its members' branches, each pointing back at it."""
        leaf = ElementLeaf(node.title, node.title, 0, node.fid, node.stype)
        top = CollectionBranch(node.name, node.title, node.split, HeldCount(node.name, size),
                               [leaf], self._info(node),
                               flags=self._flags(_class_of(node.element) or node.owner,
                                                 node.stype))
        top.children = [self._branch(kid, size, top, leaf) for kid in node.children]
        return top

    # -- one entry ------------------------------------------------------------------------

    def taken(self, instance: Instance) -> tuple[Any, ...]:
        """One entry: the value of every column, in the order the branches hold them."""
        return tuple(take(instance) for take in self._takers)

    @cached_property
    def _takers(self) -> list[Callable[[Instance], Any]]:
        """Each column's way into an entry, made once: the nodes are the same for every entry."""
        return [_taker(node, self) for node in _walk(self.nodes)]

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
        _Writer(buf, self.catalogue).element(element, members)
        return bytes(buf.data)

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


def _all(branches: list[Branch]) -> list[Branch]:
    """The branches and every one under them, in their order."""
    return [found for branch in branches for found in (branch, *_all(branch.children))]


def _count_arrays(branches: list[Branch]) -> None:
    """Point every counted array's branch and leaf at its counter's, as the constructors of
    ``TBranchElement`` and ``TLeaf`` do.

    The branch finds its counter beside it, ``in.fN`` for ``in.fX``. The leaf's own
    constructor looks for one named by the bare ``fN`` of its title ``in.fX[fN]``: finding it,
    it flags it ``fIsRange``; not finding it, it leaves the array's leaf named with its
    brackets and of length -1, which is how ROOT's files have it. ROOT looks among the whole
    tree's leaves, where only this object's are known here.
    """
    every = _all(branches)
    branch_named = {branch.name: branch for branch in every}
    leaf_named = {leaf.name: leaf for branch in every for leaf in branch.own}
    for branch in every:
        if not _counted_numbers(branch.info.stype):
            continue
        (leaf,), counter = branch.own, branch.title.partition("[")[2].rstrip("]")
        beside = branch_named[branch.name[: branch.name.rfind(".") + 1] + counter]
        branch.info = branch.info._replace(count=beside)
        leaf.count = beside.own[0]
        if counter in leaf_named:
            leaf_named[counter].ranged = True
        else:
            leaf.name, leaf.length = leaf.title, -1


def _walk(nodes: tuple[Node, ...]) -> list[Node]:
    """Every node whose branch fills a column, in the order the branches hold their columns."""
    found: list[Node] = []
    for node in nodes:
        if node.leafy or node.btype == CLONES:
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
