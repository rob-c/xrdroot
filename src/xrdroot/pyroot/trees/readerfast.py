"""ROOT 7's ``TTreeReaderFast``: a tree's entries walked a basket at a time.

``TTreeReader`` reads an entry through the proxies of the branches a macro declared
values for, which is one block of a thousand entries a branch and then a value per
entry: what a loop over ten million entries of one number cannot afford. ROOT 7's
``TTreeReaderFast`` is the reader for that loop - it walks the entries of a tree a
basket at a time and hands each value straight out of the basket's own array - and
this is it, over the same bulk read ``TBranch::GetBulkRead`` uses.

What a loop over it looks like is ROOT's own: the ranged ``for`` yields the entry
numbers, and ``*myValue`` is the value of the entry the loop is at.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np

from .reader import ENTRY_NO_TREE, ENTRY_NOT_LOADED, ENTRY_VALID, TTreeReader, _Read

__all__ = ["TTreeReaderFast", "TTreeReaderValueFast"]


class TTreeReaderFast(TTreeReader):
    """``ROOT::Experimental::TTreeReaderFast``: a tree's entries, a basket at a time.

    It is a ``TTreeReader`` in what it is asked - the entry it is at, its status, the tree
    it walks - and differs in how a value is read: the entries of the basket the reader has
    come to are read once, into one array per branch, and every entry of that basket is
    served from it.
    """

    def __init__(self, tree: Any = None, where: Any = None) -> None:
        super().__init__(tree, where)
        #: ``name -> (values, first entry, one past the last entry)``: the basket of values a
        #: value reader last needed, kept until the reader walks past it.
        self._held: dict[str, tuple[Any, int, int]] = {}

    def __iter__(self) -> Iterator[int]:
        """The entry numbers, in order: what ``for (auto i : reader)`` walks."""
        if self._tree is None:
            return
        stop = self._stop()
        self._status = ENTRY_VALID if stop > self._begin else ENTRY_NOT_LOADED
        for entry in range(max(0, self._begin), stop):
            self._entry = entry
            self._tree._read_entry = entry
            yield entry

    def SetEntry(self, entry: int) -> int:
        """``SetEntry``: ROOT's answer for the entry given, and the basket it is in dropped
        when it is another one."""
        status = super().SetEntry(entry)
        for name, (_values, first, stop) in self._held.items():
            if not first <= self._entry < stop:
                del self._held[name]  # another basket: the block read before is gone
                break
        return status

    def GetEntryStatus(self) -> int:
        """``GetEntryStatus()``: ``kEntryNoTree`` until a tree is set, else what ``SetEntry``
        last answered - which for ``TTreeReaderFast`` is ROOT's ``fEntryStatus``."""
        return ENTRY_NO_TREE if self._tree is None else self._status

    def _fast_value(self, name: str, entry: int) -> Any:
        """Entry ``entry`` of branch ``name``, read with the rest of its basket."""
        held = self._held.get(name)
        if held is not None and held[1] <= entry < held[2]:
            return held[0][entry - held[1]]
        values, first = self._basket_values(name, entry)
        self._held[name] = (values, first, first + len(values))
        return values[entry - first]

    def _basket_values(self, name: str, entry: int) -> tuple[Any, int]:
        """The values of the basket holding ``entry``, and the entry that basket starts at.

        One read of one basket, which is what makes a walk of the branch cheap: ROOT's own
        ``TTreeReaderFast`` reads the basket and hands out its entries in the same way.
        """
        tree = self._tree
        if tree is None:
            raise KeyError(f"no tree is attached to this reader for branch {name!r}")
        record = tree._reader_record(name)
        branch = tree._reader_branch(name)
        if record is None or branch is None:
            raise KeyError(f"the tree {tree.GetName()!r} has no branch called {name!r}")
        starts = record.basket_entry
        found = int(np.searchsorted(np.asarray(starts, dtype=np.int64), entry, side="right")) - 1
        first, stop = int(starts[found]), int(starts[found + 1])
        return branch.array(first, stop), first


class TTreeReaderValueFast(_Read):
    """``ROOT::Experimental::TTreeReaderValueFast<T>``: one branch's value, out of its basket.

    What it shares with ``TTreeReaderValue`` is the setup: the branch it reads, the status of
    finding it. What it does not is the read: there is no proxy and no address, the value
    being an element of the array the fast reader read the basket into.
    """

    def __deref__(self) -> Any:
        """C++'s ``*value``: the entry the reader is at, out of the basket it read."""
        return self._value()

    _cint_cell = True

    def __float__(self) -> float:
        return float(self.__deref__())

    def _value(self) -> Any:
        self._attach()
        reader = self._reader
        tree = reader.GetTree()
        if tree is None or getattr(tree, "_read_entry", -1) < 0:
            self._read_status = self.kReadError
            raise ValueError(
                f"{self._name!r} has no value until the reader is at an entry; call Next first"
            )
        if not isinstance(reader, TTreeReaderFast):
            raise TypeError(
                "TTreeReaderValueFast reads through a TTreeReaderFast; give it one, and a "
                "TTreeReader keeps its own TTreeReaderValue"
            )
        self._read_status = self.kReadSuccess
        return reader._fast_value(self._name, tree._read_entry)
