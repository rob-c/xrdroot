"""``TEntryList``: the entry numbers of a tree that a selection kept - or of several trees.

``tree.Draw(">>elist", cut, "entrylist")`` makes one, and
``tree.SetEntryList(elist)`` makes a loop, a ``Draw`` or a ``Scan`` go
through those entries alone. Its entries are kept in order and once each,
as ROOT keeps them, and as runs - ``EnterRange(0, 10**9)`` costs two numbers,
not a billion.

A list of entries of more than one tree holds a sub-list per tree, in the
order the trees were met (``GetLists``): entering an entry of a second tree
turns the list into one of sub-lists, and ``AddSubList`` adds one. Its
entries, ``GetN`` and ``GetEntry``, run through the sub-lists in order;
``TChain::SetEntryList(list, "sync")`` gives each sub-list the number of the
chain's tree it is of, which ``GetEntryAndTree`` hands back.
"""

from __future__ import annotations

import copy
import os
from collections.abc import Iterable, Iterator
from typing import Any

import numpy as np

from ..core.paths import expanded
from ..core.records import MEMBERS, tobject_members
from ..core.wrapping import register_members
from ._base import _TObjectLike

__all__ = ["TEntryList", "TEntryListArray", "TEventList"]

#: An empty run of entries.
_NONE = np.zeros(0, dtype=np.int64)


class _Runs:
    """Entry numbers as sorted, disjoint runs ``[start, end)``."""

    def __init__(self) -> None:
        self.starts, self.ends = _NONE, _NONE

    def add(self, starts: Any, ends: Any) -> None:
        """The runs ``[starts[i], ends[i])`` added, merged with those held."""
        low = np.concatenate([self.starts, np.asarray(starts, dtype=np.int64)])
        high = np.concatenate([self.ends, np.asarray(ends, dtype=np.int64)])
        keep = high > low
        low, high = low[keep], high[keep]
        if not len(low):
            return
        order = np.argsort(low, kind="stable")
        low, high = low[order], high[order]
        reach = np.maximum.accumulate(high)
        breaks = np.concatenate([[True], low[1:] > reach[:-1]])
        firsts = np.flatnonzero(breaks)
        self.starts, self.ends = low[firsts], np.maximum.reduceat(high, firsts)

    def remove(self, entry: int) -> None:
        """One entry taken out, splitting the run it is in."""
        at = self.find(entry)
        start, end = int(self.starts[at]), int(self.ends[at])
        pieces_low = [s for s, e in ((start, entry), (entry + 1, end)) if e > s]
        pieces_high = [e for s, e in ((start, entry), (entry + 1, end)) if e > s]
        self.starts = np.concatenate([self.starts[:at], pieces_low, self.starts[at + 1 :]])
        self.ends = np.concatenate([self.ends[:at], pieces_high, self.ends[at + 1 :]])
        self.starts, self.ends = self.starts.astype(np.int64), self.ends.astype(np.int64)

    def subtract(self, starts: Any, ends: Any) -> None:
        """The runs ``[starts[i], ends[i])`` dropped from those held, in one sweep.

        ROOT drops a subtracted list entry by entry, which is the same set; the ends of every
        run kept and every run dropped cut the number line into pieces whose membership never
        changes, so the pieces that survive are found at once.
        """
        drop_low = np.asarray(starts, dtype=np.int64)
        drop_high = np.asarray(ends, dtype=np.int64)
        keep = drop_high > drop_low
        drop_low, drop_high = drop_low[keep], drop_high[keep]
        if not len(drop_low) or not len(self.starts):
            return
        edges = np.unique(
            np.concatenate([self.starts, self.ends, drop_low, drop_high]).astype(np.int64)
        )
        opens = edges[:-1]
        wanted = _covered(self.starts, self.ends, opens) & ~_covered(drop_low, drop_high, opens)
        if not wanted.any():
            self.starts, self.ends = _NONE, _NONE
            return
        begins = np.flatnonzero(wanted & np.concatenate([[True], ~wanted[:-1]]))
        finishes = np.flatnonzero(wanted & np.concatenate([~wanted[1:], [True]]))
        self.starts, self.ends = opens[begins], edges[finishes + 1]

    def find(self, entry: int) -> int:
        """The run holding ``entry``, or -1."""
        at = int(np.searchsorted(self.starts, entry, side="right")) - 1
        return at if at >= 0 and entry < self.ends[at] else -1

    def count(self) -> int:
        return int((self.ends - self.starts).sum())

    def at(self, index: int) -> int:
        """The ``index``-th entry, in order, or -1."""
        lengths = self.ends - self.starts
        totals = np.cumsum(lengths)
        if not 0 <= index < (int(totals[-1]) if len(totals) else 0):
            return -1
        run = int(np.searchsorted(totals, index, side="right"))
        return int(self.starts[run] + index - (totals[run] - lengths[run]))

    def array(self) -> np.ndarray[Any, Any]:
        if not len(self.starts):
            return _NONE
        return np.concatenate([np.arange(s, e, dtype=np.int64)
                               for s, e in zip(self.starts, self.ends, strict=True)])  # fmt: skip


def _covered(low: np.ndarray[Any, Any], high: np.ndarray[Any, Any], points: Any) -> Any:
    """Whether each of ``points`` falls inside one of the sorted, disjoint runs ``[low, high)``."""
    at = np.searchsorted(low, points, side="right") - 1
    return (at >= 0) & (np.asarray(points) < high[np.maximum(at, 0)])


def file_name(path: str) -> str:
    """The name a list records of a file: its whole path, or its URL as it is."""
    if "://" in path:
        return path
    return os.path.realpath(expanded(path))


def _entry_blocks(entries: np.ndarray[Any, Any], tobject: Any) -> list[Any]:
    """Pack sorted entry numbers into ``TEntryListBlock`` records."""
    from ...entries import BLOCK
    from ...writer import Record

    if not len(entries):
        return []
    blocks: list[Any] = []
    nblocks = int(entries[-1]) // BLOCK + 1
    for blk in range(nblocks):
        lo, hi = blk * BLOCK, (blk + 1) * BLOCK
        offsets = (entries[(entries >= lo) & (entries < hi)] - lo).astype(np.uint16)
        blocks.append(
            Record(
                "TEntryListBlock",
                {
                    "TObject": tobject,
                    "fNPassed": len(offsets),
                    "fN": len(offsets),
                    "fIndices": offsets,
                    "fType": 1,
                    "fPassing": True,
                },
            )
        )
    return blocks


def _names_of(tree: Any, entering: bool) -> tuple[str, str]:
    """The tree name and file name a list records of ``tree``: its path in its file and the
    file's, or - a tree in memory - its name, which ``Enter`` prefixes with ``gROOT``'s."""
    found = getattr(tree, "GetCurrentFile", lambda: None)()
    if found is not None:
        return str(tree.GetName()), file_name(str(found.GetName()))
    if not entering:
        return str(tree.GetName()), ""
    from ..core.troot import gROOT

    return f"{gROOT.GetName()}/{tree.GetName()}", ""


class TEntryList(_TObjectLike):
    """``TEntryList([name, title[, tree | treename, filename]])``: entry numbers, in order, each
    once - of one tree, or of several in sub-lists."""

    _classname = "TEntryList"

    def __init__(self, name: str = "", title: str = "", tree: Any = None,
                 filename: Any = None) -> None:  # fmt: skip
        super().__init__(name, title)
        self._runs = _Runs()
        self._lists: list[TEntryList] | None = None
        #: Which elements of an entry a selection kept, by entry - an array list's answer to
        #: a cut over a collection, where the entry survives but some of its elements do not.
        self._subentries: dict[int, np.ndarray[Any, Any]] = {}
        self._tree_name, self._file_name = "", ""
        if isinstance(tree, str):
            self._tree_name, self._file_name = tree, str(filename or "")
        elif tree is not None:
            self._tree_name, self._file_name = _names_of(tree, False)
        self._tree_number = -1
        self._next = 0
        self._directory: Any = None

    def GetDirectory(self) -> Any:
        return self._directory

    def SetDirectory(self, directory: Any) -> None:
        from ..core.objects import SetOwnership

        if self._directory is not None and hasattr(self._directory, "Remove"):
            self._directory.Remove(self)
        if directory is not None and directory != 0 and bool(directory):
            real = directory.__real__() if hasattr(directory, "__real__") else directory
            if hasattr(real, "Append"):
                real.Append(self, True)
            self._directory = real
            SetOwnership(self, False)
        else:
            self._directory = None
            SetOwnership(self, True)

    def __deepcopy__(self, memo: dict[int, Any]) -> TEntryList:
        """Copy everything except the owning directory (an open file cannot be deep-copied)."""
        made = type(self).__new__(type(self))
        memo[id(self)] = made
        for name, value in self.__dict__.items():
            made.__dict__[name] = None if name == "_directory" else copy.deepcopy(value, memo)
        return made

    def _members(self, named: dict[str, Any], tobject: Any) -> dict[str, Any]:
        """ROOT ``TEntryList`` streamer record members for writing to a file."""
        from ...writer import Record

        blocks = _entry_blocks(self._entries(), tobject) if self._lists is None else []
        sublists = (
            [
                Record("TEntryList", sub._members(named, tobject), sub.GetTitle())
                for sub in self._lists
            ]
            if self._lists is not None
            else None
        )
        return {
            "TNamed": named,
            "fLists": sublists,
            "fNBlocks": len(blocks),
            "fBlocks": blocks or None,
            "fN": int(self.GetN()),
            "fEntriesToProcess": int(self.GetN()),
            "fTreeName": self._tree_name,
            "fFileName": self._file_name,
            "fReapply": False,
        }

    @classmethod
    def _from_engine(cls, source: Any) -> TEntryList:
        """Build a :class:`TEntryList` from an :class:`xrdroot.entries.EntryList`."""
        made = cls(source.name, source.title)
        made._tree_name = source.tree_name
        made._file_name = source.file_name
        if source.lists:
            for sub in source.lists:
                made.AddSubList(cls._from_engine(sub))
        elif len(source.entries):
            made._enter_many(source.entries)
        return made

    def __repr__(self) -> str:
        return f"<TEntryList {self._name!r} of {self.GetN()} entries>"

    def __len__(self) -> int:
        return self.GetN()

    def __iter__(self) -> Iterator[int]:
        entries: list[int] = self._entries().tolist()
        return iter(entries)

    def _entries(self) -> np.ndarray[Any, Any]:
        if self._lists is not None:
            return np.concatenate([_NONE, *(each._entries() for each in self._lists)])
        return self._runs.array()

    # -- which list an entry goes in ------------------------------------------------------

    def _target(self, tree: Any, filename: Any = None, entering: bool = True) -> TEntryList:
        """The list an entry of ``tree`` (or of the tree named so, in ``filename``) goes in:
        this one, or - once a second tree is met - the sub-list for it. A selection drawn
        into the list (``entering`` false) names a tree in memory as the tree does."""
        if tree is None:
            return self
        names = (tree, str(filename or "")) if isinstance(tree, str) else _names_of(tree, entering)
        if self._lists is None and (not self._tree_name or names == self._names()):
            self._tree_name, self._file_name = names
            return self
        return self._sub_list(names)

    def _names(self) -> tuple[str, str]:
        return self._tree_name, self._file_name

    def _sub_list(self, names: tuple[str, str]) -> TEntryList:
        if self._lists is None:  # this list's entries become the first sub-list
            first = type(self)("", "", *self._names())
            first._runs, self._runs = self._runs, _Runs()
            first._subentries, self._subentries = self._subentries, {}
            self._lists = [first]
        found = next((each for each in self._lists if each._names() == names), None)
        if found is None:
            found = type(self)("", "", *names)
            self._lists.append(found)
        return found

    # -- entries -----------------------------------------------------------------------------

    def _enter_many(self, entries: Iterable[int], tree: Any = None,
                    elements: Any = None) -> None:  # fmt: skip
        """Put ``entries`` in, each once - and with ``elements``, which of each one's elements
        to keep: the places in that entry's own collection a selection left."""
        values = np.unique(np.fromiter((int(e) for e in entries), dtype=np.int64))
        target = self._target(tree, entering=False)
        target._runs.add(values, values + 1)
        for entry in values:
            inside = None if elements is None else elements.get(int(entry))
            if inside is None:
                continue
            held = target._subentries.get(int(entry))
            target._subentries[int(entry)] = (
                np.asarray(inside, dtype=np.int64) if held is None else np.union1d(held, inside)
            )

    def Enter(self, entry: int, tree: Any = None, filename: Any = None) -> bool:
        """``Enter(entry[, tree])`` or ``Enter(entry, treename, filename)``: whether it is new."""
        target = self._target(tree, filename)
        new = target._runs.find(int(entry)) < 0
        target._runs.add([int(entry)], [int(entry) + 1])
        return new

    def EnterRange(self, start: Any, end: Any, tree: Any = None, step: Any = 1) -> int:
        """``EnterRange(start, end[, tree])``: the entries from ``start`` up to ``end``; how many
        were added."""
        target = self._target(tree)
        before = target._runs.count()
        if int(step) == 1:
            target._runs.add([int(start)], [int(end)])
        else:
            values = np.arange(int(start), int(end), int(step), dtype=np.int64)
            target._runs.add(values, values + 1)
        return target._runs.count() - before

    def Remove(self, entry: int, tree: Any = None) -> bool:
        target = self._target(tree)
        found = target._runs.find(int(entry)) >= 0
        if found:
            target._runs.remove(int(entry))
        return found

    def Contains(self, entry: int, tree: Any = None) -> int:
        return int(self._target(tree)._runs.find(int(entry)) >= 0)

    def GetN(self) -> int:
        if self._lists is not None:
            return sum(each.GetN() for each in self._lists)
        return self._runs.count()

    def GetEntry(self, index: int) -> int:
        """The ``index``-th entry number, in order - through the sub-lists - or ``-1`` past the
        end."""
        return (
            self.GetEntryAndTree(index)[0] if self._lists is not None else self._runs.at(int(index))
        )

    def GetEntryAndTree(self, index: Any, treenum: Any = None) -> Any:
        """``GetEntryAndTree(index, treenum)``: the entry in its tree, and - into ``treenum`` -
        which of the chain's trees it is in, as ``SetEntryList(list, "sync")`` numbered them."""
        from ..core.refs import store

        found, number = self._located(int(index))
        if treenum is not None:
            store(treenum, number)
        return found if treenum is not None else (found, number)

    def _located(self, index: int) -> tuple[int, int]:
        if self._lists is None:
            found = self._runs.at(index)
            return found, (self._tree_number if found >= 0 else -1)
        for each in self._lists:
            size = each.GetN()
            if index < size:
                return each._runs.at(index), each._tree_number
            index -= size
        return -1, -1

    def Next(self) -> int:
        """The entry after the one ``Next`` gave last, or ``-1`` when there are no more."""
        found = self.GetEntry(self._next)
        self._next += 1
        return found

    def Add(self, other: TEntryList) -> None:
        """``Add``: another list's entries - of its own tree, or of each of its sub-lists."""
        for each in other._lists if other._lists is not None else [other]:
            target = self._target(each._tree_name or None, each._file_name)
            target._runs.add(each._runs.starts, each._runs.ends)
            for entry, inside in each._subentries.items():
                held = target._subentries.get(int(entry))
                target._subentries[int(entry)] = (
                    np.asarray(inside, dtype=np.int64) if held is None else np.union1d(held, inside)
                )

    def Subtract(self, other: TEntryList) -> None:
        """``Subtract``: the entries ``other`` holds of this list's tree are dropped.

        ROOT subtracts one sub-list at a time when this list has them, and otherwise looks
        among ``other``'s sub-lists for the one of the same tree and file: a list of another
        tree leaves this one as it was, and an empty one changes nothing.
        """
        if self._lists is not None:
            for each in self._lists:
                each.Subtract(other)
            return
        for each in other._lists if other._lists is not None else [other]:
            if each._tree_name == self._tree_name and each._file_name == self._file_name:
                self._runs.subtract(each._runs.starts, each._runs.ends)
                break

    def AddSubList(self, other: TEntryList) -> None:
        """``AddSubList``: ``other`` as the next sub-list."""
        if self._lists is None:
            self._lists = []
        self._lists.append(other)

    def GetLists(self) -> Any:
        """``GetLists``: the sub-lists, a ``TList``, or ``None`` when this list is of one tree."""
        if self._lists is None:
            return None
        from ..core.collections import TList

        made = TList()
        for each in self._lists:
            made.Add(each)
        return made

    def GetEntryList(self, treename: Any, filename: Any = "", option: Any = "") -> Any:
        """``GetEntryList(treename, filename)``: the sub-list of that tree, or ``None``."""
        wanted = (str(treename), str(filename or ""))
        lists = self._lists if self._lists is not None else [self]
        return next((each for each in lists if each._names() == wanted), None)

    def Reset(self) -> None:
        self._runs, self._lists, self._next = _Runs(), None, 0
        self._subentries = {}

    def SetTree(self, tree: Any, filename: str = "") -> None:
        if isinstance(tree, str):
            self._tree_name, self._file_name = tree, str(filename)
        else:
            self._tree_name, self._file_name = _names_of(tree, False)

    def SetTreeName(self, name: Any) -> None:
        self._tree_name = str(name)

    def SetFileName(self, name: Any) -> None:
        self._file_name = str(name)

    def SetTreeNumber(self, number: Any) -> None:
        self._tree_number = int(number)

    def GetTreeName(self) -> str:
        return self._tree_name

    def GetFileName(self) -> str:
        return self._file_name

    def GetTreeNumber(self) -> int:
        return self._tree_number

    def Print(self, option: str = "") -> None:
        """What ``TEntryList::Print`` shows: tree, file and count, and with ``all`` each entry -
        of each of its sub-lists, when it has them."""
        for each in self._lists or []:
            each.Print(option)
        if self._lists is not None:
            return
        print(f"{self._tree_name} {self._file_name} {self.GetN()}")
        if "all" in str(option).lower():
            for entry in self._entries().tolist():
                print(entry)


class TEntryListArray(TEntryList):
    """``TEntryListArray``: a ``TEntryList`` that also says which elements of each entry
    a selection kept.

    A cut over a collection's elements keeps some of them and not the entry, so a list of
    the entry numbers alone cannot draw back what the cut drew: it would draw every element
    of every entry it lists. The array list holds, for each entry, the places within that
    entry's collection the cut passed, and reading the entries through it draws those alone.
    """

    _classname = "TEntryListArray"

    def __init__(self, name: Any = "", title: str = "", tree: Any = None,
                 filename: Any = None) -> None:  # fmt: skip
        """``TEntryListArray([name, title[, tree | treename, filename]])`` - or, given another
        entry list, a copy of it with room for the elements a cut keeps."""
        if isinstance(name, TEntryList):
            self._taken_from(name)
            return
        super().__init__(name, title, tree, filename)

    def _taken_from(self, other: TEntryList) -> None:
        """Be ``other`` over again, sub-lists and all, each of them an array list too."""
        super().__init__(other.GetName(), other.GetTitle(), other._tree_name, other._file_name)
        self._runs = copy.deepcopy(other._runs)
        self._subentries = {
            int(entry): np.array(inside, dtype=np.int64)
            for entry, inside in other._subentries.items()
        }
        if other._lists is not None:
            made: list[TEntryList] = []
            for sub in other._lists:
                taken = TEntryListArray()
                taken._taken_from(sub)
                made.append(taken)
            self._lists = made


class TEventList(_TObjectLike):
    """``TEventList``: classic ROOT list of selected entry numbers with set operations."""

    _classname = "TEventList"

    def __init__(self, name: str = "", title: str = "") -> None:
        super().__init__(name, title)
        self._list: list[int] = []
        self._directory: Any = None
        self._reapply_cut = False

    def Enter(self, entry: int) -> None:
        idx = int(entry)
        if idx not in self._list:
            self._list.append(idx)

    def Contains(self, entry: int) -> bool:
        return int(entry) in self._list

    def GetEntry(self, index: int) -> int:
        pos = int(index)
        return self._list[pos] if 0 <= pos < len(self._list) else -1

    def GetIndex(self, entry: int) -> int:
        try:
            return self._list.index(int(entry))
        except ValueError:
            return -1

    def GetN(self) -> int:
        return len(self._list)

    def __len__(self) -> int:
        return len(self._list)

    def __iter__(self) -> Iterator[int]:
        return iter(self._list)

    def Reset(self, option: Any = "") -> None:
        del option
        self._list.clear()

    def Sort(self) -> None:
        self._list.sort()

    def Add(self, other: TEventList) -> None:
        for entry in other._list:
            self.Enter(entry)

    def Subtract(self, other: TEventList) -> None:
        drop = set(other._list)
        self._list = [entry for entry in self._list if entry not in drop]

    def Intersect(self, other: TEventList) -> None:
        keep = set(other._list)
        self._list = [entry for entry in self._list if entry in keep]

    def GetReapplyCut(self) -> bool:
        return self._reapply_cut

    def SetReapplyCut(self, apply: bool = False) -> None:
        self._reapply_cut = bool(apply)

    def GetDirectory(self) -> Any:
        return self._directory

    def __deepcopy__(self, memo: dict[int, Any]) -> TEventList:
        """Copy everything except the owning directory (an open file cannot be deep-copied)."""
        made = type(self).__new__(type(self))
        memo[id(self)] = made
        for name, value in self.__dict__.items():
            made.__dict__[name] = None if name == "_directory" else copy.deepcopy(value, memo)
        return made

    def _members(self, named: dict[str, Any]) -> dict[str, Any]:
        """ROOT ``TEventList`` streamer record members for writing to a file."""
        return {
            "TNamed": named,
            "fN": len(self._list),
            "fSize": len(self._list),
            "fDelta": 100,
            "fReapply": self._reapply_cut,
            "fList": np.asarray(self._list, dtype=np.int64),
        }

    @classmethod
    def _from_engine(cls, source: Any) -> TEventList:
        """Build a :class:`TEventList` from an :class:`xrdroot.entries.EntryList`."""
        made = cls(source.name, source.title)
        made._reapply_cut = bool(source.members.get("fReapply", False))
        for entry in source.entries:
            made.Enter(int(entry))
        return made

    def SetDirectory(self, directory: Any) -> None:
        from ..core.objects import SetOwnership

        if self._directory is not None and hasattr(self._directory, "Remove"):
            self._directory.Remove(self)
        if directory is not None and directory != 0 and bool(directory):
            real = directory.__real__() if hasattr(directory, "__real__") else directory
            if hasattr(real, "Append"):
                real.Append(self, True)
            self._directory = real
            SetOwnership(self, False)
        else:
            self._directory = None
            SetOwnership(self, True)


#: How many entries ROOT's ``TEventList`` has room for at first, which doubles as it fills.
ROOM = 100


def _room(count: int) -> int:
    """``fSize`` of a list that was given ``count`` entries one after another."""
    size = ROOM
    while size < count:
        size *= 2
    return size


def _event_list(obj: TEventList, writer: Any) -> dict[str, Any]:
    """A ``TEventList``'s members: its entries, and the room ROOT would have for them."""
    count = obj.GetN()
    named = {"TObject": tobject_members(obj, writer), "fName": obj.GetName(),
             "fTitle": obj.GetTitle()}  # fmt: skip
    return {"TNamed": named, "fN": count, "fSize": _room(count), "fDelta": ROOM,
            "fReapply": obj.GetReapplyCut(), "fList": list(obj)}  # fmt: skip


def _event_list_from(members: Any) -> TEventList:
    """A ``TEventList`` from the members a record of one has."""
    made = TEventList(members["TNamed"]["fName"], members["TNamed"]["fTitle"])
    made._list = [int(entry) for entry in members["fList"]]
    made.SetReapplyCut(bool(members["fReapply"]))
    return made


MEMBERS["TEventList"] = _event_list
register_members("TEventList", _event_list_from)
