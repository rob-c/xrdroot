"""How long ROOT streams a branch of objects read from a file: what ``Print`` adds to its baskets.

``TBranch::GetTotalSize`` streams the branch as it stands in memory, with the
branches under it and whatever counts its rows. :mod:`xrdroot.wbranch`
streams one exactly that way when it writes a tree, so a branch that was read
is made into one of its branches again - the names, the leaves and what each
points at, which is all a record's length depends on - and measured.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from ...wbranch import (
    COLLECTION,
    COLLECTION_MEMBER,
    Branch,
    ElementInfo,
    ElementLeaf,
    ObjectBranch,
    ObjectLeaf,
    streamed_size,
)

__all__ = ["Remade"]

#: ``fType`` of a split ``TClonesArray``, and of one member of every object in it.
CLONES, CLONES_MEMBER = 3, 31


class Remade:
    """The branches of one tree that was read, as :mod:`xrdroot.wbranch` has the ones it writes."""

    def __init__(self, records: list[Any]) -> None:
        self._branches: dict[int, Branch] = {}
        self._leaves: dict[int, Any] = {}
        for record in records:
            self._branch(record, None)

    def size(self, record: Any) -> int:
        """The length of the branch streamed alone; none for a branch of plain leaves."""
        branch = self._branches.get(id(record))
        return 0 if branch is None else streamed_size(branch, record.entries, held=False)

    def _branch(self, record: Any, above: Branch | None) -> Branch | None:
        """``record`` as a branch, with those under it; ``above`` is the collection whose
        objects it has a member of, if it is under one."""
        if not record.classname:
            return None
        kind = ObjectBranch if record.element is None else Branch
        made = kind(record.name, record.title, record.split, _baskets(record), [], _info(record))
        self._branches[id(record)] = made
        made.own.extend(self._leaf(leaf) for leaf in record.leaves)
        below = made if made.info.btype in (CLONES, COLLECTION) else above
        children = (self._branch(child, below) for child in record.branches)
        made.children.extend(child for child in children if child is not None)
        made.info = self._counted(made.info, record.counts, above)
        return made

    def _counted(self, info: ElementInfo, counts: Any, above: Branch | None) -> ElementInfo:
        """``info`` with the branches that count its rows and the numbers in each."""
        count, inner = (self._branches.get(id(each)) for each in counts)
        if info.btype in (CLONES_MEMBER, COLLECTION_MEMBER):
            count = above  # the file points at a branch that was still being read
        return info._replace(count=count, inner=inner)

    def _leaf(self, leaf: Any) -> Any:
        """A leaf, once: what counts it is the very leaf of the branch that does."""
        if id(leaf) not in self._leaves:
            count = None if leaf.count is None else self._leaf(leaf.count)
            self._leaves[id(leaf)] = (
                ObjectLeaf(leaf.name, leaf.title)
                if leaf.classname == "TLeafObject"
                else ElementLeaf(leaf.name, leaf.title, leaf.etype, 0, leaf.ltype, count)
            )
        return self._leaves[id(leaf)]


def _baskets(record: Any) -> Any:
    """What a branch's column says of its baskets: how many there are sets how long it is."""
    return SimpleNamespace(
        seeks=record.basket_seek,
        sizes=record.basket_bytes,
        # With a basket kept in the tree itself, the column ends where that one does: ROOT's
        # table has where it starts, and no more.
        starts=record.basket_entry[: len(record.basket_seek) + 1],
        tot_bytes=record.tot_bytes,
        zip_bytes=record.zip_bytes,
        basket_size=record.basket_size,
        entry_offset_len=record.entry_offset_len,
        file_name=record.file_name,
        home=None,
    )


def _info(record: Any) -> ElementInfo:
    element = record.element or ("", "", 0, 0, -1, 0, -1, 0)
    return ElementInfo(record.classname, *element)
