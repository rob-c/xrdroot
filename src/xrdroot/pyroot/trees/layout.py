"""What a tree's branches and leaves are, whether it is being filled or was read.

``GetListOfBranches``, ``GetLeaf``, ``Print`` and ``Show`` all need the same
thing - each branch's name, title and leaves, each leaf's type and length -
and a tree has it from one of two places: the slots of a tree being filled,
or the records of one read from a file. :func:`from_store` and
:func:`from_tree` turn either into a list of :class:`BranchInfo`, in the
order ROOT lists them, so nothing above has to know which it was.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from ...wpacking import BASIC
from .reread import Remade
from .sizes import Streamed, streamed
from .store import COUNTED, FIXED, OBJECT, SCALAR, TEXT, TEXTS, VECTOR, Store

__all__ = [
    "LeafInfo",
    "BranchInfo",
    "from_store",
    "from_tree",
    "branch_layout",
    "element_class",
    "held_typename",
]

#: The type name each leaf class reads as, signed and then unsigned.
LEAF_TYPES: dict[str, tuple[str, str]] = {
    "TLeafB": ("Char_t", "UChar_t"),
    "TLeafS": ("Short_t", "UShort_t"),
    "TLeafI": ("Int_t", "UInt_t"),
    "TLeafL": ("Long64_t", "ULong64_t"),
    "TLeafG": ("Long_t", "ULong_t"),
    "TLeafF": ("Float_t", "Float_t"),
    "TLeafF16": ("Float16_t", "Float16_t"),
    "TLeafD": ("Double_t", "Double_t"),
    "TLeafD32": ("Double32_t", "Double32_t"),
    "TLeafO": ("Bool_t", "Bool_t"),
    "TLeafC": ("Char_t", "Char_t"),
}


class LeafInfo(NamedTuple):
    """One leaf: what it is called, which column holds it, and what it holds."""

    name: str
    #: The name its values are read by: its own, or ``branch.leaf``.
    column: str
    title: str
    typename: str
    classname: str
    #: How many values an entry holds when that is fixed: ``fLen``.
    size: int
    #: The leaf counting it, if one does.
    counter: str | None
    branch: str
    #: Does it hold text, or a whole container of values - not a map's or a pair's rows, which
    #: are no one element's, and not a pair standing on its own, which binds as an object?
    text: bool
    vector: bool
    #: The class of the object a split branch's top stands for, which ``Show`` prints as a
    #: pointer to one; empty for any other leaf.
    pointer: str = ""


class BranchInfo(NamedTuple):
    """One branch: its name, title, leaves, and what its baskets hold."""

    name: str
    title: str
    classname: str
    leaves: list[LeafInfo]
    entries: int
    tot_bytes: int
    zip_bytes: int
    baskets: int
    basket_size: int
    #: The bytes of the branch's own record, which ROOT's total adds to its baskets'.
    streamed: int = 0
    #: The branches under it, for a branch of objects: one per member, or per member of
    #: every object in a collection.
    children: tuple[BranchInfo, ...] = ()
    #: ``TBranchElement``'s ``fID`` and ``fType``: what kind of branch of objects it is -
    #: ``fID`` -2 the top of a split object, ``fType`` 2 or more one holding others.
    fid: int = -1
    btype: int = 0
    #: ``fCompress``: how its baskets are compressed, as ROOT spells it; -1 for a branch
    #: whose record has not been written, which takes its file's.
    compress: int = -1
    #: ``fClonesName``: the class of the objects a ``TClonesArray`` branch holds.
    clones: str = ""
    #: ``fFileName``: the file its baskets are in, when ``SetFile`` gave them one.
    file_name: str = ""
    #: ``fFullName``: the whole path the branch is reached by - ``o.fV`` for a member of a
    #: split object - beside the short name ``TBranch::GetName`` answers. Empty when the
    #: branch is reached by its name alone, which every branch at the top of a tree is.
    full_name: str = ""

    def walk(self) -> list[BranchInfo]:
        """This branch and every branch under it, in the order ROOT lists them."""
        return [self, *(below for child in self.children for below in child.walk())]


def whole_name(top: str, name: str) -> str:
    """The path a branch is reached by, given the path of the branch above it.

    ROOT keeps two names per branch: the short one ``TBranch::GetName`` answers and the whole
    one ``GetFullName`` answers. A sub-branch of a split object is named by its member alone
    inside its parent (``x`` under ``i``) and reached as ``i.x``; one a macro named with a
    trailing dot already carries the path its members are reached by (``m.`` holds ``m.x``),
    so a name that begins with the path above it is not given it twice.
    """
    if not top:
        return name
    above = top.rstrip(".")  # a leaf-list branch's own trailing dot is no path of its own
    return name if name.startswith(f"{above}.") else f"{above}.{name}"


def element_class(branch: BranchInfo | None, leaf: LeafInfo) -> str:
    """The class one element of a branch of objects holds.

    A branch of a ``TClonesArray`` names it in ``fClonesName``, one of a container of one
    kind of element in its own class name, and one of a class simply in its class name; a
    branch the translation split into its members is typed by the leaf it stands for.
    """
    if branch is None:
        return leaf.typename
    if branch.clones:
        return branch.clones
    spelled = branch.classname
    from ...cppstd.containers import element_spelling

    held = element_spelling(spelled)
    if held is not None:
        return held
    if spelled and spelled not in ("TClonesArray", "TObjArray"):
        return spelled
    return leaf.typename


def held_typename(tree: Any, branch: BranchInfo | None, leaf: LeafInfo) -> str | None:
    """The type the file's streamer information gives the member a branch stands for.

    A branch split out of a class carries the class it was split from - ``ClassB`` for the
    branch of its member ``fC``, whose own type is ``ClassC`` - so :func:`element_class`
    typed from the branch alone would hand a macro a ``ClassB``. ROOT types it from the
    class's dictionary, which is the same account of the member as the file's streamer
    information; ``None`` when that information describes neither the class nor the
    member, so nothing but the branch itself says what the leaf holds.
    """
    if branch is None:
        return None
    backing = getattr(tree, "_backing", None)
    held = getattr(backing(), "branches", {}).get(branch.name) if backing else None
    source = getattr(held, "_source", None)
    if source is None:
        return None
    found = source.streamers().get(branch.classname, {}).get(leaf.name.rpartition(".")[2])
    return None if found is None else str(found.typename)


def from_store(store: Store, stats: Any = None, written: bool = False) -> list[BranchInfo]:
    """The branches of a tree being filled, with the byte counts of ``stats`` if it has them.

    ``stats`` is the tree as read back from memory, whose records hold what
    writing the baskets took; without it every count is zero. Until the tree
    is ``written``, its baskets are ROOT's one basket in memory: none on file.
    """
    grouped: dict[str, list[LeafInfo]] = {}
    objects: dict[str, BranchInfo] = {}
    for slot in store.slots.values():
        if slot.kind in (OBJECT, VECTOR, TEXTS):  # a branch of objects: a vector is one too
            from .objectinfo import object_info

            objects[slot.branch] = object_info(
                slot, stats, store.entries, written, store.files
            )
            grouped[slot.branch] = []
            continue
        leaf = LeafInfo(
            slot.own[0] if slot.own else slot.name.removeprefix(slot.branch + "."),
            slot.name,
            slot.title,
            slot.typename,
            slot.classname,
            slot.size,
            slot.counter,
            slot.branch,
            slot.kind == TEXT,
            slot.kind == VECTOR,
        )
        grouped.setdefault(slot.branch, []).append(leaf)
    made = [
        objects.get(name) or _plain(_stored(name, leaves, store, stats), written, stats)
        for name, leaves in grouped.items()
    ]
    return _labelled(made)


#: The kinds of slot whose leaves say everything a branch of them is, on their own.
PLAIN = frozenset({SCALAR, FIXED, COUNTED, TEXT})


def branch_layout(store: Store, name: str, stats: Any = None) -> BranchInfo | None:
    """The one branch ``name`` of a store being filled, or ``None`` when no slot makes it.

    :func:`from_store` lays every branch of the store out, which is what a tree read as a
    whole needs; a branch asked for just after it was added needs only itself, and the
    leaves of a branch never depend on what other branches hold - except that a member of
    an object's branch may be labelled after a column already seen, so only a branch of
    plain leaves is answered here.
    """
    grouped: dict[str, list[LeafInfo]] = {}
    for slot in store.slots.values():
        if slot.branch != name:
            continue
        if slot.kind not in PLAIN:
            return None
        grouped.setdefault(slot.branch, []).append(_leaf_of(slot))
    leaves = grouped.get(name)
    if not leaves:
        return None
    return _stored(name, leaves, store, stats)


def _leaf_of(slot: Any) -> LeafInfo:
    """The leaf of one of a store's slots, as :func:`from_store` names it."""
    return LeafInfo(
        slot.name.removeprefix(slot.branch + "."),
        slot.name,
        slot.title,
        slot.typename,
        slot.classname,
        slot.size,
        slot.counter,
        slot.branch,
        slot.kind == TEXT,
        slot.kind == VECTOR,
    )


def _labelled(made: list[BranchInfo]) -> list[BranchInfo]:
    """The branches with each object's leaves named as the tree read back names their columns:
    a member's branch named as another object's already is goes by its top branch's name and
    its own, ``top2.fMer`` - :meth:`xrdroot.tree.TTree._label`'s rule.

    The branches of plain numbers take their columns first, whatever order the tree made them
    in: a member is named against what the tree already calls a column, and a tree that holds
    ``x`` beside an object of a member ``x`` names the member ``i.x`` whichever came first -
    two leaves of one column, one of them the object's, cannot be told apart otherwise.
    """
    seen: set[str] = set()
    for info in made:
        if not info.children:
            seen.update(leaf.column for leaf in info.leaves)
    return [_labelled_branch(info, "", seen) if info.children else info for info in made]


def _labelled_branch(info: BranchInfo, top: str, seen: set[str]) -> BranchInfo:
    """One branch of an object and those under it, each leaf's column its label."""
    many = len(info.leaves) > 1
    leaves = [
        leaf._replace(column=_label(f"{info.name}.{leaf.name}" if many else info.name, top, seen))
        for leaf in info.leaves
    ]
    if not leaves:  # a branch holding only others is kept under its own name all the same
        _label(info.name, top, seen)
    below = top or info.name
    children = tuple(_labelled_branch(child, below, seen) for child in info.children)
    return info._replace(leaves=leaves, children=children)


def _label(name: str, top: str, seen: set[str]) -> str:
    label = f"{top}.{name}" if top and name in seen else name
    seen.add(label)
    return label


def _plain(info: BranchInfo, written: bool, stats: Any) -> BranchInfo:
    """A branch of numbers, with its record's length; none of its baskets on file until
    the tree is ``written``. A tree being filled has measured each branch as it stands,
    its basket in memory and all, and says so."""
    found = stats.branches.get(info.name) if stats is not None else None
    measured = getattr(found.record, "measured", None) if found is not None else None
    if measured is not None:
        return info._replace(streamed=measured)
    return _with_record(info if written else info._replace(zip_bytes=0, baskets=0),
                        held=written or bool(info.entries))


def _with_record(info: BranchInfo, held: bool = True) -> BranchInfo:
    """A branch with the length of its own record, when it is one leaf this writer knows -
    ``held`` by a tree that has its baskets' places, which one read from a file has not."""
    if len(info.leaves) != 1:
        return info
    leaf = info.leaves[0]
    made = Streamed(
        info.name,
        info.title,
        leaf.name,
        leaf.title.split("/")[0],  # ROOT titles the leaf by its leaf list, less the type
        leaf.classname,
        leaf.typename.startswith("U"),
        leaf.size,
        leaf.counter,
        info.baskets,
    )
    return info._replace(streamed=streamed(made, held) + len(info.file_name))


def _stored(name: str, leaves: list[LeafInfo], store: Store, stats: Any) -> BranchInfo:
    title = store.titles.get(name, leaves[0].title)
    classname = leaves[0].typename if leaves[0].vector else ""
    # One branch is one set of baskets: a leaf list's leaves share the branch's own record, and
    # only a branch's name is a key in what was written - a leaf's is not.
    found = _found(stats, name, leaves)
    records = [found.record] if found is not None else []
    compress = records[0].compress if records else -1
    return BranchInfo(
        name, title, classname, leaves, store.entries, *_sizes(records), compress=compress,
        file_name=store.files.get(name, ""),
    )


def _found(stats: Any, name: str, leaves: list[LeafInfo]) -> Any:
    """The branch ``name`` among what was written, or ``None``: a reader lists a branch of
    several leaves by each of its leaves, ``branch.leaf``, all of them that branch's record."""
    branches = getattr(stats, "branches", {})  # a tree with nothing written has none
    return branches.get(name) or branches.get(f"{name}.{leaves[0].name}")


def _sizes(records: list[Any]) -> tuple[int, int, int, int]:
    """What a branch's records say its baskets hold: bytes, zipped bytes, count, size."""
    return (
        sum(record.tot_bytes for record in records),
        sum(record.zip_bytes for record in records),
        max((len(record.basket_seek) for record in records), default=0),
        max((record.basket_size for record in records), default=32000),
    )


def _read_leaf(label: str, branch: Any) -> LeafInfo:
    leaf = branch.leaf
    record = branch.record
    from ...cppstd.containers import element_spelling

    vector = leaf.classname == "TLeafElement" and element_spelling(record.classname) is not None
    typename = _element_type(record) if leaf.classname == "TLeafElement" else _typename(leaf)
    counter = leaf.count.name if leaf.count is not None else None
    return LeafInfo(
        leaf.name or label,
        label,
        leaf.title or label,
        typename,
        leaf.classname,
        leaf.length,
        counter,
        record.name,
        leaf.classname == "TLeafC" or typename in ("string", "TString"),
        vector,
        _split_class(record),
    )


def _element_type(record: Any) -> str:
    """``TBranchElement::GetTypeName``: the type of the number - or of each of the numbers - a
    member is, by its streamer type, and the branch's class for anything else."""
    stype = record.element[6] if record.element is not None else WHOLE_OBJECT
    number = BASIC.get(stype % ARRAYS) if 0 < stype < OBJECTS else None
    return str(record.classname) if number is None else number[2]


#: ``fStreamerType``: a branch of a whole object's, what ``kOffsetL`` and ``kOffsetP`` add to
#: the type of an array's numbers, and where the types of objects begin.
WHOLE_OBJECT, ARRAYS, OBJECTS = -1, 20, 60
#: ``TBranchElement``'s ``fID`` for the top of a split object.
SPLIT_TOP = -2


def _split_class(record: Any) -> str:
    """The class of the object a split branch's top stands for; empty for any other branch."""
    top = record.element is not None and record.element[4] == SPLIT_TOP
    return str(record.classname) if top else ""


def _typename(leaf: Any) -> str:
    found = LEAF_TYPES.get(leaf.classname)
    if found is None:
        return str(leaf.classname)
    return found[1] if leaf.unsigned else found[0]


def from_tree(tree: Any) -> list[BranchInfo]:
    """The branches of a tree read from a file - the first file's, for a chain."""
    grouped: dict[int, tuple[Any, list[LeafInfo]]] = {}
    for label, branch in tree.branches.items():
        record = branch.record
        grouped.setdefault(id(record), (record, []))[1].append(_read_leaf(label, branch))
    remade = Remade(tree.records)
    return [_nested(record, grouped, remade) for record in tree.records]


def _nested(
    record: Any, grouped: dict[int, tuple[Any, list[LeafInfo]]], remade: Remade, top: str = ""
) -> BranchInfo:
    """A branch read from a file and the branches under it, as ROOT nests them.

    ``top`` is the path of the branch above this one, which a sub-branch's own name alone does
    not spell: ``x`` under ``i`` is reached as ``i.x``, and ``TBranch::GetFullName`` says so.
    """
    leaves = grouped.get(id(record), (record, []))[1]
    path = whole_name(top, record.name)
    children = tuple(_nested(child, grouped, remade, path) for child in record.branches)
    fid, btype = (record.element[4], record.element[5]) if record.element else (-1, 0)
    clones = record.element[1] if record.element else ""
    made = _recorded(record, leaves)
    size = remade.size(record)
    made = made._replace(streamed=size) if size else _with_record(made, held=False)
    if not made.baskets and record.baskets:
        # The branch owns the in-memory payload and the basket's own key and class tag.
        held = sum(16 + basket.keylen + basket.last + 4 * len(basket.offsets)
                   for basket in record.baskets if basket is not None)
        made = made._replace(tot_bytes=held)
    return made._replace(
        children=children, fid=fid, btype=btype, clones=clones, full_name=_reached_as(top, path)
    )


def _reached_as(top: str, path: str) -> str:
    """The full name a sub-branch answers, and nothing for one at the top of the tree, whose
    name is the whole path it is reached by already."""
    if not top:
        return ""
    return path


def _recorded(record: Any, leaves: list[LeafInfo]) -> BranchInfo:
    return BranchInfo(
        record.name,
        record.title,
        record.classname,
        leaves,
        record.entries,
        record.tot_bytes,
        record.zip_bytes,
        len(record.basket_seek),
        record.basket_size,
        compress=record.compress,
        file_name=record.file_name,
    )
