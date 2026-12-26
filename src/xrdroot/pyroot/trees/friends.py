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
from typing import Any, NamedTuple

import numpy as np

from ...objects import IndexRecord
from ._base import ListOf, _BackRef, null_list
from .core import as_root_reads
from .reading import _Reading

__all__ = [
    "TTreeIndex",
    "TChainIndex",
    "RFriendInfo",
    "FriendEntry",
    "TreeUtils",
    "get_friend_info",
    "make_friends",
    "_Friends",
]


class TTreeIndex:
    """``TTreeIndex``: the entry for each pair of major and minor values."""

    _tree: _BackRef[Any] = _BackRef("tree")
    _parent: _BackRef[Any] = _BackRef("parent")

    def __init__(
        self,
        major: Any = "",
        minor: Any = "0",
        keys: Any = None,
        *,
        tree: Any = None,
    ) -> None:
        if tree is None and isinstance(keys, str) and _is_a_tree(major):
            # TTreeIndex(tree, majorname, minorname): the form a macro writes, which has the
            # tree read its own values for the two names rather than being given them.
            tree, major, minor, keys = major, minor, keys, None
        self.major = str(major)
        self.minor = str(minor)
        self._tree = tree
        #: Every entry's two values, by entry: what is written, sorted, with the tree.
        self.keys = list(keys) if keys is not None else _index_keys(tree, self.major, self.minor)
        self._order: np.ndarray[Any, Any] | None = None
        #: The parent tree this index was last measured against, and the names it cannot read.
        self._parent = None
        self._unreadable: list[str] = []
        self._rebuild()
        self._report_duplicates()

    def _report_duplicates(self) -> None:
        """Say what ROOT says when two entries carry one key, and look only for that one
        unless ``gDebug`` asks for every duplicate."""
        from ..core import troot
        from ..core.messages import Error, Warning

        found = _duplicate_entries(self.keys)
        if not found:
            return
        every = int(getattr(troot, "gDebug", 0)) >= 1
        for entry in found if every else found[:1]:
            major, minor = self.keys[entry]
            Error(
                "TTreeIndex::TTreeIndex",
                "In entry %d, a duplicate key was found value at (%s, %s) = (%d, %d)",
                entry,
                self.major,
                self.minor,
                major,
                minor,
            )
        if not every:
            Warning(
                "TTreeIndex::TTreeIndex",
                "Further potential duplicates won't be checked, use gDebug >= 1 to check all.",
            )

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
        """``TTreeIndex::GetEntryNumberFriend``: friend entry matching ``parent``'s current row.

        A parent that cannot read both of the index's names has no key to look the friend up
        by, and ROOT then answers the parent's own entry - the friend read in step with it -
        or ``-2`` when the friend has no such entry to read.
        """
        entry = int(parent.GetReadEntry())
        if not self.IsValidFor(parent):
            return -2 if entry >= int(self._tree.GetEntries()) else entry
        major = parent._key(self.major, entry)
        minor = parent._key(self.minor, entry)
        return self.find(major, minor)

    def IsValidFor(self, parent: Any) -> bool:
        """``TTreeIndex::IsValidFor``: can this index be applied to ``parent``?

        ROOT asks by compiling the major name and then the minor name as a formula on the
        parent, with this index's own tree locked out of the search, so a parent that has
        neither branch says so once per name in ``TTreeFormula::Compile``'s words and the
        answer is no. The answer is kept for that parent, as ROOT keeps the two compiled
        formulas and never compiles them again.
        """
        if self._parent is not parent:
            from ..core.messages import Error

            self._parent = parent
            self._unreadable = [
                name for name in (self.major, self.minor) if not _readable_on(parent, name)
            ]
            for name in self._unreadable:
                Error("TTreeFormula::Compile", ' Bad numerical expression : "%s"', name)
        return not self._unreadable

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
        """``TTreeIndex::Print``: ROOT's own table of the entries in key order, each beside the
        two values it is found by; ``all`` adds the number of the entry it was read from."""
        every = "all" in str(option).lower()
        rule = "*" * _index_table_width(4 if every else 3)
        print()
        print(rule)
        print(f"*    Index of Tree: {_indexed_tree(self._tree)}")
        print(rule)
        columns: tuple[Any, ...] = ("serial", self.major, self.minor)
        print(_index_row((*columns, "entry number") if every else columns))
        print(rule)
        for row in self._printed_rows(every):
            print(_index_row(row))

    def _printed_rows(self, every: bool) -> list[tuple[Any, ...]]:
        """The serial, the entry's two values and - with ``all`` - its entry number, one tuple
        per entry of the index."""
        record = self.record()
        rows = list(
            zip(
                range(len(self.keys)),
                record.majors.tolist(),
                record.minors.tolist(),
                record.entries.tolist(),
                strict=True,
            )
        )
        return rows if every else [row[:3] for row in rows]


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
        part = keys[start : start + count]
        start += count
        if part:
            if previous is not None and previous > min(part):
                Warning(
                    "TChainIndex::TChainIndex", "The indices in files of this chain aren't sorted."
                )
                ordered = False
            previous = max(part)
    if ordered:
        return TChainIndex
    Warning(
        "TTreePlayer::BuildIndex",
        "Creating a TChainIndex unsuccessful - switching to TTreeIndex (much slower)",
    )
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


def _attached(node: Any) -> list[tuple[str, Any]]:
    """The friends ``node`` holds: its own, and - for a ``TChain`` - those of every tree it
    has loaded, which is where ``chain->GetTree()->AddFriend(f)`` puts one.

    A chain's friends live one level down in ROOT too: the chain reads entry by entry
    through its current tree, and the address bound on the chain reaches that tree.
    """
    found = list(getattr(node, "_friends", ()))
    for sub in getattr(node, "_loaded_trees", {}).values():
        found.extend(getattr(sub, "_friends", ()))
    return found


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
        if indexed:
            # ROOT asks a friend's index whether it can be applied to the parent before the
            # friend is added - its ``CheckReshuffling`` - which compiles the index's two
            # names on the parent and says so when it cannot read them.
            friend._index.IsValidFor(self)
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
        queue: list[tuple[str, Any]] = _attached(self)
        while queue:
            alias, friend = queue.pop(0)
            if id(friend) in seen:
                continue
            seen.add(id(friend))
            found.append((alias, friend))
            queue.extend(_attached(friend))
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
        if not index.IsValidFor(self):
            # No key to look the friend up by: ROOT reads it at this tree's own entry, and has
            # nothing to read past the end of the friend.
            if entry < int(friend.GetEntries()):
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

        found = [self._entries_in(backing, friend) for _, friend in indexed]
        rows = (
            np.arange(len(backing))
            if scan
            else np.flatnonzero(np.logical_and.reduce([matched >= 0 for matched in found]))
        )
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

    def _entries_in(self, backing: Any, friend: Any) -> np.ndarray[Any, Any]:
        """The friend's entry for each of this tree's, by its index's two values; -1 where it
        has none.

        A friend whose index names the parent cannot read is read at the parent's own entry,
        which is what ROOT's ``GetEntryNumberFriend`` answers there: in step to the end of the
        friend, and none after it.
        """
        index = friend._index
        if not index.IsValidFor(self):
            places = np.arange(len(backing), dtype=np.int64)
            return np.where(places < int(friend.GetEntries()), places, -1)
        aliases = self._known_aliases()
        names = [aliases.get(name, name) for name in (index.major, index.minor)]
        read = backing.arrays(names, aliases=aliases)
        pairs = zip(_integers(read[names[0]]), _integers(read[names[1]]), strict=True)
        return np.asarray([index.find(major, minor) for major, minor in pairs], dtype=np.int64)

    def _key(self, name: str, entry: int) -> Any:
        """This tree's value of an index's name, for finding the friend's matching entry.

        The name is read as a formula reads it, through whatever ``SetAlias`` gave an
        expression: roottest's ``execMissingParentValue`` aliases the parent's ``run`` as the
        friend's ``run2`` so that the index does apply to it.
        """
        if _is_number(name):
            return float(name)
        aliases = self._known_aliases()
        expression = aliases.get(name, name)  # a name a friend alone has is not this tree's
        column = self._backing().arrays([expression], aliases=aliases)[expression]
        return np.asarray(column).reshape(-1)[entry]

    def GetTreeIndex(self) -> Any:
        """``GetTreeIndex()``: the index built by ``BuildIndex`` or read from file, or ``None``."""
        return self._index

    def SetTreeIndex(self, index: Any) -> None:
        """``SetTreeIndex(index)``: attach a ``TTreeIndex`` or ``TChainIndex`` to this tree."""
        self._index = index

    def BuildIndex(self, major: str, minor: str = "0", *flags: Any) -> int:
        """Index the entries by ``major`` and ``minor``.

        A plain tree answers how many entries it indexed; a chain answers whether an index
        could be built at all - ``1`` - because its index covers ranges of several files
        rather than one run of entries. ROOT 6.40's two further flags choose a wider
        comparison of the key values; the keys here are whole numbers of any width already.
        """
        keys = _index_keys(self, major, minor)
        cls = TTreeIndex
        if self._classname == "TChain":
            cls = _chain_index(self._backing().counts, keys)
        self._index = cls(major, minor, keys, tree=self)
        return 1 if self._classname == "TChain" else len(keys)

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
        """Go through only the entries in ``entries`` from now on; ``None`` for all again.

        A C++ ``nullptr`` arrives here as ``0``, and ROOT reads a null list as no list at
        all - ``tree->SetEntryList(0)`` is how a macro puts a tree back to every entry - so
        the two spellings have to mean the same thing to the reads that follow.
        """
        self._entry_list = None if null_list(entries) else entries

    def GetEntryList(self) -> Any:
        return self._entry_list

    def _listed(self) -> Any:
        """The entries the entry list names, in order, by their numbers in this tree."""
        return self._entry_list._entries()

    def _listed_elements(self) -> list[Any] | None:
        """Which elements of each listed entry the entry list keeps, entry by entry, or
        ``None`` when it keeps whole entries - a plain ``TEntryList`` always does."""
        subentries = getattr(self._entry_list, "_subentries", None)
        if not subentries:
            return None
        return [subentries.get(int(entry)) for entry in self._listed()]

    def _enter_in(self, entries: Any, kept: list[int], elements: Any = None) -> None:
        """Put this tree's entries ``kept`` in the list ``entries``, for ``Draw(">>list")``,
        each with the elements of it a cut kept if it kept some."""
        entries._enter_many(kept, self, elements)


def _integers(values: Any) -> list[int]:
    """One whole number per entry of ``values``.

    A branch of arrays holds an array of numbers per entry, and an index of such a branch is
    an index of its first element - ROOT reads ``BuildIndex("otherNumbers")`` as
    ``BuildIndex("otherNumbers[0]")`` - so that is what an entry contributes to a key.
    """
    array = np.asarray(values)
    if array.ndim > 1 or array.dtype == object:
        return [_first_number(value) for value in array]
    return [int(value) for value in np.broadcast_to(array, (len(array),))]


def _first_number(value: Any) -> int:
    """The first number of one entry's array, or ``0`` where that entry holds none."""
    items = list(value) if hasattr(value, "__len__") else [value]
    return int(items[0]) if len(items) else 0


def _is_a_tree(value: Any) -> bool:
    """Is ``value`` a tree or a chain, the first argument of ROOT's own index constructor?"""
    return hasattr(value, "GetEntries") and hasattr(value, "BuildIndex")


def _index_keys(tree: Any, major: str, minor: str) -> list[tuple[int, int]]:
    """The two values of every entry of ``tree``, which is what an index is built from."""
    if tree is None:
        return []
    read = tree._backing().arrays([major, minor], aliases=tree._known_aliases())
    return list(zip(_integers(read[major]), _integers(read[minor]), strict=False))


def _duplicate_entries(keys: list[tuple[int, int]]) -> list[int]:
    """Which entries carry a key an entry before them already has, in the order ROOT meets
    them.

    ROOT sorts the keys and compares neighbours, so of two entries sharing one key the one
    that sorts second - the later entry of the tree - is the entry it names.
    """
    ordered = sorted((tuple(key), entry) for entry, key in enumerate(keys))
    return [
        entry
        for (key, entry), (before, _) in zip(ordered[1:], ordered, strict=False)
        if key == before
    ]


#: The widths of ROOT's ``TTreeIndex::Print`` table: the serial number, then the major and
#: the minor value, each right-aligned in the field ROOT gives it. Its rule of stars is as
#: long as the table these make and does not grow when a name outgrows its own field.
_INDEX_FIELDS = (8, 16, 16, 16)


def _index_row(values: tuple[Any, ...]) -> str:
    """One line of ROOT's index table, from the serial and the values the line shows."""
    widths = _INDEX_FIELDS[: len(values)]
    return " : ".join(f"{value!s:>{width}}" for value, width in zip(values, widths, strict=True))


def _index_table_width(columns: int) -> int:
    """How long ROOT's rule of stars is, for a table of ``columns`` columns."""
    return sum(_INDEX_FIELDS[:columns]) + 3 * (columns - 1)


def _indexed_tree(tree: Any) -> str:
    """The tree an index was built for, as ROOT's ``Print`` names it: name and title."""
    if tree is None:
        return ""
    return f"{tree.GetName()}/{tree.GetTitle()}"


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def _readable_on(tree: Any, name: str) -> bool:
    """Is ``name`` something a formula on ``tree`` alone can read: a column, a name ``SetAlias``
    gave an expression, or a number written out with nothing else in it?"""
    if _is_number(name):
        return True
    columns = getattr(tree, "_columns", None)
    if columns is not None and name in columns():
        return True
    known = getattr(tree, "_known_aliases", None)
    return known is not None and name in known()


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


class _SizedList(list):  # type: ignore[type-arg]  # a list, and ROOT's std::vector of it
    """A ``std::vector`` as the translated macros see one: a list with ROOT's own methods."""

    def size(self) -> int:
        return len(self)

    def empty(self) -> bool:
        return not self

    def push_back(self, value: Any) -> None:
        self.append(value)

    def at(self, index: int) -> Any:
        return self[index]

    def front(self) -> Any:
        return self[0]

    def back(self) -> Any:
        return self[-1]


class FriendEntry(NamedTuple):
    """One friend's name and the alias it is known by: ROOT's ``std::pair`` of the two."""

    first: str
    second: str


class RFriendInfo:
    """``ROOT::TreeUtils::RFriendInfo``: the friends of a tree, as names, files and entries.

    One entry per friend: ``fFriendNames`` its name and alias, ``fFriendFileNames`` the files
    it is read from, ``fFriendChainSubNames`` the tree's name in each of them - empty for a
    friend that is a tree and not a chain - and ``fNEntriesPerTreePerFriend`` the entries each
    of those trees holds. That is what a distributed ``RDataFrame`` sends instead of a chain,
    and what :func:`make_friends` builds the chains back from.
    """

    def __init__(self) -> None:
        self.fFriendNames: _SizedList = _SizedList()
        self.fFriendFileNames: _SizedList = _SizedList()
        self.fFriendChainSubNames: _SizedList = _SizedList()
        self.fNEntriesPerTreePerFriend: _SizedList = _SizedList()

    def AddFriend(
        self,
        treeName: Any,
        fileNameGlobs: Any = "",
        alias: Any = "",
        nEntries: Any = None,
        indexInfo: Any = None,
    ) -> None:
        """``AddFriend``: one friend, or a list of them, as ROOT's three overloads take them.

        Given a name and a file - or a list of files - one friend is added with those files.
        Given a list of ``(tree, file)`` pairs, ROOT adds one friend holding every pair: the
        tree's name in each file is kept, so the chain it makes reads every file's own tree.
        The two forms take their arguments in different places - the pairs form's second is
        the alias and its third the entries - which is what :func:`_the_arguments` sorts out.
        """
        del indexInfo
        pairs, known, where = _the_arguments(treeName, fileNameGlobs, alias, nEntries)
        if not pairs:
            return
        self.fFriendNames.append(FriendEntry(pairs[0][0], where))
        self.fFriendFileNames.append(_SizedList(path for _, path in pairs))
        self.fFriendChainSubNames.append(_SizedList(name for name, _ in pairs))
        self.fNEntriesPerTreePerFriend.append(_SizedList(_entries_of(known, len(pairs))))

    def __bool__(self) -> bool:
        return bool(self.fFriendNames)


def _the_arguments(
    treeName: Any, second: Any, third: Any, fourth: Any
) -> tuple[list[tuple[str, str]], Any, str]:
    """One ``AddFriend`` call's pairs, its entries and its alias, whichever form it came in.

    A name and its files, then the alias, then the entries; or a list of trees and files, then
    the alias, then the entries. What tells them apart is the first argument: a name is text.
    """
    pairs = _as_pairs(treeName)
    if pairs is None:
        files = _files_of(second)
        return (
            [(str(treeName), path) for path in files],
            fourth,
            str(third) if third is not None else "",
        )
    entries = None if isinstance(third, str) or third is None else third
    return pairs, entries, str(second)


def _as_pairs(given: Any) -> list[tuple[str, str]] | None:
    """The ``(tree, file)`` pairs of ``AddFriend``'s other form, or ``None`` for a bare name.

    A name comes in as text - ROOT's ``std::string`` is no Python ``str`` - and the pairs as
    anything that unpacks into two of them.
    """
    if isinstance(given, str):
        return None
    try:
        return [(str(name), str(path)) for name, path in given]
    except (TypeError, ValueError):
        return None


def _files_of(globs: Any) -> list[str]:
    """The files an ``AddFriend`` argument names: one, or a list of them.

    One file comes in as text - ROOT's ``std::string`` is no Python ``str``, and reading it
    as a list would name a file per letter - and several as a ``std::vector`` of them.
    """
    if isinstance(globs, str) or hasattr(globs, "c_str"):
        return [str(globs)]
    return [str(path) for path in globs]


def _entries_of(nEntries: Any, count: int) -> list[int]:
    """The entries told of each file, or ROOT's "not known" for each of them."""
    from .tree import TTree

    if nEntries is None:
        return [TTree.kMaxEntries] * count
    if isinstance(nEntries, int):
        return [int(nEntries)] * count
    found = [int(each) for each in nEntries]
    return found if len(found) == count else [TTree.kMaxEntries] * count


class TreeUtils:
    """``ROOT::TreeUtils``: the namespace a friend's description is made in.

    ``ROOT::TreeUtils::RFriendInfo`` is what a tree's friends are described with; the
    functions that read and rebuild them are ``ROOT::Internal::TreeUtils``'s.
    """

    RFriendInfo = RFriendInfo


def get_friend_info(tree: Any, retrieveEntries: Any = False) -> RFriendInfo:
    """``ROOT::Internal::TreeUtils::GetFriendInfo``: what a tree's friends are made of.

    A friend that is a chain gives every file it holds and the tree's name in each; one that
    is a tree gives its file, and no tree name, as ROOT's own does. The entries are read only
    when asked for: a chain told of a friend's entries opens its files to count them, which a
    program sending the description elsewhere has no wish to do.
    """
    from .chain import TChain

    info = RFriendInfo()
    for alias, friend in getattr(tree, "_friends", []):
        if isinstance(friend, TChain):
            files = [str(element.GetTitle()) for element in friend.GetListOfFiles()]
            subnames = [str(element.GetName()) for element in friend.GetListOfFiles()]
        else:
            files, subnames = [str(_file_of(friend))], []
        counts = _counts_of(friend, files, retrieveEntries)
        info.fFriendNames.append(FriendEntry(str(friend.GetName()), str(alias)))
        info.fFriendFileNames.append(_SizedList(files))
        info.fFriendChainSubNames.append(_SizedList(subnames))
        info.fNEntriesPerTreePerFriend.append(_SizedList(counts))
    return info


def _counts_of(friend: Any, files: list[str], retrieveEntries: Any) -> list[int]:
    """The entries of each tree of a friend, read only when they were asked for.

    A chain counts its files only as it opens them, so asking it for its entries opens them
    all - which the description a program sends elsewhere has no wish to do.
    """
    if not retrieveEntries:
        return [_kMaxEntries()] * max(len(files), 1)
    from .chain import TChain

    if isinstance(friend, TChain) and files:
        friend._report_through(len(files) - 1)
        return [int(element.GetEntries()) for element in friend.GetListOfFiles()]
    return [int(friend.GetEntries())]


def _kMaxEntries() -> int:
    """``TTree::kMaxEntries``: the count a chain answers while nothing has told it one."""
    from .tree import TTree

    return int(TTree.kMaxEntries)


def _file_of(tree: Any) -> Any:
    """The file a friend read from one is in, by the name the file was opened under."""
    current = tree.GetCurrentFile()
    return "" if current is None else current.GetName()


def make_friends(info: RFriendInfo) -> _SizedList:
    """``ROOT::Internal::TreeUtils::MakeFriends``: one chain for each friend of ``info``.

    A friend told of several files becomes the chain that reads them, each file's tree named
    as the file named it, and the entries the description carried - ``TTree::kMaxEntries``
    where it carried none, which a chain answers until its files are opened.
    """
    from .chain import TChain

    friends = _SizedList()
    for names, files, subnames, counts in zip(
        info.fFriendNames,
        info.fFriendFileNames,
        info.fFriendChainSubNames,
        info.fNEntriesPerTreePerFriend,
        strict=True,
    ):
        made = TChain(names.first)
        made.SetTitle(names.second)
        for index, path in enumerate(files):
            tree = subnames[index] if index < len(subnames) else names.first
            count = counts[index] if index < len(counts) else _kMaxEntries()
            made.Add(f"{path}?#{tree}", count)
        friends.append(made)
    return friends
