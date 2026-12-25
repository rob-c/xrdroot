"""``CloneTree`` and ``CopyTree``: a tree's branches, and some of its entries, as a new tree.

A clone has a slot for every active leaf of the tree it came from, each
reading - as ROOT's clone shares its branches' buffers - the value that tree
last read into it, so ``CloneTree(0)`` followed by a loop of ``GetEntry`` and
``Fill`` copies the entries the loop chooses. Whatever the clone is to start
with - every entry, the first ``n``, or those a selection keeps - is copied
across whole columns at a time rather than an entry at a time.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...interp import IS_REFERENCED, PID_OFFSET, UID_MASK, Each, Values
from ...streamers import read_infos
from ...tree import Jagged
from ...wbranch import (
    BITS_TYPE,
    CLONES,
    CLONES_MEMBER,
    DeclaredWhole,
    Described,
    Room,
    clones_members,
)
from ...winfo import INFOS
from ...wsplit import _number, _walk
from .addresses import Address
from .objects import ROWS, ClonedObject, ClonedSlot
from .store import OBJECT, Slot, memory_tree
from .stored import source_process, stored

__all__ = ["Follow", "clone", "subset"]

#: Type codes whose width is the platform's, and the ones that are not.
PLATFORM = {"l": "q", "L": "Q"}

#: The members of a split collection's objects that a file does not read out of the entry:
#: ``TObject``'s identifier, and the bits that say a reference may point at the object.
NUMBERED_MEMBERS = ("fUniqueID", "fBits")

#: Where a ``TBranchElement``'s element tuple keeps its ``fID``: ``-2`` names the top of
#: a branch holding the whole class it names, split as members under it.
FID = 4


class Follow(Address):
    """A clone's address: whatever the tree it was cloned from holds for one leaf now."""

    room = None

    def __init__(self, tree: Any, column: str, sized: bool, text: bool, spelled: str = "") -> None:
        self.tree = tree
        self.column = column
        self.sized = sized
        self.text = text
        #: The container's own class when this leaf holds one - what the clone's branch
        #: record names; empty for a leaf of numbers, which names none.
        self.type_name = spelled

    def get(self, count: int | None = None) -> Any:
        bound = self.tree._addresses.get(self.column)
        if bound is not None:
            return bound.get(count)
        value = self.tree._current(self.column)
        if value is None:
            return self._filled(count)
        if count is None:
            return value.item() if isinstance(value, np.generic) else value
        return np.asarray(value).reshape(-1)[:count]

    def _filled(self, count: int | None) -> Any:
        """The source's own fill buffer, for a source that has read no entry yet.

        ``CloneTree(0)`` copies each branch's address, so a clone filled before its source
        read anything reads the variable the source's branch was declared with - ROOT's
        ``execbref`` fills a clone of a tree that was never filled. Once an entry *has* been
        read the entry is the source of truth, and this must not be consulted, or an entry
        the clone has not reached would look like the one last read.
        """
        own = self.tree._own_addresses.get(self.column)
        if own is None:
            raise ValueError(
                f"the clone reads {self.column!r} from the entry {self.tree.GetName()!r} last "
                f"read, and it has read none yet; call GetEntry on it before Fill"
            )
        return own.get(count)

    def put(self, value: Any) -> None:
        """Nothing: a clone's leaves are the other tree's, which ``GetEntry`` fills there."""


def _live_objects(tree: Any, branch: str) -> Any:
    """The objects the source tree holds for one collection, or ``None`` if it holds none."""
    address = getattr(tree, "_addresses", {}).get(branch)
    held = None if address is None else address.get()
    return None if held is None or isinstance(held, (int, float)) else held


class Live(Follow):
    """A collection's identifier, read from the objects the tree was given rather than the entry.

    ``fUniqueID`` and ``fBits`` are not values of the entry a file wrote: they say which process
    numbered an object and that a reference may point at it, and ``GetEntry`` does not settle
    them - ``TProcessID::AssignID`` numbers an object the moment a ``TRef`` is made to it, which
    is after the entry was read. So a collection the tree was handed (``SetBranchAddress``) has
    identifiers its entry never held, and a clone has to copy them
    (roottest/root/io/tree/test-rcr). Every other member is still the entry's: a reference among
    them is streamed from what the entry described, not from the object it was made of.
    """

    def __init__(self, tree: Any, column: str, member: str, branch: str, source: Any) -> None:
        super().__init__(tree, column, False, False)
        self.member = member
        self.branch = branch
        #: The directory these objects were read from, whose ``ProcessID`` records the file
        #: being written has to hold before it numbers anything of its own.
        self.source = source

    def get(self, count: int | None = None) -> Any:
        objects = _live_objects(self.tree, self.branch)
        if objects is None:  # the tree holds no objects of it: the entry is all there is
            return super().get(count)
        if self.member == "fBits":
            # The heap's own bits go to the file as ROOT's own objects carry them: this branch is
            # one member of a record nobody writes for the object, so nothing puts them back.
            return [int(obj._bitword()) for obj in objects]
        _carried_records(self.source)
        return [_identifier(obj) for obj in objects]


def _identifier(obj: Any) -> int:
    """The ``fUniqueID`` the file being written gives ``obj``: its number under the byte of the
    ``ProcessID`` record that holds it - that record's index plus :data:`~xrdroot.interp.PID_OFFSET`
    - or what it already says for an object no process ever numbered.
    """
    number = int(obj.GetUniqueID())
    if not obj.TestBit(IS_REFERENCED):  # nothing numbered it, so there is no record to name
        return number
    index = _process_index(_process_of(obj, number))
    return number if index < 0 else (number & UID_MASK) | ((index + PID_OFFSET) << 24)


def _process_of(obj: Any, number: int) -> Any:
    """The session's process that numbered ``obj``, which its identifier's byte names."""
    from ..core.references import TProcessID

    return TProcessID.GetProcessWithUID(number, obj)


def _process_index(pid: Any) -> int:
    """The index the file being written gives ``pid``'s record, or ``-1`` for a file that is
    not being written.

    The index is left on the process, because an identifier and a ``TRef`` written after it
    name the same record and nothing else can say which one the file made: a reference's
    ``fPID`` is an index among the file's ``ProcessID`` records, not among the session's
    processes, and the two differ as soon as the file wrote another process's record first -
    which a clone's carrying the records of the file it copies does
    (roottest/root/io/tree/test-rcr2, where the session numbers the copied file's process
    first and the file being written numbers it second).
    """
    from ..core.directories import current_file

    file = current_file()
    index = -1 if file is None or pid is None else int(file.WriteProcessID(pid))
    if index >= 0:
        pid._file_index = index
    return index


def _carried_records(source: Any) -> None:
    """The file being written given a ``ProcessID`` record for each one the file a clone copies
    had, at the index that file gave it.

    A reference, and an identifier whose object a *file's* process numbered, name their process
    by the index of a record, and a clone copies both, so the source's records have to be
    written in the source's own order. They are written before the file numbers anything of its
    own: the session's process would otherwise take the first index, and every copied index
    would name another process (roottest/root/io/tree/test-rcr).
    """
    from ..core.directories import current_file

    file = current_file()
    if file is None:
        return
    index = 0
    process = source_process(source, index)
    while process is not None:
        file.WriteProcessID(process)
        index += 1
        process = source_process(source, index)


def _code(sample: Any) -> str:
    dtype = sample.content.dtype if isinstance(sample, Jagged) else np.asarray(sample).dtype
    return str(PLATFORM.get(dtype.char, dtype.char))


def _wanted(tree: Any) -> list[Any]:
    """The leaves a clone takes: every active one, and the counters those need."""
    leaves = tree._leaves()
    active = _active(tree, leaves)
    return [leaf for leaf in leaves if leaf.column in active]


def _active(tree: Any, leaves: list[Any]) -> set[str]:
    """The columns switched on, and the counters of the arrays among them, which
    ``SetBranchStatus`` switches on again after whatever it switched off."""
    active = {leaf.column for leaf in leaves if tree._active(leaf.column)}
    return active | {leaf.counter for leaf in leaves if leaf.column in active and leaf.counter}


def _whole(leaf: Any, branch: Any) -> bool:
    """Is this a branch of one streamed object per entry, which a clone copies as its bytes?

    A split object is a branch per member and reads back member by member, so
    its leaves are copied as the columns they are; an unsplit one holds the
    whole object, and its class need not be one this process has.

    A column holding a list per entry - an :class:`~xrdroot.interp.Each` - is
    one member's values for every object of a split collection, not one streamed
    object, so ``Values`` alone does not make a branch a branch of whole
    objects: every base of every split class has such columns.
    """
    column = getattr(branch, "column", None)
    return (
        not leaf.text
        and leaf.classname != "TLeafObject"
        and isinstance(column, Values)
        and not isinstance(column, Each)
    )


def _infos(backing: Any) -> dict[str, tuple[int, int, tuple[Any, ...]]]:
    """What the file describes each class as: its checksum, version and elements."""
    source = getattr(backing, "_source", None)
    return dict(read_infos(source)) if source is not None else {}


def _object_spec(backing: Any, leaf: Any, branch: Any) -> Any:
    """The declaration a cloned branch of whole objects is written with.

    ROOT's fast clone moves such a branch's baskets without reading them, so
    the clone's file still needs the class described - and the description is
    the source file's own, which is all a reader of the clone has to go on.
    """
    classname = leaf.typename
    found = _infos(backing)
    if classname in INFOS or classname not in found:
        raise UnsupportedFeatureError(
            f"the branch {classname!r} holds whole objects of a class ROOT streams itself, "
            f"and a clone here copies only a class the file describes member by member, so "
            f"its bytes would not be written back as they were read; write the object's "
            f"members as columns of their own"
        )
    checksum, version, _elements = found[classname]
    described = tuple(Described(name, one[1], one[0], one[2]) for name, one in found.items())
    rooms = _rooms(getattr(branch, "record", None))
    return DeclaredWhole(classname, checksum, version, described, split=0, rooms=rooms)


def _rows(backing: Any, start: int, stop: int, selection: str | None,
          aliases: Mapping[str, str] | None = None) -> Any:  # fmt: skip
    """The entries asked for, numbered: a selection need not keep the same ones per column."""
    if not selection:
        return range(start, stop)
    return [
        int(row)
        for row in backing.arrays(["Entry$"], start, stop, cut=selection, aliases=aliases)["Entry$"]
    ]


def _read(backing: Any, leaves: list[Any], start: int, stop: int, selection: str | None,
          aliases: Mapping[str, str] | None = None) -> Any:  # fmt: skip
    """Every column's entries, a branch of whole objects read as the bytes a fast clone copies."""
    whole = [leaf.column for leaf in leaves if _whole(leaf, backing[leaf.column])]
    plain = [leaf.column for leaf in leaves if leaf.column not in whole]
    read = (
        backing.arrays(plain, start, stop, cut=selection or None, aliases=aliases) if plain else {}
    )
    return _objects_read(backing, whole, read, start, stop, selection, aliases)


def _objects_read(backing: Any, whole: list[str], read: Any, start: int,
                  stop: int, selection: str | None,
                  aliases: Mapping[str, str] | None = None) -> Any:  # fmt: skip
    """The columns read as values, and each branch of whole objects' entries among them."""
    if not whole:
        return read
    rows = _rows(backing, start, stop, selection, aliases)
    source = _directory(backing)
    for column in whole:
        read[column] = stored(backing[column], rows, source)
    return read


class Raw(Address):
    """A clone's address for a whole object: the bytes its source last read for one entry."""

    room = None

    def __init__(self, tree: Any, column: str) -> None:
        self.tree = tree
        self.column = column

    def get(self, count: int | None = None) -> Any:
        entry = getattr(self.tree, "_read_entry", -1)
        if entry is None or entry < 0:
            raise ValueError(
                f"the clone reads {self.column!r} from the entry {self.tree.GetName()!r} last "
                f"read, and it has read none yet; call GetEntry on it before Fill"
            )
        backing = self.tree._backing()
        return stored(backing[self.column], [entry], _directory(backing))[0]

    def put(self, value: Any) -> None:
        """Nothing: a clone's leaves are the other tree's, which ``GetEntry`` fills there."""


class Streamed:
    """A clone's slot for a branch of whole objects, whose entries are already streamed.

    It answers what a :class:`~.store.Slot` answers, so a store holds it beside
    the slots of numbers, but the column it fills is the class's bytes rather
    than a value read back - and the declaration it hands the writer is the
    file's own description of the class.
    """

    kind = OBJECT
    counter = None
    size = 1
    code = ""

    #: The tree's own name for the column this branch's entries are read from.
    source: str

    def __init__(self, name: str, title: str, spec: Any, address: Address, source: str) -> None:
        self.name = self.branch = name
        self.title = title
        self.address = address
        self.source = source
        self._spec = spec
        self.pending: list[Any] = []
        self.chunks: list[Any] = []

    def __repr__(self) -> str:
        return f"<Streamed {self.name!r} of {self._spec.classname}>"

    def read(self, counts: Any = None) -> Any:
        return self.address.get()

    def taken(self, read: Any) -> Any:
        """The bytes of this branch's objects, out of the columns read in one go."""
        return read[self.source]

    def keep(self, value: Any) -> None:
        self.pending.append(value)

    def seal(self) -> None:
        if self.pending:
            self.chunks.append(list(self.pending))
            self.pending = []

    def columns(self) -> dict[str, Any]:
        self.seal()
        return {self.name: [entry for chunk in self.chunks for entry in chunk]}

    def spec(self) -> Any:
        return self._spec

    def takes(self, value: Any) -> int:
        """How many bytes of a basket one entry took: the bytes of its objects."""
        return len(value)


class Copied(Slot):
    """A leaf of numbers or text a clone copies, either a value at a time or a column at once.

    ``Fill`` reads a clone's leaves through the source tree's own addresses, so
    a clone filled entry by entry sees what ``GetEntry`` last read there; a
    clone given whole entries at once is handed each column already read.
    """

    #: The tree's own name for this leaf's column, which need not be the slot's.
    source: str

    def taken(self, read: Any) -> Any:
        return read[self.source]


class Counted(Slot):
    """A count of a split collection, which a clone copies without a leaf to copy it from.

    ROOT keeps how many objects an entry's collection holds in a branch of its
    own, and what this reader knows of that branch is the name the collection's
    member leaves carry as their ``counter`` - there is no leaf of it to make a
    slot of, yet the store must still be told the type the count is written as
    and how many values each entry has, which is what its member holds.
    """

    #: The member leaf whose values the count is: the collection's first.
    source: str

    def taken(self, read: Any) -> Any:
        rows = read[self.source]
        if isinstance(rows, Jagged):
            return np.diff(rows.offsets).astype(np.int32)
        return np.fromiter((len(np.atleast_1d(row)) for row in rows), np.int32, count=len(rows))


class CountOf(Address):
    """What a :class:`Counted` reads: the objects the entry last read holds of its member."""

    room = None

    def __init__(self, tree: Any, column: str) -> None:
        self.follower = Follow(tree, column, False, False)

    def get(self, count: int | None = None) -> Any:
        value = self.follower.get()
        if isinstance(value, (str, bytes)):  # one string is one object, however long
            return 1
        return len(np.atleast_1d(value))

    def put(self, value: Any) -> None:
        """Nothing: a clone's leaves are the other tree's, which ``GetEntry`` fills there."""


def _count_slots(slots: list[Any]) -> list[Any]:
    """A slot for each count the clone's own slots name and no leaf gives, ahead of them.

    A count comes first because a counted leaf's read asks the store how many
    values it takes, and ROOT writes the branch in that order too. Its type is
    ``Int_t``, the leaf ROOT makes of a split collection's count, and its values
    are the ones its collection's first member holds. A collection a single
    branch carries whole - :class:`~.objects.ClonedSlot` - names no count, so
    nothing is made up for it.
    """
    named = {slot.name for slot in slots}
    first: dict[str, str] = {}
    for slot in slots:
        if slot.counter and slot.counter not in named:
            first.setdefault(slot.counter, slot.source)
    counts = []
    for name, column in first.items():
        slot = Counted(name, name, "I", CountOf(_tree_of(slots, column), column), title=name)
        slot.source = column
        # The writer makes a count out of the rows it counts, so the store must not
        # offer it as a column of its own: it skips every name another slot counts.
        # A count names itself, which keeps it out of the columns without its own
        # read wanting a count in front of it.
        slot.counter = name
        counts.append(slot)
    return counts


def _tree_of(slots: list[Any], column: str) -> Any:
    """The tree a clone reads ``column`` from, whose entry last read a count is taken of."""
    for slot in slots:
        if slot.source == column:
            return slot.address.tree
    raise ValueError(f"no slot of this clone reads {column!r}, so its count has no entry")


def _slot(tree: Any, leaf: Any, backing: Any) -> Any:
    branch = backing[leaf.column]
    if _whole(leaf, branch):
        name = leaf.column if "." not in leaf.column else leaf.name
        spec = _object_spec(backing, leaf, branch)
        return Streamed(name, name, spec, Raw(tree, leaf.column), leaf.column)
    sample = branch.array(0, 0)
    code = "C" if leaf.text else _code(sample)
    follow = Follow(tree, leaf.column, leaf.vector, leaf.text, leaf.typename if leaf.vector else "")
    name = leaf.column if "." not in leaf.column else leaf.name
    slot = Copied(
        name,
        leaf.branch if "." not in leaf.branch else name,
        code,
        follow,
        size=leaf.size,
        counter=leaf.counter,
        title=_branch_title(leaf, branch),
        own=(leaf.name, leaf.title) if leaf.name != name and leaf.column == leaf.branch else None,
    )
    slot.source = leaf.column
    slot.typed_member = True
    return slot


def _branch_title(leaf: Any, branch: Any) -> str:
    """What a copied leaf's branch is titled: the leaf list the source's was made from - ROOT's
    copy keeps ``Run/I`` - when the branch is the leaf's alone, else the leaf's own title."""
    record = getattr(branch, "record", None)
    if record is None or leaf.branch != leaf.column:
        return str(leaf.title)
    return str(record.title)


def _element(leaf: Any, backing: Any) -> tuple[str, int] | None:
    """The class of the split collection this leaf is the top of, and its split level.

    ROOT hangs a split ``TClonesArray`` from a branch of its own (``fType`` 3)
    whose baskets hold only how many objects each entry has, and puts every
    member of every object in a branch under it. A branch of a chain keeps no
    record of its own - its files do - so a chain's collections are not copied
    as one branch, which :func:`_members` goes on to say.
    """
    record = getattr(backing[leaf.column], "record", None)
    if record is None or not record.collection or not record.element:
        return None
    return record.element[1], record.split


def _members(top: str, element: str, leaves: dict[str, Any]) -> list[Any]:
    """The leaves of one split collection's members, in the order ROOT writes them."""
    names = [f"{top}.{member.name}" for member in clones_members(element)]
    missing = next((name for name in names if name not in leaves), None)
    if missing is not None:
        raise UnsupportedFeatureError(
            f"the branch {top!r} splits a TClonesArray of {element} and {missing!r} is not a "
            f"leaf this clone copies, so the collection could not be written back whole; "
            f"turn that branch back on, or do not clone the tree"
        )
    return [leaves[name] for name in names]


def _directory(backing: Any) -> Any:
    """The open file a clone's rows were read out of, or ``None`` for one read from memory.

    A ``TRef`` among those rows is the record its source file wrote, and a record names its
    process only by the index of a ``ProcessID`` record in that file; a tree keeps the bytes
    it read through rather than the file, so the session's own list of open files has both.
    """
    from ...session import gROOT

    source = getattr(backing, "_source", None)
    return next((file for file in gROOT.files if file._source is source), None)


def _grouped_columns(slot: Any, top: str | None, consumed: set[str]) -> set[str]:
    """The columns read through a composite slot rather than directly from flat columns."""
    grouped: set[str] = set()
    if top is not None:
        grouped.add(top)
    if isinstance(slot, ClonedObject) and slot.members is None:
        grouped |= consumed  # copied as its baskets hold it, so no column of it is read
    return grouped


def _slots(tree: Any, leaves: list[Any], backing: Any) -> tuple[list[Any], set[str]]:
    """A slot for each leaf the clone fills, and the split collections' top branches.

    Every member of every object of a split collection goes into the one branch
    ROOT writes the collection as, so those leaves get no slot of their own,
    and the collection's own top branch - whose value is its members put back
    together - is the only one of the two that is read.
    """
    elements = {leaf.column: _element(leaf, backing) for leaf in leaves}
    source = _directory(backing)
    by_column = {leaf.column: leaf for leaf in leaves}
    slots: list[Any] = []
    grouped: set[str] = set()
    inside: set[str] = set()
    named: set[str] = set()
    for leaf in leaves:
        if leaf.column in inside:
            continue
        slot, top, consumed = _one_slot(tree, leaf, backing, elements, source, by_column)
        if slot.name in named and isinstance(slot, Copied):
            slot.name = leaf.column
        named.add(slot.name)
        slots.append(slot)
        inside |= consumed
        grouped |= _grouped_columns(slot, top, consumed)
    return _count_slots(slots) + slots, grouped


def _one_slot(
    tree: Any, leaf: Any, backing: Any, elements: dict[str, Any], source: Any,
    by_column: dict[str, Any],
) -> tuple[Any, str | None, set[str]]:  # fmt: skip
    """The slot one leaf makes, its branch's own name where the slot reads its members for it,
    and the columns those members live in - which no other leaf then makes a slot of.

    A leaf of a plain branch, or of one the flat columns answer, is its own slot; the top of
    a split collection or of a split object a declared class makes one branch of the whole,
    and every leaf under it is that branch's to read.
    """
    found = elements[leaf.column]
    if found is None:
        declared = _declared_split(leaf, backing)
        if declared is None:
            return _slot(tree, leaf, backing), None, set()
        slot, consumed = _declared_slot(tree, leaf, backing, *declared, source)
        return slot, leaf.column, consumed | {leaf.column}
    element, split = found
    members = _members(leaf.column, element, by_column)
    follows = [_follower(leaf.column, one, tree, source) for one in members]
    sources = [one.column for one in members]
    return (
        ClonedSlot(leaf.column, element, split, sources, follows, source),
        leaf.column,
        {one.column for one in members},
    )


def _declared_split(leaf: Any, backing: Any) -> tuple[str, int] | None:
    """The (class, split level) of a split object branch of a class this session declares,
    whose top leaf ``leaf`` is - or ``None`` for any other leaf of any other branch.

    ROOT gives such a top ``fID`` -2, sub-branches for the class's members, and the split
    level it was asked for, all in the file's own record of the branch; whether the class
    is one this session declares is what says a clone can re-stream the object through it,
    as ROOT's own clone does through the dictionary it has.
    """
    record = getattr(backing[leaf.column], "record", None)
    if record is None or record.collection or record.element is None:
        return None
    if record.element[FID] != -2:
        return None
    from ..core.declared import find_class

    if find_class(record.classname) is None:
        raise UnsupportedFeatureError(
            f"the branch {leaf.column!r} holds {record.classname} split member by member, and "
            f"this session declares no {record.classname} to re-stream it with; run the macro "
            f"that declares the class before cloning the tree"
        )
    return record.classname, record.split


def _under(tree: Any, column: str) -> tuple[Any, list[Any]]:
    """The top of the split object branch named ``column``, and its children's leaves.

    A base class's branch holds its members' branches under it, and its own leaf is
    the branch's alone, so the walk is of the top's children - which is how the read
    binds one address per member (:meth:`.bind.bind_object`), and where the clone's
    own values come from.
    """
    top = next(info for info in tree._layout() if info.name == column and info.fid == -2)
    leaves = [leaf for child in top.children for below in child.walk() for leaf in below.leaves]
    return top, leaves


def _declared_slot(tree: Any, leaf: Any, backing: Any, classname: str, split: int,
                   source: Any) -> tuple[Any, set[str]]:  # fmt: skip
    """The slot re-branching one split object branch of a class this session declares, and
    every column of the leaves under the branch, which the slot reads in the object's place.

    The spec is the one the writer splits the class with again - rebuilt through the
    declaration this session has, as ROOT's clone re-streams the object through the
    dictionary it has - so the clone's file carries the deep branch tree the source's
    did: a branch per member, and a base class's members under the base's own.
    """
    from ..core.declared import find_class

    declared = find_class(classname)
    assert declared is not None  # _declared_split asked first, and refused without one
    _top, leaves = _under(tree, leaf.column)
    active = _active(tree, leaves)
    off = {one.branch for one in leaves if one.column not in active}
    record = backing[leaf.column].record
    kind = _declared_kind(leaf, classname, declared(), split, record, off)
    values = _answered(backing, leaves)
    members = None if off else _declared_members(_paired(kind, leaf.column, values))
    follows = {one.column: Follow(tree, one.column, one.vector, one.text, "") for one in values}
    columns = tuple(one.column for one in leaves)
    slot = ClonedObject(leaf.column, kind, members, follows, tree, columns, source,
                        _held_by(backing, record), declared)  # fmt: skip
    return slot, {leaf.column, *columns}


def _declared_kind(leaf: Any, classname: str, obj: Any, split: int, record: Any,
                   off: set[str]) -> Any:  # fmt: skip
    """How ``obj``, one of the class, is split again as the branch of ``record`` is, less the
    branches switched ``off``, each with the room the branch it copies keeps."""
    from .objects import _split_macro

    kind = _split_macro(leaf.column, obj, split, None)
    if kind is None:
        raise UnsupportedFeatureError(
            f"the branch {leaf.column!r} holds {classname} split member by member, and this "
            f"writer cannot split the class the session declares for it again; write the tree "
            f"anew from an object of the class instead of cloning this one"
        )
    kind.roomed(_rooms(record))
    if off:
        kind.without(off)
    return kind


def _answered(backing: Any, leaves: list[Any]) -> list[Any]:
    """The leaves that answer for a member: every one read, and each collection's count."""
    readable = set(backing.readable())
    return [one for one in leaves if one.column in readable or _counts_objects(backing[one.column])]


def _held_by(backing: Any, record: Any) -> dict[str, Any]:
    """The branches of a split object, by the names their records give them."""
    mine = {id(one) for one in record.walk()}
    return {one.record.name: one for one in backing.branches.values() if id(one.record) in mine}


def _rooms(record: Any) -> dict[str, Room]:
    """The room each branch of an object keeps, which its copy's keep too."""
    walked = () if record is None else record.walk()
    return {one.name: Room(one.basket_size, one.entry_offset_len) for one in walked}


def _counts_objects(branch: Any) -> bool:
    """Is it the count of a split collection that is a member, which no read answers alone?"""
    record = getattr(branch, "record", None)
    return record is not None and bool(record.collection)


def _paired(kind: Any, branch: str, leaves: list[Any]) -> list[tuple[Any, Any]]:
    """The leafy nodes of the rebuilt spec with the value leaves that read them.

    Both walk the class the same way - bases before members, in the order the streamer
    information lists them - so they pair one to one; a class whose declared members
    are not the leaves the file's tree carries cannot be re-streamed, and the clone
    says so rather than guessing what a leaf was named for.
    """
    spec = kind.spec(None, 0, None)
    nodes = _walk(spec.nodes)
    if len(nodes) != len(leaves):
        raise UnsupportedFeatureError(
            f"the branch {branch!r} of {spec.classname!r} is split, and the class this "
            f"session declares lays out {len(nodes)} members where the file's tree carries "
            f"{len(leaves)} of them; a clone re-streams a class through the declaration the "
            f"session has, so load the declaration the file was written with first"
        )
    for node, leaf in zip(nodes, leaves, strict=True):
        if node.name.partition("[")[0] != leaf.branch.partition("[")[0]:
            raise UnsupportedFeatureError(
                f"the branch {branch!r} of {spec.classname!r} is split, and the class this "
                f"session declares names a member {node.name!r} where the file's tree carries "
                f"a leaf {leaf.name!r}; a clone re-streams a class through the declaration "
                f"the session has, so load the declaration the file was written with first"
            )
    return list(zip(nodes, leaves, strict=True))


def _declared_members(pairs: list[tuple[Any, Any]]) -> tuple[Any, ...] | None:
    """How each leafy node's value is made of the columns it was read into, or ``None``
    for a member only the object a branch was given can answer.

    A number member's value is its column's own, and ``TObject::fBits`` is its word with
    the process the identifier beside it names - :func:`.objects._bits_word`'s law, for
    an identifier a clone's read already folded the byte into. A member deeper than
    that - a class, a collection, a string - is streamed from the object the source's
    ``SetBranchAddress`` bound, which is the same way round the writer streams a live one;
    without such an object nothing can answer it, and the slot says so when it is read.
    """
    from .objects import ClonedMember, _bits_value, _plain_value

    members = []
    for node, leaf in pairs:
        if node.btype in (CLONES, CLONES_MEMBER) or not (
            _number(node.stype) or node.stype == BITS_TYPE
        ):
            return None
        if node.stype == BITS_TYPE:
            uid = next(each for one, each in pairs if str(one.name) == "fUniqueID")
            members.append(ClonedMember((leaf.column, uid.column), _bits_value))
        else:
            members.append(ClonedMember((leaf.column,), _plain_value))
    return tuple(members)


def _follower(branch: str, leaf: Any, tree: Any, source: Any) -> Follow:
    """What a clone copies one member of a split collection's objects from.

    Every member but the object's own bookkeeping is a value its leaf holds, which ``GetEntry``
    put in the entry last read; ``fUniqueID`` and ``fBits`` are what the objects themselves say,
    because numbering an object happens after it was read (see :class:`Live`).
    """
    name = leaf.column.rpartition(".")[2]
    if name in NUMBERED_MEMBERS:
        return Live(tree, leaf.column, name, branch, source)
    return Follow(tree, leaf.column, leaf.vector, leaf.text, leaf.typename if leaf.vector else "")


def clone(tree: Any, made: Any, start: int, stop: int, selection: str | None,
          aliases: Mapping[str, str] | None = None) -> Any:  # fmt: skip
    """Give ``made`` a slot for each leaf ``tree`` has, and the entries asked for."""
    backing = tree._backing()
    leaves = _wanted(tree)
    slots, grouped = _slots(tree, leaves, backing)
    for slot in slots:
        made._store.add(slot)
    if stop > start:
        wanted = [leaf for leaf in leaves if leaf.column not in grouped]
        _taken(made, slots, _read(backing, wanted, start, stop, selection, aliases),
               _rows(backing, start, stop, selection, aliases))  # fmt: skip
    model = tree._model()
    made._aliases = dict(model._aliases)
    if tree._ref_branch is not None:  # ROOT's clone carries the table of referenced objects too
        made.BranchRef()
    for held in model.GetUserInfo():
        made.GetUserInfo().Add(held.Clone())
    made._changed()
    return made


def _taken(made: Any, slots: list[Any], read: dict[str, Any], rows: Any) -> int:
    """Give each slot the entries ``rows`` names, whose columns are ``read``; how many. With no
    slot there is nothing to read of an entry, at which ROOT stops, having copied none."""
    if not slots:
        return 0
    taken = {**read, ROWS: rows}
    made._store.extend({slot.name: slot.taken(taken) for slot in slots}, len(rows))
    return len(rows)


def _ensure_slots(dest: Any, slots: list[Any]) -> None:
    """Populate ``dest._store`` with ``slots`` when ``dest`` has no branches yet."""
    if not dest._store.slots:
        for slot in slots:
            dest._store.add(slot)


def copy_entries(dest: Any, src: Any, nentries: int = -1, option: str = "") -> int:
    """``TTree::CopyEntries(src[, nentries, option])``: append entries from ``src`` to ``dest``."""
    total = int(src.GetEntries())
    stop = total if nentries < 0 else min(int(nentries), total)
    if stop <= 0:
        return 0
    backing = src._backing()
    leaves = _wanted(src)
    slots, grouped = _slots(src, leaves, backing)
    _ensure_slots(dest, slots)
    wanted = [leaf for leaf in leaves if leaf.column not in grouped]
    count = _taken(dest, slots, _read(backing, wanted, 0, stop, None, None), range(stop))
    dest._changed()
    return count


def _subset_columns(backing: Any) -> dict[str, str]:
    """Map source branch labels to valid writable column names, stripping ``[N]`` suffixes.

    A branch of one whole object per entry is left out: its entries are a class's bytes and not
    the numbers and text a tree of values holds columns of, and its members are no columns
    beside it when the file keeps the object whole. A collection's branch is not that: its
    record says ``whole`` too, one object per entry, but the objects are the numbers each entry
    holds, and ``is_jagged`` is how the two are told apart. The view carries the columns beside
    it, so an expression that names one of those is read; one that asks for the object itself is
    refused by the formula, as it is for a tree with no view over it at all.
    """
    mapped: dict[str, str] = {}
    used: set[str] = set()
    for label in backing.readable():
        branch = backing[label]
        if getattr(branch, "whole", False) and not getattr(branch, "is_jagged", False):
            continue
        clean = label.partition("[")[0]
        if clean and clean not in used and not any(bad in clean for bad in "./;[] "):
            mapped[label] = clean
            used.add(clean)
    return mapped


def _inside(values: Any, elements: Any) -> Any:
    """A column of collections with only the elements of each row that ``elements`` names.

    An entry a selection kept for a few of its elements keeps those places within its own
    collection, so every collection column of the view is narrowed the same way."""
    if not isinstance(values, Jagged):
        return values
    wanted = [
        np.arange(int(length), dtype=np.int64)
        if inside is None
        else np.asarray(inside, dtype=np.int64)
        for length, inside in zip(values.lengths(), elements, strict=True)
    ]
    starts = values.offsets[:-1]
    taken = np.concatenate([np.zeros(0, np.int64), *[
        starts[row] + pick for row, pick in enumerate(wanted)
    ]])  # fmt: skip
    ends = np.zeros(len(wanted) + 1, dtype=np.int64)
    np.cumsum([len(pick) for pick in wanted], out=ends[1:])
    return Jagged(values.content[taken], ends)


def _gathered(read: dict[str, Any], elements: Any, counted: dict[str, str]) -> dict[str, Any]:
    """A subset's columns with each row's ``elements`` kept: a collection keeps only the
    elements the selection did, and the branch counting it says how many that left."""
    kept = {label: _inside(values, elements) for label, values in read.items()
            if label not in counted.values()}  # fmt: skip
    for label, counter in counted.items():
        kept[counter] = kept[label].lengths()
    return kept


def subset(backing: Any, rows: Any, name: str, elements: Any = None) -> Any:
    """The entries ``rows`` names of a tree, as a tree of their own, read from memory.

    A tree of no columns is one too, and ROOT writes them: the gh20033 test's step one to
    four files hold a tree filled ``nEntries`` times with nothing in it, the columns its
    ``Scan`` reads being its friends'. So a view of one is made with no columns rather than
    refused, which is what the writer asks ``empty`` for.

    ``elements``, when given, says which elements of each row's collection to keep, row by
    row: that is what an array entry list records and what reading through one draws.
    """
    col_map = _subset_columns(backing)
    own = list(col_map)
    every = np.asarray(rows, dtype=np.int64)
    raw = backing.arrays(own, entries=every) if own else {}
    read = {col_map[label]: raw[label] for label in own}
    counted = _counted_in(backing, col_map, own)
    counted = {label: counter for label, counter in counted.items() if counter in read}
    if elements is not None:
        read = _gathered(read, elements, counted)
    return memory_tree(name, _writing(name, read, counted, len(every)))


def _counted_in(backing: Any, col_map: Mapping[str, str], own: Sequence[str]) -> dict[str, str]:
    """For each counted run read here, the label of the branch that counts it, kept too.

    A counted run's length lives in a branch of its own beside it, so a view that carries both
    declares the run against the counter rather than copying the file's count over it: what an
    array entry list keeps is some of an entry's elements, and the count has to follow them.
    """
    counted: dict[str, str] = {}
    for label in own:
        branch = backing[label]
        if not getattr(branch, "is_jagged", False):
            continue
        count = branch.leaf.count
        if count is None or count.name not in col_map:
            continue
        counted[col_map[label]] = col_map[count.name]
    return counted


def _writing(name: str, read: Mapping[str, Any], counted: Mapping[str, str], fills: int) -> Any:
    """The function the view's memory tree is made by, as :func:`memory_tree` wants it.

    A tree of no columns is one too, and ROOT writes them - the gh20033 test's files hold a tree
    filled ``nEntries`` times with nothing in it - so such a view is made empty but filled, which
    is what ``empty=`` says.
    """

    def write(out: Any) -> None:
        from ...wtree import spec_of

        specs = {
            label: (_code(values), counted[label]) if label in counted else spec_of(label, values)
            for label, values in read.items()
            if label not in counted.values()
        }
        types = {counter: _code(read[counter]) for counter in counted.values()}
        tree = out.tree(name, specs, counters=types, empty=not specs)
        if not specs:
            for _ in range(fills):
                tree.fill()  # a tree of no columns still counts its entries, as ROOT's does
            return
        tree.extend({label: read[label] for label in specs})

    return write
