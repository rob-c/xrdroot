"""What ``TTree::Print`` counts of a tree still being filled into a file.

ROOT sends a branch's basket to its file the moment the basket is full, so a
tree being filled into a file has every basket but each branch's last on
file, and that last one in memory - which ``TBranch::Streamer`` streams with
its branch, so that ``TBranch::GetTotalSize`` and ``TTree::Print``'s total
both count it whole, its key's header twice over. Nothing has marked the end
of the entries yet either: only an explicit ``FlushBaskets`` or the
autoflush has ended a cluster.

This writes the entries into a file in memory as ``TTree::Fill`` would have,
leaving the baskets still filling as they are
(:meth:`xrdroot.wtree.WritableTree.filling`), and reads off what ROOT's tree
holds: the baskets on file and their bytes, each branch's record with its
basket in memory, and the tree's own record with all of them.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from ...wtree import Filling
from .layout import BranchInfo, from_store
from .sizes import alone
from .store import Store, in_memory

__all__ = ["Filled", "filled"]


class Held(NamedTuple):
    """What a branch being filled says of its baskets, by the names a branch read says it."""

    basket_seek: list[int]
    tot_bytes: int
    zip_bytes: int
    basket_size: int
    #: ``fCompress``, or -1 for a branch compressed as its file is.
    compress: int
    #: The branch streamed alone, as ``TBranch::GetTotalSize`` streams it: its basket still
    #: filling among the rest.
    measured: int


class Found(NamedTuple):
    """One branch, as the reader's branches hold one: its record."""

    record: Held


class Filled:
    """A tree being filled, as :func:`.layout.from_store` reads a tree's statistics.

    ``branches`` are the plain columns by name, ``tops`` the branches of objects
    as they stand - their baskets still filling among them - and ``basket_key``
    how long a basket's key is, which streaming those baskets needs.
    """

    def __init__(self, filling: Filling) -> None:
        self.record = filling.record
        self.basket_key = filling.basket_key
        self.tops = filling.tops
        self.branches = {
            name: Found(_held(column, filling)) for name, column in filling.columns.items()
        }


def _held(column: Any, filling: Filling) -> Held:
    return Held(
        list(column.seeks),
        column.tot_bytes,
        column.zip_bytes,
        column.basket_size,
        -1 if column.compress is None else column.compress,
        alone(column, True, filling.basket_key, filling.classname == "TTree"),
    )


def filled(
    store: Store,
    name: str,
    title: str,
    classname: str,
    compression: tuple[str | None, int | None],
) -> tuple[list[BranchInfo], int]:
    """The branches of a tree being filled into a file, and its record's length, as ROOT has
    them before the tree is written."""
    found: list[tuple[list[BranchInfo], int]] = []

    def write(out: Any) -> None:
        tree = store.write(out, name, title, classname, finish=False)
        stats = Filled(tree.filling())
        found.append((from_store(store, stats, True), stats.record))

    in_memory(write, compression)
    return found[0]
