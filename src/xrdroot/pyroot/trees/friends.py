"""Friends, indices and entry lists: which entry of which tree ``GetEntry`` reads.

A friend is read beside a tree: entry ``i`` of the tree reads entry ``i``
of the friend into the friend's addresses - or, when the friend has an
index (``BuildIndex``), the entry whose index values are the tree's own
values of the same names, as ``TTreeIndex`` finds it. An entry list names
the entries a loop, a ``Draw`` or a ``Scan`` goes through.
"""

from __future__ import annotations

import os
import re
from bisect import bisect_right
from typing import Any

import numpy as np

from ...objects import IndexRecord
from ._base import ListOf
from .core import as_root_reads
from .reading import _Reading

__all__ = ["TTreeIndex", "TChainIndex", "_Friends"]


class TTreeIndex:
    """``TTreeIndex``: the entry for each pair of major and minor values."""

    def __init__(
        self,
        major: str = "",
        minor: str = "0",
        keys: list[tuple[int, int]] | None = None,
        *,
        tree: Any = None,
    ) -> None:
        self.major = str(major)
        self.minor = str(minor)
        self._tree = tree
        #: Every entry's two values, by entry: what is written, sorted, with the tree.
        self.keys = list(keys or ())
        self._order: np.ndarray[Any, Any] | None = None
        self._rebuild()

    def _rebuild(self) -> None:
        self.entries: dict[tuple[int, int], int] = {}
        for entry, key in enumerate(self.keys):
            self.entries.setdefault(key, entry)
        self._sorted: list[tuple[tuple[int, int], int]] = sorted(self.entries.items())

    def record(self) -> IndexRecord:
        """The ``TTreeIndex`` as a file keeps it: the entries in the order their major and
        then minor values sort, each with its two values."""
        pairs = np.asarray(self.keys, dtype=np.int64).reshape(-1, 2)
        order = self.GetIndex()
        return IndexRecord(self.major, self.minor, pairs[order, 0], pairs[order, 1], order)

    def GetIndex(self) -> np.ndarray[Any, Any]:
        """Entries in key order, or in the order of blocks during a delayed merge."""
        if self._order is None:
            pairs = np.asarray(self.keys, dtype=np.int64).reshape(-1, 2)
            self._order = np.lexsort((pairs[:, 1], pairs[:, 0]))
        return self._order

    def GetIndexValues(self) -> np.ndarray[Any, Any]:
        return self.record().majors

    def GetIndexValuesMinor(self) -> np.ndarray[Any, Any]:
        return self.record().minors

    def Append(self, index: TTreeIndex | None, delaySort: bool = False) -> None:
        """Offset incoming entries by the previous size. A final null append sorts all blocks."""
        if index is not None:
            if delaySort:
                self._order = np.concatenate((self.GetIndex(), index.GetIndex() + len(self.keys)))
            self.keys.extend(index.keys)
            self._rebuild()
        if not delaySort:
            self._order = None

    def find(self, major: Any, minor: Any) -> int:
        return self.entries.get((int(major), int(minor)), -1)

    def GetEntryNumberWithIndex(self, major: Any, minor: Any = 0) -> int:
        return self.find(major, minor)

    def GetEntryNumberWithBestIndex(self, major: Any, minor: Any = 0) -> int:
        """Return exact entry for ``(major, minor)``, else greatest entry ``<= (major, minor)``."""
        target = (int(major), int(minor))
        stop = bisect_right(self._sorted, (target, len(self.keys)))
        return self._sorted[stop - 1][1] if stop else -1

    def GetEntryNumberFriend(self, parent: Any) -> int:
        """``TTreeIndex::GetEntryNumberFriend``: friend entry matching ``parent``'s current row."""
        entry = int(parent.GetReadEntry())
        columns = parent._columns()
        if self.major not in columns:
            return entry
        major = parent._key(self.major, entry)
        minor = parent._key(self.minor, entry)
        return self.find(major, minor)

    def SetTree(self, tree: Any) -> None:
        self._tree = tree

    def GetTree(self) -> Any:
        return self._tree

    def Clone(self, newname: Any = "") -> TTreeIndex:
        del newname
        made = type(self)(self.major, self.minor, list(self.keys), tree=self._tree)
        if self._order is not None:
            made._order = self._order.copy()
        return made

    def IsValid(self) -> bool:
        return bool(self.major)

    def GetMajorName(self) -> str:
        return self.major

    def GetMinorName(self) -> str:
        return self.minor

    def GetN(self) -> int:
        return len(self.keys)

    def ClassName(self) -> str:
        return "TTreeIndex"

    def Print(self, option: Any = "") -> None:
        """``TTreeIndex::Print``: print the index header and (with ``all``) sorted entries."""
        print(f"Majorname={self.major} Minorname={self.minor}")
        if "all" in str(option).lower():
            rec = self.record()
            for major, minor, entry in zip(
                rec.majors.tolist(), rec.minors.tolist(), rec.entries.tolist(), strict=True
            ):
                print(f"({major}, {minor}) -> {entry}")


class TChainIndex(TTreeIndex):
    """``TChainIndex``: index over a ``TChain`` spanning multiple files."""

    def ClassName(self) -> str:
        return "TChainIndex"

    def GetN(self) -> int:
        """A chain index stores one range per non-empty tree."""
        if self._tree is None:
            return super().GetN()
        return sum(1 for count in self._tree._backing().counts if count)


def _chain_index(counts: list[int], keys: list[tuple[int, int]]) -> type[TTreeIndex]:
    """A chain can search the parts separately only when their key ranges are ordered."""
    from ..core.messages import Warning

    previous = None
    start = 0
    ordered = True
    for count in counts:
        part = keys[start:start + count]
        start += count
        if part:
            if previous is not None and previous > min(part):
                Warning("TChainIndex::TChainIndex",
                        "The indices in files of this chain aren't sorted.")
                ordered = False
            previous = max(part)
    if ordered:
        return TChainIndex
    Warning("TTreePlayer::BuildIndex",
            "Creating a TChainIndex unsuccessful - switching to TTreeIndex (much slower)")
    return TTreeIndex


_Index = TTreeIndex


def index_of(tree: Any) -> _Index | None:
    """The index a tree read from a file was written with - what ``BuildIndex`` made before
    the tree was written - or ``None``."""
    record = getattr(tree, "index", None)
    if record is None:
        return None
    keys: list[tuple[int, int]] = [(0, 0)] * len(record.entries)
    for major, minor, entry in zip(record.majors.tolist(), record.minors.tolist(),
                                   record.entries.tolist(), strict=True):  # fmt: skip
        keys[entry] = (major, minor)
    return _Index(record.major, record.minor, keys)


def _where(friend: Any) -> str:
    """The file a friend's tree is read from, as ROOT's warning names it."""
    source = getattr(friend, "_source", None)
    return str(getattr(source, "name", "") or getattr(friend, "_name", ""))


class _ZombieFriend:
    """Zombie ``TFriendElement`` returned when ``AddFriend`` cannot open the target file/tree."""

    def __init__(self, name: str, filename: str) -> None:
        self._name = name
        self._title = filename

    def IsZombie(self) -> bool:
        return True

    def GetTree(self) -> Any:
        return None

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title


class _FriendsList(ListOf):
    """``TList`` view of a tree's friends whose ``ls()`` prints ROOT's ``Friend Tree`` lines."""

    def ls(self, option: Any = "") -> None:
        del option
        print("OBJ: TList\tTList\tDoubly linked list : 0")
        for friend in self:
            fname = getattr(friend, "_friend_file", "") or ""
            print(f" Friend Tree: {friend.GetName()} in file: {fname}")

    def Print(self, option: Any = "") -> None:
        """``TList::Print`` over friend elements: ROOT's ``OBJ: TFriendElement`` lines."""
        del option
        print(f"Collection name='TList', class='TList', size={len(self)}")
        for friend in self:
            print(f" OBJ: TFriendElement\t{friend.GetName()}\t")


def _has_friend(start: Any, target: Any) -> bool:
    """Whether ``target`` is already reachable in ``start``'s friend graph."""
    seen: set[int] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        for _, child in getattr(node, "_friends", ()):
            if child is target:
                return True
            stack.append(child)
    return False


class _Friends(_Reading):
    """``AddFriend``, ``BuildIndex`` and ``SetEntryList``."""

    def AddFriend(self, friend: Any, alias: Any = "", warn: bool = False) -> Any:
        """Read ``friend`` beside this tree: a tree, or a tree's name and the file it is in."""
        if isinstance(friend, str):
            friend, alias = _opened(friend, alias)
            if isinstance(friend, _ZombieFriend):
                return friend
        name = str(alias or friend.GetName())
        # A friend with an index is read at the entry whose keys match, so it may hold fewer
        # entries than its tree - ROOT allows that. One without an index is read entry for
        # entry, and ROOT warns "FriendElement ... has less entries than its parent Tree".
        indexed = getattr(friend, "_index", None) is not None
        theirs, ours = int(friend.GetEntries()), int(self.GetEntries())
        if not indexed and ours and theirs < ours and not _has_friend(friend, self):
            from ...pyroot.core.messages import message

            message("Warning", "TTree::AddFriend",
                    f"FriendElement {name} in file {_where(friend)} has less entries {theirs} "
                    f"than its parent Tree: {ours}")  # fmt: skip
        self._friends.append((name, friend))
        if self._store is None:
            self._befriend(self._source)
        self._changed()
        return friend

    def GetListOfFriends(self) -> ListOf:
        return _FriendsList(friend for _, friend in self._friends)

    def GetFriend(self, name: str) -> Any:
        return next((friend for alias, friend in self._friends if alias == name), None)

    def RemoveFriend(self, friend: Any) -> None:
        self._friends = [(alias, other) for alias, other in self._friends if other is not friend]

    def _all_friends(self) -> list[tuple[str, Any]]:
        """Friends attached directly, via loaded subtrees, or transitively (cycle-safe)."""
        found: list[tuple[str, Any]] = []
        seen: set[int] = {id(self)}
        queue: list[tuple[str, Any]] = list(self._friends)
        for sub in getattr(self, "_loaded_trees", {}).values():
            queue.extend(sub._friends)
        while queue:
            alias, friend = queue.pop(0)
            if id(friend) in seen:
                continue
            seen.add(id(friend))
            found.append((alias, friend))
            queue.extend(getattr(friend, "_friends", ()))
        return found

    def _load_friends(self, entry: int) -> None:
        if getattr(self, "_loading_friends", False):
            return
        self._loading_friends = True
        try:
            for _, friend in self._all_friends():
                self._load_one_friend(friend, entry)
        finally:
            self._loading_friends = False

    def _load_one_friend(self, friend: Any, entry: int) -> None:
        index = friend._index
        if index is None:
            friend._load(entry, None)
            return
        found = index.find(self._key(index.major, entry), self._key(index.minor, entry))
        if found >= 0:
            friend._load(found, None)

    def _matched(self, backing: Any, text: str, scan: bool = False) -> Any:
        """``backing``, its friends with an index that ``text`` reads matched to it: only
        the entries whose index values each such friend holds, each beside the friend's entry
        of those values - as ROOT's draw passes over an entry its friend has no match for."""
        indexed = self._indexed_read(text)
        if not indexed:
            return self._chain_friends(backing)
        from .copying import subset

        found = [self._entries_in(backing, friend._index) for _, friend in indexed]
        rows = (np.arange(len(backing)) if scan else
                np.flatnonzero(np.logical_and.reduce([matched >= 0 for matched in found])))
        view = as_root_reads(subset(backing, rows, self._name or "tree"))
        for (alias, friend), matched in zip(indexed, found, strict=True):
            places = matched[rows]
            if np.any(places < 0):
                # Scan retains the parent's row. The validity mask blanks any expression
                # which would use the substitute entry, including the selection.
                view.missing_friends[alias] = places < 0
                places = np.maximum(places, 0)
            view.add_friend(subset(friend._backing(), places, alias), alias)
        return view

    def _chain_friends(self, backing: Any) -> Any:
        """Attach unindexed friends to ``backing`` (or a ``Chain`` view without ``add_friend``)."""
        friends = self._all_friends()
        if not friends:
            return backing
        if hasattr(backing, "add_friend"):
            self._befriend(backing)
            return backing
        from .copying import subset

        every = np.arange(len(backing), dtype=np.int64)
        view = as_root_reads(subset(backing, every, self._name or "tree"))
        for alias, friend in friends:
            if friend._index is None:
                view.add_friend(friend._backing(), alias)
        return view

    def _indexed_read(self, text: str) -> list[tuple[str, Any]]:
        """Look up indexed friends by key even if they were attached before BuildIndex.

        The alias is looked for as the START of a dotted name, not as a substring: a
        ``TSelector`` proxy drawn by its file's name - ``tree.Draw("there.C")`` - contains
        ``there.`` and is no read of a friend called ``there``.
        """
        found = []
        for alias, friend in self._all_friends():
            if friend._index is None:
                continue
            if re.search(rf"(?<![\w.]){re.escape(alias)}\.", text):
                found.append((alias, friend))
        return found

    @staticmethod
    def _entries_in(backing: Any, index: _Index) -> np.ndarray[Any, Any]:
        """The friend's entry for each of this tree's, by its index's two values; -1 where it
        has none."""
        read = backing.arrays([index.major, index.minor])
        pairs = zip(_integers(read[index.major]), _integers(read[index.minor]), strict=True)
        return np.asarray([index.find(major, minor) for major, minor in pairs], dtype=np.int64)

    def _key(self, name: str, entry: int) -> Any:
        """This tree's value of an index's name, for finding the friend's matching entry."""
        if name in self._columns():
            return np.asarray(self._batch.value(name, entry)).reshape(-1)[0]
        return float(name) if _is_number(name) else entry

    def GetTreeIndex(self) -> Any:
        """``GetTreeIndex()``: the index built by ``BuildIndex`` or read from file, or ``None``."""
        return self._index

    def SetTreeIndex(self, index: Any) -> None:
        """``SetTreeIndex(index)``: attach a ``TTreeIndex`` or ``TChainIndex`` to this tree."""
        self._index = index

    def BuildIndex(self, major: str, minor: str = "0") -> int:
        """Index the entries by ``major`` and ``minor``; how many were indexed comes back."""
        read = self._backing().arrays([major, minor], aliases=self._known_aliases())
        keys = list(zip(_integers(read[major]), _integers(read[minor]), strict=False))
        cls = TTreeIndex
        if self._classname == "TChain":
            cls = _chain_index(self._backing().counts, keys)
        self._index = cls(major, minor, keys, tree=self)
        return len(keys)

    def GetEntryNumberWithIndex(self, major: Any, minor: Any = 0) -> int:
        """The entry whose index values are these, or ``-1``."""
        if self._index is None:
            return -1
        return int(self._index.find(major, minor))

    def GetEntryNumberWithBestIndex(self, major: Any, minor: Any = 0) -> int:
        """The exact or nearest preceding entry for ``(major, minor)``, or ``-1``."""
        if self._index is None:
            return -1
        return int(self._index.GetEntryNumberWithBestIndex(major, minor))

    def GetEntryWithIndex(self, major: Any, minor: Any = 0) -> int:
        """Read the entry whose index values are these; its bytes, or ``-1`` if there is none."""
        entry = self.GetEntryNumberWithIndex(major, minor)
        return -1 if entry < 0 else self.GetEntry(entry)

    def SetEntryList(self, entries: Any, option: str = "") -> None:
        """Go through only the entries in ``entries`` from now on; ``None`` for all again."""
        self._entry_list = entries

    def GetEntryList(self) -> Any:
        return self._entry_list

    def _listed(self) -> Any:
        """The entries the entry list names, in order, by their numbers in this tree."""
        return self._entry_list._entries()

    def _enter_in(self, entries: Any, kept: list[int]) -> None:
        """Put this tree's entries ``kept`` in the list ``entries``, for ``Draw(">>list")``."""
        entries._enter_many(kept, self)


def _integers(values: Any) -> list[int]:
    return [int(value) for value in np.broadcast_to(np.asarray(values), (len(values),))]


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def _find_in_memory(tree_name: str) -> Any:
    """Look up an in-memory tree/chain by name in ``gDirectory`` or live chains."""
    from ..core.directories import current_directory
    from .chain import _CHAINS

    found = current_directory().FindObject(tree_name)
    if found is None and hasattr(current_directory(), "Get"):
        found = current_directory().Get(tree_name)
    return found if found is not None else _CHAINS.get(tree_name)


def _missing_friend(alias: str, tree_name: str, filename: Any) -> tuple[_ZombieFriend, str]:
    """Report a missing friend file/tree as ROOT does and return a zombie handle."""
    from ..core.messages import message

    message("Error", "TFile::TFile", "file %s does not exist", str(filename))
    message("Error", "TFile::TFile", "file %s does not exist", str(filename))
    message(
        "Error",
        "TTree::AddFriend",
        "Cannot find tree '%s' in file '%s', friend not added",
        tree_name,
        str(filename),
    )
    label = alias or tree_name
    return _ZombieFriend(label, str(filename)), label


def _open_from_source(tree_name: str, filename: Any, named: bool) -> Any:
    """Open ``tree_name`` from a path or open ``TFile``, returning ``None`` on error."""
    from ...file import open_root
    from . import wrap

    try:
        source = open_root(os.fspath(filename)) if named else filename
        return source.Get(tree_name) if hasattr(source, "Get") else wrap(source[tree_name])
    except (OSError, KeyError):
        return None


def _memory_fallback(tree_name: str, filename: Any, named: bool, alias: str) -> Any:
    """Resolve ``AddFriend("t", "t")`` to an in-memory tree/chain when no file exists."""
    if named and not alias and str(filename) == tree_name:
        return _find_in_memory(tree_name)
    return None


def _opened(name: str, filename: Any) -> tuple[Any, str]:
    """The tree ``AddFriend("alias=name", "file.root")`` names, and the alias it is under."""
    raw_alias, _, raw_tree = name.rpartition("=")
    alias, tree_name = raw_alias.strip(), raw_tree.strip()
    if not filename:
        found = _find_in_memory(tree_name)
        if found is not None:
            return found, alias or tree_name
    named = isinstance(filename, (str, os.PathLike))
    found = _open_from_source(tree_name, filename, named)
    if found is None:
        in_mem = _memory_fallback(tree_name, filename, named, alias)
        if in_mem is not None:
            return in_mem, tree_name
        return _missing_friend(alias, tree_name, filename)
    if named:
        found._friend_file = os.fspath(filename)
    return found, alias or tree_name
