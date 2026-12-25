"""What a branch of objects is, for ``Print``, ``GetBranch`` and ``GetListOfBranches``.

The branch is laid out by :mod:`xrdroot.wbranch` - the same branches, the
same leaves, under the same names - and this turns that layout into the
:class:`~.layout.BranchInfo` everything that describes a tree reads, with
what writing it took: each column's baskets as the tree read back from
memory records them, and the length ROOT's ``TBranch::GetTotalSize``
streams the branch to (:func:`xrdroot.wbranch.streamed_size`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from ...wbranch import (
    CLONES,
    COLLECTION,
    TOP,
    TSTRING,
    WHOLE,
    Branch,
    Idle,
    NoBaskets,
    ObjectBranch,
    find_counters,
    streamed_size,
)
from ...wdeclared import CHAR_STAR
from ...wpacking import BASIC
from ...writer import BASKET_BYTES
from .layout import BranchInfo, LeafInfo, whole_name

__all__ = ["object_info"]

#: The files of their own the branches' baskets are in, for a tree none was given one of.
NO_FILES: Mapping[str, str] = MappingProxyType({})
#: What ``TLeafElement::GetTypeName`` says of a collection's count.
COUNT_TYPE = "Int_t"
#: The ``fType`` of the top of a split collection or ``TClonesArray``, which counts objects.
COUNTING = (COLLECTION, CLONES)


def object_info(
    slot: Any, stats: Any, entries: int, written: bool, files: Mapping[str, str] = NO_FILES
) -> BranchInfo:
    """The branch an object slot fills, its baskets as ``stats`` - the tree read back - has
    them; until the tree is ``written``, none of them on file. ``files`` names the file of
    their own that some branches' are in."""
    tops = getattr(stats, "tops", None)
    if tops is not None:  # a tree being filled: its branch as it stands, baskets and all
        return _info(tops[slot.name], entries, written, stats.basket_key)
    top = slot.spec().build(slot.name, BASKET_BYTES)
    find_counters(top)
    records = getattr(stats, "branches", {})
    for branch in top.walk():
        branch.baskets.file_name = files.get(branch.name, "")
        found = records.get(branch.name)
        if found is not None and not isinstance(branch.baskets, NoBaskets):
            _restore(branch.baskets, found.record)
    return _info(top, entries, written)


def _restore(column: Any, record: Any) -> None:
    """A column given the baskets a record says it has, for measuring the branch."""
    column.seeks = list(record.basket_seek)
    column.sizes = list(record.basket_bytes)
    column.starts = list(record.basket_entry)
    column.tot_bytes, column.zip_bytes = record.tot_bytes, record.zip_bytes
    if hasattr(column, "offset_len"):
        column.offset_len = record.entry_offset_len


def _info(
    branch: Branch, entries: int, written: bool, basket_key: Callable[[str], int] | None = None,
    top: str = "",
) -> BranchInfo:  # fmt: skip
    """The branch and those under it; ``basket_key`` streams the baskets still filling of a
    tree being filled, which ``TBranch::Streamer`` streams with their branch.

    ``top`` is the path of the branch above this one, which a member branch is reached by
    beside its own short name: ``x`` under ``i`` is ``i.x``.
    """
    baskets = branch.baskets
    path = whole_name(top, branch.name)
    children = tuple(_info(child, entries, written, basket_key, path) for child in branch.children)
    on_file = written and not isinstance(baskets, NoBaskets)
    return BranchInfo(
        branch.name,
        branch.title,
        branch.info.classname,
        [_leaf(branch, leaf) for leaf in branch.own],
        0 if isinstance(baskets, Idle) else entries,
        baskets.tot_bytes,
        baskets.zip_bytes if on_file else 0,
        len(baskets.seeks) if on_file else 0,
        baskets.basket_size,
        streamed_size(branch, entries, held=written, basket_key=basket_key),
        children,
        branch.info.fid,
        branch.info.btype,
        clones=branch.info.clones,
        file_name=baskets.file_name,
        full_name=path if top else "",
    )


def _leaf(branch: Branch, leaf: Any) -> LeafInfo:
    """One leaf of a branch of objects, read by its branch's name."""
    typename = leaf.typename or _typename(branch)
    classname = "TLeafObject" if isinstance(branch, ObjectBranch) else "TLeafElement"
    from ...cppstd.containers import element_spelling

    return LeafInfo(
        leaf.name,
        branch.name,
        leaf.title if classname == "TLeafElement" else leaf.classname,
        typename,
        classname,
        getattr(leaf, "length", 1),  # a fixed array's N, as its TLeafElement keeps it
        _counter(branch, leaf),
        branch.name,
        False,
        element_spelling(typename) is not None,
        branch.info.classname if branch.info.fid == TOP and branch.children else "",
    )


def _counter(branch: Branch, leaf: Any) -> str | None:
    """The leaf counting the values of an array member, ``Float_t *fX; //[fN]``: the objects
    of a collection have a counter too, which their members are not described by here. One of
    a base class has no branch of the name ROOT looks for, unless the object's has no dot."""
    counted = 2 * FIXED < branch.info.stype < 3 * FIXED and leaf.count is not None
    return str(leaf.count.name) if counted else None


def _typename(branch: Branch) -> str:
    """What ``TLeafElement::GetTypeName`` says: a member's type, or the object's class."""
    info = branch.info
    if info.btype in COUNTING:
        return COUNT_TYPE
    if info.fid == WHOLE or info.stype < 0:
        return info.classname
    if info.stype == TSTRING:
        return "TString"
    # An array's type is its numbers', fixed or counted: ``UShort_t fEventTime[3]`` is a
    # ``UShort_t``, whose streamer type carries ``kOffsetL`` on top or, counted, ``kOffsetP``.
    if info.stype == CHAR_STAR:
        return "char*"
    return BASIC[info.stype % FIXED][2]


#: ``kOffsetL``, which ``kOffsetP`` is twice of.
FIXED = 20
