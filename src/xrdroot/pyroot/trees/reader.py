"""``TTreeReader``, ``TTreeReaderValue`` and ``TTreeReaderArray``: a tree walked entry by entry.

    >>> reader = TTreeReader("ntuple", f)                          # doctest: +SKIP
    >>> px = TTreeReaderValue['float'](reader, "px")               # doctest: +SKIP
    >>> while reader.Next():                                       # doctest: +SKIP
    ...     h.Fill(px.__deref__())          # *px in C++; px.Get()[0] as PyROOT has it

A numeric value's ``Get()`` is a bound pointer into its branch buffer, so
``px.Get()[0]`` reads or writes that value. A branch of a class C++ declared
reads as an object of that class made from the entry - ROOT's reader hands a
macro the object the branch holds - so ``r->ToString()``, which the translation
writes as ``r.ToString()``, is the class's own method; ``__deref__()`` - C++'s
``*px`` - is the number or that object. An array reads as a sequence:
``len``, ``[i]``, iteration, ``GetSize()``. Each is read from the tree's own
block of entries, so a loop over a reader costs what a loop of ``GetEntry`` does.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator, Mapping
from typing import Any

import numpy as np

from ...pycxx.runtime.objects import NullPointer
from ..core.declared import made_from
from ..core.files import items_dressed
from ..core.genvector import four_vector
from ..core.objects import _NullPointer
from ._base import _TObjectLike
from .addresses import Value
from .core import python_value
from .layout import element_class
from .readerbuffer import ReaderBuffer, buffer_for
from .rebuild import rebuilt

__all__ = ["TTreeReader", "TTreeReaderValue", "TTreeReaderArray"]

#: ``TTreeReader::EEntryStatus``: what a reader says of the entry it was last asked for, in
#: ROOT's own order - which a macro reads as ``TTreeReader::kEntryValid`` and its kin.
(ENTRY_VALID, ENTRY_NOT_LOADED, ENTRY_NO_TREE, ENTRY_NOT_FOUND, ENTRY_CHAIN_SETUP_ERROR,
 ENTRY_CHAIN_FILE_ERROR, ENTRY_DICTIONARY_ERROR, ENTRY_BEYOND_END, ENTRY_BAD_READER,
 ENTRY_INDEXED_FRIEND_NO_MATCH, ENTRY_MISSING_BRANCH_WHEN_SWITCHING_TREE,
 ENTRY_UNKNOWN_ERROR) = range(12)


#: ROOT's methods of a ``std::string`` that answer its characters, which Python's ``str`` has not.
_TEXT_METHODS = frozenset({"c_str", "data"})


def _unqualified(leaf: Any) -> str:
    """A leaf's name without the branch it is under: ``fPx`` for ``C1.fPx``."""
    return str(leaf.column).rsplit(".", 1)[-1]


def _leaf_names(title: str) -> list[str]:
    """The leaves a branch title names: ``x`` and ``z`` of ``x[3]/D:z[2]/F``."""
    inside = title.split("/")[0]
    return [part.split("[")[0].split(".")[-1] for part in inside.split(":") if part]


def _spellings(leaf: Any) -> set[str]:
    """The names a leaf answers to, as a reader may name it.

    ROOT names a leaf of a branch after the leaf list the branch was given - ``x`` of
    ``Branch("one", &x, "x[3]/D")`` - and this tree names the slot after its branch, keeping
    the list's name in the leaf's title; asking for ``one.x`` has to find it by that title.
    """
    branch = str(leaf.branch).rstrip(".")
    named = {str(leaf.column), str(leaf.name), f"{branch}.{leaf.name}"}
    for inside in _leaf_names(str(leaf.title)):
        named.update((inside, f"{branch}.{inside}"))
    return named


def _container_of(spelled: Any, value: Any) -> Any:
    """The standard container ``spelled`` names - a class this kit makes, or a C++ name -
    made to hold the value a branch read, or ``None`` when the name is no container.

    A branch of a container reads back as the plainest thing that holds its items: a
    ``dict`` for a map written whole, a ``list`` of its rows for a container of pairs,
    a ``dict`` of each member's rows for one written split. What a ``TTreeReaderValue``
    was declared to hold is the container itself, so the rows are zipped back into the
    items they were - the very container a macro's is, which is what a comparison
    against the one in memory compares.
    """
    from ...cppstd.containers import class_for, is_container_class

    name = spelled if isinstance(spelled, str) else str(getattr(spelled, "__cpp_name__", ""))
    found = class_for(name) if name else None
    if found is None or not is_container_class(name):
        return None  # a class a reader names, or a name no one declared: no container's
    if isinstance(value, list):
        return items_dressed(name, found(value))
    if hasattr(type(value), "__cpp_name__"):
        # A container the branch dressed the value as - a vector the leaf said it was -
        # which the declared type may name another: rebuilt from its items either way.
        return items_dressed(name, found(value))
    made = _mapped_of(found, value)
    return None if made is None else items_dressed(name, made)


def _mapped_of(found: Any, value: Mapping[str, Any]) -> Any:
    """A container made to hold a mapping's rows: a split branch's members zipped into the
    items they were, or a map written whole, its pairs as they read.

    A split container's rows are told from any other mapping of arrays by their keys being
    the two members the container's items are rows of - a class's own members read as a
    row are another dict of arrays, and a map of containers a third, and neither is a
    container's items waiting to be zipped.
    """
    rows_of = list(value.values())
    if not rows_of or not all(isinstance(one, np.ndarray) for one in rows_of):
        return found(value.items())
    names = _row_names(found)
    if names is None or list(value) != list(names):
        return None
    return _zipped_rows(found, names, rows_of)


def _zipped_rows(found: Any, names: tuple[str, str], rows_of: list[Any]) -> Any:
    """The items of a split container, zipped back from its members' rows - which the rows
    only are when every member's is as long as the others'."""
    if len({len(one) for one in rows_of}) != 1:
        return None
    element = getattr(found, "element", None)
    if str(names[0]).startswith("_"):
        assert element is not None, found  # the complex its rows are the parts of
        return found([element(*one) for one in zip(*rows_of, strict=True)])
    return found(list(zip(*rows_of, strict=True)))


def _row_names(found: Any) -> tuple[str, str] | None:
    """The two members the items of ``found`` are rows of, if its items are rows of two.

    A map's items are pairs of its key and value; a sequence of complexes holds the two
    numbers its streamer writes one as; a sequence of pairs, the pair's own two.
    """
    if getattr(found, "kinds", None) is not None:
        return ("first", "second")
    element = getattr(found, "element", None)
    spelled = str(getattr(element, "__cpp_name__", ""))
    if spelled.startswith("complex<"):
        return ("_real", "_imag")
    if spelled.startswith("pair<"):
        return ("first", "second")
    return None


def _of_a_branch(where: Any, name: str) -> Any:
    """The leaf a dotted name leads to by its branch, walked back over its dots, or none.

    ``TTreeReaderValueBase::SearchBranchWithCompositeName`` splits the name at its last dot
    and asks the tree for the branch, then the branch for the leaf; while no branch has that
    name it takes one more part into the leaf's name and asks again - which is how ``v.a``
    of a leaf list and ``w.v.a`` of a split class are both found. That split comes before the
    whole name is tried as a branch path: a tree with branch ``v`` holding leaf ``a`` beside
    a split ``w`` whose member is also ``v.a`` reads the leaf of ``v``, as ROOT does. A name
    that is not a splittable branch path - ``i.x`` under a split object - is later tried as
    a branch, whose leaf it names.
    """
    head, dot, tail = name.rpartition(".")
    while dot:
        found = _leaf_of_branch(where, head, tail)
        if found is not None:
            return found
        head, dot, piece = head.rpartition(".")
        tail = f"{piece}.{tail}"
    own = where._branch_at(name)
    if own is not None and own.leaves:
        piece = name.rpartition(".")[2]
        found = next((one for one in own.leaves if piece in _spellings(one)), None)
        return found if found is not None else own.leaves[0]
    return None


def _leaf_of_branch(where: Any, branch: str, leaf: str) -> Any:
    """The leaf ``branch`` holds under the name ``leaf`` - the leaf list's own name for it,
    or its column's - or ``None``.

    The branch is looked up by the whole path it is reached by, as the tree looks one up:
    ``x`` is the branch at the top of the tree even where a split object holds a leaf ``x``
    of a branch whose short name is ``x`` too, which is what a macro reading ``x.x`` means.
    """
    found = where._branch_at(branch)
    if found is None:
        return None
    for one in found.leaves:
        if leaf in _spellings(one):
            return one
    return None


def _ambiguous(name: str) -> None:
    """ROOT's ``AddReader`` warning: one name, several branches, and the first one read."""
    print(f"Warning in <AddReader>: Ignored branch {name} because a branch with the same name "
          f"already exists. TTreeReader requires an unique name for the branches. You may "
          f"need to put a dot at the end of the name of top-level branches.", file=sys.stderr)


def _friends_of(tree: Any) -> list[Any]:
    """The trees read beside ``tree``, transitively and once each: a reader's other sources."""
    return [friend for _, friend in getattr(tree, "_all_friends", list)()]


def _is_entry_list(value: Any) -> bool:
    """Is ``value`` a ``TEntryList`` - the second argument of ROOT's ``(tree, entryList)``?

    ROOT has a constructor taking only a tree and the list to walk, and one taking a name, the
    directory it is read in and the list; a reader built from the translated C++ names neither,
    so what says which is the second argument's shape.
    """
    return hasattr(value, "GetEntry") and hasattr(value, "GetN")


def _tree_of(tree: Any, where: Any) -> Any:
    """The tree a reader walks: a tree, or a tree's name and the file or directory it is in."""
    if not isinstance(tree, str):
        return _tree_object(tree)
    return _tree_named(tree, where)


def _tree_object(tree: Any) -> Any:
    """A tree given as an object: a typed null pointer is no tree, anything else wraps."""
    from . import wrap

    if isinstance(tree, (NullPointer, _NullPointer)):
        return None
    return tree if hasattr(tree, "_batch") else wrap(tree)


def _tree_named(tree: str, where: Any) -> Any:
    """A tree looked up by name; one that is not there is ROOT's error and no tree.

    A name given no directory is looked for in ``gDirectory``, as ROOT's ``TTreeReader(keyname)``
    looks for it; the reader then says ``kEntryNoTree`` of every entry rather than refusing.
    """
    from . import wrap

    if where is None:
        from ..core.directories import gDirectory

        where = gDirectory
    if isinstance(where, str):
        from ...file import open_root

        where = open_root(where)
    found = where.Get(tree) if hasattr(where, "Get") else where[tree]
    if found is None:
        from ..core.messages import message

        message("Error", "TTreeReader::TTreeReader()",
                f"No TTree called {tree} was found in the selected TDirectory.")
        return None
    return found if hasattr(found, "_batch") else wrap(found)


class _ReaderIterator:
    """``TTreeReader::Iterator_t``: the entry numbers a reader walks, as ``begin``/``end`` give
    them - ``-1`` past the end, which is how ROOT marks an iterator that is spent."""

    def __init__(self, reader: TTreeReader, entry: int) -> None:
        self._reader = reader
        self._entry = int(entry)

    def _valid(self) -> bool:
        return self._entry >= 0

    def _spent_by(self, other: object) -> bool:
        """Is ``other`` a spent iterator of a tree with no entries, whose ``begin`` ROOT treats
        as the past-the-end one (#16249)?"""
        if not isinstance(other, _ReaderIterator) or other._valid() or self._entry != 0:
            return False
        tree = self._reader.GetTree()
        return tree is not None and int(tree.GetEntries()) == 0

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _ReaderIterator):
            return NotImplemented
        if not self._valid() and not other._valid():
            return True
        if self._spent_by(other) or other._spent_by(self):
            return True
        return self._entry == other._entry

    def __ne__(self, other: object) -> bool:
        same = self.__eq__(other)
        return same if same is NotImplemented else not same

    def __sub__(self, other: Any) -> Any:
        """``i - j`` of two iterators is their distance; ``i - n`` an iterator ``n`` back."""
        if isinstance(other, _ReaderIterator):
            return self._entry - other._entry
        return _ReaderIterator(self._reader, self._entry - int(other))

    def __add__(self, delta: int) -> _ReaderIterator:
        return _ReaderIterator(self._reader, self._entry + int(delta))._checked()

    def __iadd__(self, delta: int) -> _ReaderIterator:
        # ``it += n`` answers a new iterator, as C++'s copy would: a name another name also
        # holds must not be moved under it.
        return self.__add__(delta)

    def _checked(self) -> _ReaderIterator:
        """An entry the reader cannot go to makes the iterator a spent one, as C++'s ``++``
        reaching the last entry does - and the reader is left at the entry it was at, because
        C++'s ``operator+`` only moves the iterator."""
        if self._valid() and not self._readable(self._entry):
            self._entry = -1
        return self

    def _readable(self, entry: int) -> bool:
        tree = self._reader.GetTree()
        return tree is not None and 0 <= entry < self._reader.GetEntries()

    def _deref(self) -> int:
        return self._entry


def _arguments(tree: Any, where: Any, entrylist: Any) -> tuple[Any, Any, Any]:
    """Which of the arguments a reader was built with is which.

    ROOT's readers take ``(tree, entryList)``, ``(keyname, entryList)``, ``(tree, entryList,
    warnAboutLongerFriends)`` and ``(keyname, directory, entryList)``; the translated C++ passes
    them position by position, so a list found in the directory's place is the entry list, and a
    boolean in the list's place the warning switch.
    """
    if entrylist is None and _is_entry_list(where):
        return tree, None, where
    if isinstance(entrylist, bool):  # (tree, entryList, warnAboutLongerFriends)
        return tree, None, where if _is_entry_list(where) else None
    return tree, where, entrylist


class TTreeReader(_TObjectLike):
    """``TTreeReader``: see the module's docstring."""

    _classname = "TTreeReader"

    kEntryValid = ENTRY_VALID
    kEntryNotLoaded = ENTRY_NOT_LOADED
    kEntryNoTree = ENTRY_NO_TREE
    kEntryNotFound = ENTRY_NOT_FOUND
    kEntryChainSetupError = ENTRY_CHAIN_SETUP_ERROR
    kEntryChainFileError = ENTRY_CHAIN_FILE_ERROR
    kEntryDictionaryError = ENTRY_DICTIONARY_ERROR
    kEntryBeyondEnd = ENTRY_BEYOND_END
    kEntryBadReader = ENTRY_BAD_READER
    kIndexedFriendNoMatch = ENTRY_INDEXED_FRIEND_NO_MATCH
    kMissingBranchWhenSwitchingTree = ENTRY_MISSING_BRANCH_WHEN_SWITCHING_TREE
    kEntryMissingBranchWhenSwitchingTree = ENTRY_MISSING_BRANCH_WHEN_SWITCHING_TREE
    kEntryUnknownError = ENTRY_UNKNOWN_ERROR

    def __init__(self, tree: Any = None, where: Any = None, entrylist: Any = None) -> None:
        super().__init__()
        tree, where, entrylist = _arguments(tree, where, entrylist)
        self._tree = None if tree is None else _tree_of(tree, where)
        self._entry = -1
        self._begin, self._end = 0, -1
        self._list = entrylist
        #: ``fEntryStatus``: what the reader answers of the entry it was last asked for.
        self._status = ENTRY_NOT_LOADED if self._tree is not None else ENTRY_NO_TREE
        #: The values and arrays built on this reader: the branches, and so the friends, it
        #: reads - which ROOT's ``SetProxies`` finds when it sets an entry.
        self._reads: list[_Read] = []
        #: Whether every value has found its branch, after which setting an entry asks them
        #: nothing: ROOT's ``SetProxies`` finds a branch once and hands out its address on
        #: every entry after, and a loop over a reader asks this ten million times.
        self._settled = False
        #: Whether ``SetProxies`` has run at all: ROOT's ``SetEntryBase`` sets the proxies of
        #: a reader that has a tree before it reads, so a value asks for its branch only
        #: once an entry is set, and before that its setup is ``kSetupNotSetup``.
        self._proxies_set = False
        #: The tree and the file the proxies were last told of, as ``fLastTree`` is ROOT's:
        #: either the tree itself for one that keeps its file, or the ``(tree, file)`` a chain
        #: moves between.
        self._notified: Any = None
        #: Whether the tree can move between files, which only a chain does: a walk over one
        #: tree asks its file's name never, and a chain asks it when it moves.
        self._chain_like = False
        #: The friends the values read, gathered once per walk of the values: ``_check_friends``
        #: asks it of every entry, and it is a property of the values, not of the entry.
        self._friends: list[Any] | None = None
        self._friends_for: Any = None
        self._friends_reads = -1
        #: Whether the gathered list is the answer for as long as no value joins: what
        #: ``_check_friends`` asks at every entry of a walk, answered with one test.
        self._friends_known = False
        #: The tree's own entry count, when a walk needs nothing per entry but the number:
        #: no entry list to place it in, no range end, no friend and no proxy to notify, the
        #: reader having been at this tree at the entry before. ``Next`` then walks with two
        #: attribute stores and a call, where ``SetEntry`` asks five questions an entry.
        self._walk: Any = None

        self._chain_like = self._tree is not None and hasattr(self._tree, "_home")

    def __iter__(self) -> Iterator[int]:
        while self.Next():
            yield self._entry

    def begin(self) -> _ReaderIterator:
        """``TTreeReader::begin``: iterator at the first entry of the reader's range."""
        return _ReaderIterator(self, self._begin)

    def end(self) -> _ReaderIterator:
        """``TTreeReader::end``: the past-the-end iterator, ``-1`` as ROOT marks it.

        ROOT answers ``Iterator_t(*this, -1)`` whatever the tree holds, and its ``operator==``
        is what tells a spent iterator of an empty tree from the ``begin`` of one.
        """
        return _ReaderIterator(self, -1)

    def _stop(self) -> int:
        """The entry the reader's range ends at, for the batched reads that fill a loop: the
        tree's own end, or the ``SetEntriesRange`` end when it is sooner."""
        total = self.GetEntries()
        return total if self._end < 0 else min(self._end, total)

    def Next(self) -> bool:
        """Move to the next entry; whether there was one."""
        walk = self._walk
        if walk is not None:
            entry = self._entry + 1
            self._entry = entry
            if entry < walk[1]():
                walk[0]._read_entry = entry
                self._status = ENTRY_VALID
                return True
            # Past the last entry, or the tree grew shorter: the whole of the question is
            # asked again, which is what says whether the walk is over and why.
            self._status = self._set_entry()
            return self._status == ENTRY_VALID
        return self.SetEntry(self._entry + 1) == ENTRY_VALID

    def SetEntry(self, entry: int) -> int:
        """Make ``entry`` the current one; ``0``, ``kEntryValid``, if it is there.

        A friend read beside the tree is set to the same entry, or to the one its index
        matches, and one too short to hold it is ROOT's ``runtime_error`` here rather than
        a wrong value at the read that would have asked for it. The entry is remembered
        whatever the answer, as ROOT's is: a loop past the end walks the numbers on.
        """
        self._entry = int(entry)
        self._status = self._set_entry()
        return self._status

    def _set_entry(self) -> int:
        """``SetEntryBase``: the status of the entry just given, and the read it sets up."""
        tree = self._tree
        if tree is None:
            return ENTRY_NO_TREE
        entry = self._entry
        self._proxies_set = True  # ROOT's SetProxies, which finds every branch the first time
        if self._end >= 0 and entry >= self._end:
            return ENTRY_BEYOND_END
        self._resolve_reads()
        listed = self._list
        if not 0 <= entry < (tree.GetEntries() if listed is None else listed.GetN()):
            self._warn_longer_friends()
            return ENTRY_BEYOND_END
        number = self._walked_entry()
        if number < 0:  # an index no sub-list of the chain holds: no such entry
            return ENTRY_NOT_FOUND
        tree._read_entry = int(number)
        if not self._notify():
            return ENTRY_MISSING_BRANCH_WHEN_SWITCHING_TREE
        self._check_friends(entry)
        self._walk = self._settled_walk()
        return ENTRY_VALID

    def _settled_walk(self) -> Any:
        """The tree's entry count, when every entry of the walk after this one is the same
        question: the tree of this entry is the tree of the next, no entry list places it,
        no range ends it and no friend is checked."""
        if (self._settled and self._list is None and self._end < 0
                and self._notified is self._tree and not self._friends_held()):  # fmt: skip
            return self._tree, self._tree.GetEntries
        return None

    def _read_file(self) -> str:
        """The file of the chain the reader is at, named as the chain's file list names it.

        ROOT's ``TBranchProxy`` says ``GetCurrentFile()->GetName()``, and a chain loads the
        file of the entry it read, which this reader has just set.
        """
        tree = self._tree
        if tree is None or not hasattr(tree, "_home") or not tree._files:
            return ""
        number, _local = tree._home(int(tree._read_entry))
        return str(tree._files[number][0])

    def _notify(self) -> bool:
        """``SetEntryBase``'s notify of the proxies: ``False`` when one cannot be set up.

        A chain's files need not hold the same branches - ROOT-10019's disappearing branch -
        and ROOT's chain loads a tree a file at a time, so each proxy is asked whether the
        tree of this entry has its branch: one that has not is that proxy's error, and the
        entry is no entry the reader can walk. ROOT answers
        ``kEntryMissingBranchWhenSwitchingTree`` and says so once for all the proxies.
        """
        tree = self._tree
        if tree is None:
            return True
        if not self._chain_like:
            # One tree reads the file it was opened from at every entry, so its file's name is
            # asked of it once - when its proxies are notified - and never again until
            # ``SetTree`` forgets them. Asking it is a ``hasattr`` and a lookup of the chain's
            # file list for each of ten million entries, to answer what cannot have changed.
            if self._notified is tree:
                return True
            self._notified = tree
            return self._found_in(tree, "")
        here = tree.GetTree() if hasattr(tree, "_home") else tree
        where = self._read_file()
        if self._notified is not None and self._notified[0] is here and self._notified[1] == where:
            # The tree of this entry is the tree of the one before, in the same file: no proxy
            # of ROOT's is asked again either, because ``TBranchProxy::Notify`` answers at once
            # when the tree it is handed is ``fLastTree``. Asking is a search of every leaf of
            # the tree for every reader - 2 M leaves searched and 1 M name sets built for one
            # million entries of one reader - and the answer can only change when the tree or
            # the file does, which a chain does as it walks its files.
            return True
        self._notified = (here, where)
        return self._found_in(here, where)

    def _found_in(self, here: Any, where: str) -> bool:
        """Whether every value's branch is in this tree, as ``TBranchProxy::Setup`` asks."""
        missing = [read for read in self._reads if read._absent_from(here, where)]
        if not missing:
            return True
        from ..core.messages import message

        message("Error", "TTreeReader::SetEntryBase()",
                "There was an error while notifying the proxies.")
        return False

    def _walked_entry(self) -> int:
        """The entry of the tree (or of the chain) that index ``self._entry`` of the list is.

        A list of a chain holds a sub-list per file, each numbering the entries of its own
        tree, so the chain's own numbering - what ``SetEntry`` takes - is where its file
        begins plus the sub-list's entry; a list of one tree, or of a chain written whole,
        already numbers the entries the tree has.
        """
        if self._list is None:
            return self._entry
        if not hasattr(self._tree, "_sub_lists") or not self._of_the_files():
            return int(self._list.GetEntry(self._entry))
        return self._chain_entry()

    def _of_the_files(self) -> bool:
        """Does the entry list number its entries in the trees of the chain's files, so that
        they have to be placed in the chain's own numbering? A list of one file's tree does,
        as does the list of a chain; a list of the chain's own entries - what
        ``TEntryList::Enter`` of a chain writes - is already in the chain's numbering."""
        if getattr(self._list, "_lists", None) is not None:
            return True
        return bool(str(self._list.GetFileName()))

    def _chain_entry(self) -> int:
        """``self._entry`` of a chain's sub-listed entry list, in the chain's own numbering."""
        tree = self._tree
        assert tree is not None  # a reader walks a tree's entries, which is why it is asked
        starts = tree._backing().starts()
        seen = 0
        for start, sub in zip(starts, tree._sub_lists(self._list), strict=False):
            if sub is None:
                continue
            if self._entry < seen + sub.GetN():
                return int(start + sub._runs.at(self._entry - seen))
            seen += sub.GetN()
        return -1

    def _resolve_reads(self) -> None:
        """Find each value's branch, as ROOT's ``SetProxies`` does as an entry is set.

        A name the tree does not hold is left to the read that asks for it, which raises
        the refusal it always did: what an entry needs to know is only which friends are
        read from, and where.
        """
        if self._settled:
            return  # every value found its branch at an earlier entry, so this asks nothing
        settled = True
        for value in self._reads:
            try:
                value._attach(at_entry=True)
            except KeyError:
                settled = False  # left to the read that asks for it, which may yet answer
                continue
            settled = settled and value._resolved
        self._settled = settled

    def _friends_read(self) -> list[Any]:
        """The friends this reader's values read, once each, in the order they were found."""
        found: dict[int, Any] = {}
        for value in self._reads:
            holder = value._holder if value._resolved else None
            if holder is not None and holder is not self._tree:
                found.setdefault(id(holder), holder)
        return list(found.values())

    def _friends_held(self) -> list[Any]:
        """The friends this reader's values read, gathered once for the values there are.

        A friend is a tree a value's leaf was found in, which is settled with the leaf - once
        per value, before any entry of a walk - so the list is gathered when a value joins a
        reader whose values have all found their branches, and handed back for every entry
        after: ``_check_friends`` asks it of each of ten million entries.
        """
        if self._friends_known and self._friends_reads == len(self._reads):
            return self._friends  # type: ignore[return-value]
        self._friends = self._friends_read()
        self._friends_for, self._friends_reads = self._tree, len(self._reads)
        self._friends_known = self._settled and self._friends_for is self._tree
        return self._friends

    def _check_friends(self, entry: int) -> None:
        """``entry`` held by every friend read beside the tree, as ROOT's reader insists."""
        for friend in self._friends_held():
            if friend._index is not None:  # an indexed friend answers for fewer entries
                continue
            if int(friend.GetEntries()) <= entry:
                raise RuntimeError(
                    f"Cannot read entry {entry} from friend tree '{friend.GetName()}'. The "
                    f"friend tree has less entries than the main tree. Make sure all trees "
                    f"of the dataset have the same number of entries."
                )

    def _warn_longer_friends(self) -> None:
        """ROOT's ``WarnIfFriendsHaveMoreEntries``: what an entry beyond the end leaves unread."""
        if self._tree is None or (self._end >= 0 and self._entry == self._end):
            return  # the range the reader was given ends here, which is no surprise
        from ..core.messages import message

        main = str(self._tree.GetName())
        for friend in self._friends_held():
            if friend._index is not None or self._entry >= int(friend.GetEntries()):
                continue
            message("Warning", "SetEntryBase()",
                    f"Last entry available from main tree '{main}' was {self._entry - 1} but "
                    f"friend tree '{friend.GetName()}' has more entries beyond the end of "
                    f"the main tree.")  # fmt: skip

    def SetLocalEntry(self, entry: int) -> int:
        """``SetLocalEntry``: make entry ``entry`` of the file being read the current one - the
        number a selector's ``Process`` is told."""
        return self.SetEntry(int(entry) if self._tree is None else self._tree._in_chain(int(entry)))

    def SetEntriesRange(self, begin: int, end: int = -1) -> int:
        """Walk only entries ``begin`` up to ``end``, ``-1`` meaning to the last.

        A begin that is no entry of the tree is ROOT's error, and the reader keeps the range
        it had; an end at or before the begin means no end at all, so the rest of the tree is
        walked, as ``SetEntriesRange(18, 18)`` walks from 18 to the last entry.
        """
        if begin >= self.GetEntries():
            from ..core.messages import message

            message("Error", "TTreeReader::SetEntriesRange()",
                    f"The given begin entry ({begin}) is greater than the total number of "
                    f"entries of the tree ({self.GetEntries()})")
            return ENTRY_NOT_FOUND
        self._begin, self._end = int(begin), int(end)
        if self._end <= self._begin:
            self._end = -1
        self._entry = self._begin - 1
        self._walk = None  # the range is the walk's, and it just changed
        self._status = ENTRY_VALID
        return ENTRY_VALID

    def GetEntriesRange(self) -> Any:
        """``GetEntriesRange``: the range the reader walks, as ROOT's ``std::pair`` is."""
        from ...cppstd.containers import class_for

        made = class_for("pair<Long64_t,Long64_t>")
        assert made is not None  # the pair of two integers is a container this kit keeps
        return made(self._begin, self._end)

    def Restart(self) -> None:
        self._entry = self._begin - 1
        self._status = ENTRY_NOT_LOADED

    def GetCurrentEntry(self) -> int:
        return self._entry

    def GetEntryStatus(self) -> int:
        """``GetEntryStatus``: what ``Next`` or ``SetEntry`` last answered."""
        return self._status

    def GetEntries(self, force: bool = False) -> int:
        if self._tree is None:
            return 0
        return int(self._tree.GetEntries() if self._list is None else self._list.GetN())

    def GetEntryList(self) -> Any:
        """``GetEntryList``: the list the reader walks, or ``None``."""
        return self._list

    def GetTree(self) -> Any:
        return self._tree

    def SetTree(self, tree: Any, where: Any = None, entrylist: Any = None) -> None:
        tree, where, entrylist = _arguments(tree, where, entrylist)
        self._tree = None if tree is None else _tree_of(tree, where)  # a worker's, at first
        self._settled = False
        self._proxies_set = False  # ROOT's SetTree forgets the proxies of the tree it had
        self._notified = None  # ... and notifies them of the tree it has now
        self._chain_like = self._tree is not None and hasattr(self._tree, "_home")
        self._friends_for = None
        self._friends_known = False
        self._walk = None
        self._list = entrylist
        self._entry = self._begin - 1
        self._status = ENTRY_NOT_LOADED if self._tree is not None else ENTRY_NO_TREE
        for read in self._reads:
            read._reset_for_tree(self._tree is not None)

    def IsChain(self) -> bool:
        return self._tree is not None and self._tree.ClassName() == "TChain"

    def IsInvalid(self) -> bool:
        """``IsInvalid``: whether the reader has no tree to read at all."""
        return self._tree is None


def _unflattened(row: Mapping[str, Any], branch: str = "") -> dict[str, Any]:
    """The members of an object a file split, as the class nests them: by their own names.

    A split branch names each member's after itself - ``b1.time`` under ``b1.`` - those of a
    member of a class after that member, ``in.a``, with no level of their own for it, and an
    array's with its dimensions, ``m_a[3]``.
    """
    own = branch.rstrip(".") + "."
    made: dict[str, Any] = {}
    for key, value in row.items():
        *path, name = key.removeprefix(own).partition("[")[0].split(".")
        holder = made
        for step in path:
            holder = holder.setdefault(step, {})
        holder[name] = _unflattened(value) if isinstance(value, Mapping) else value
    return made


def _branch_of(leaf: Any) -> str:
    """The name of the branch a leaf is in, as ``GetBranchName`` answers it."""
    return str(leaf.branch).rstrip(".")


def _settled_read(
    reader: Any, bounded: Any, column: str, plain: tuple[type, Any], buffer: Any
) -> Any:
    """One entry's number, read the way the whole read would have read it.

    The reader's tree is asked again at every entry, since a chain changes it; anything
    other than the tree this was settled on, an entry before the first, or a value of
    another kind than the last entry's answers ``None``, and the whole read runs.

    The number comes back out of the leaf's block, not out of the stored entry, so a
    write the loop made through the reader's pointer - ``(*v)--``, ``*v = x`` - is part
    of the entry it belongs to, as it is in ROOT, whose proxy reads its entry into
    memory once and hands ``*value`` back out of that memory until ``Next()`` loads the
    next entry over it.
    """
    kind = plain[0]

    def read() -> Any:
        tree = reader._reader._tree
        if tree is not bounded or reader._buffered_for is not bounded:
            # Another tree than the one the block was made for - the next file of a chain, or
            # a friend - is the whole read's question, not this one's.
            return None
        entry = tree._read_entry
        if entry < 0:
            return None
        if buffer.entry != entry:
            # The entry moved and the block still holds the last one's numbers: it is
            # loaded from the stored entry, over what a write left in it.
            raw = tree._value_at(column, entry)
            if type(raw) is not kind:
                return None
            buffer.reload(entry)
        reader._read_status = reader.kReadSuccess
        return buffer.item(0)

    return read


def _settled_storage(buffer: ReaderBuffer) -> tuple[Any, Any] | None:
    """The scalar holder or data block a settled reader writes into, or ``None``."""
    address = buffer.address
    holder = address.holder if type(address) is Value and not address.text else None
    block = buffer.data if address is None else None
    if holder is None and block is None:
        return None
    return holder, block


def _raw_type(raw: Any) -> type:
    """The kind of a raw value a read hands over as it is, as a bare ``type`` to compare.

    A tuple is not a type, so a read whose values may still be a ``Mapping``, a list or a
    class of its own settles on one and compares with ``is``, one call an entry rather than
    the three :meth:`_object_value` makes to ask what the value's class is.
    """
    return type(raw)


def _caster(leaf: Any) -> Any:
    """What makes a Python value of a raw one, settled once for the leaf it is read from.

    ``python_value`` asks the leaf's title for its dimensions, its class name for a ``char[n]``
    and its vector-ness - the same answers for every entry of the read - so a leaf that is
    none of those is a number or a string that is handed over as it is, a NumPy scalar being
    the one kind that is not. A leaf that is one of them keeps the whole of the question.
    """
    if leaf.vector or "[" in leaf.title:
        def whole(raw: Any) -> Any:
            return python_value(raw, leaf)

        return whole

    def made(raw: Any) -> Any:
        return raw.item() if isinstance(raw, np.generic) else raw

    return made


def _holds_many(leaf: Any) -> bool:
    """Does ``leaf`` hold more than one value an entry, so that only an array reader reads it?

    A text leaf and a branch of a container hold one value each - a string, a ``std::vector`` -
    which a ``TTreeReaderValue`` reads; a leaf list's ``x[3]`` or a counted ``y[n]`` is an array.
    """
    return (leaf.size > 1 or leaf.counter is not None) and not (leaf.text or leaf.vector)


class _Read:
    """What a value and an array share: the reader, the branch, and its value now.

    ROOT calls this ``ROOT::Internal::TTreeReaderValueBase``, and a macro asks it what became
    of the branch it reads - :meth:`GetSetupStatus` before any entry, :meth:`GetReadStatus`
    after one - so its two enums are kept here, in ROOT's own numbering.
    """

    #: The C++ type asked for, when the class was made for one.
    _type: Any = None

    class ESetupStatus:
        """ROOT's ``ESetupStatus``: the type of the ``kSetup*`` values a macro compares against.

        A C++ unscoped enum of a class is reached as ``TTreeReaderValueBase::ESetupStatus``,
        so the type has to be there as well as the values: ``kSetupMatch`` is a name of both.
        """

        kSetupMatchButEntryBeyondEnd = -10
        kSetupMakeClassModeMismatch = -9
        kSetupTreeDestructed = -8
        kSetupNotSetup = -7
        kSetupMissingCounterBranch = -6
        kSetupMissingBranch = -5
        kSetupInternalError = -4
        kSetupMissingDictionary = -3
        kSetupMismatch = -2
        kSetupNotACollection = -1
        kSetupMatch = 0
        kSetupNoCheck = 5
        kSetupMatchLeaf = 6
        kSetupMatchBranch = 7

    class EReadStatus:
        """ROOT's ``EReadStatus``: ``kReadJustRight`` in ROOT 6.32, and these before it."""

        kReadSuccess = 0
        kReadNothingYet = 1
        kReadError = 2

    kSetupMatchButEntryBeyondEnd = ESetupStatus.kSetupMatchButEntryBeyondEnd
    kSetupMakeClassModeMismatch = ESetupStatus.kSetupMakeClassModeMismatch
    kSetupTreeDestructed = ESetupStatus.kSetupTreeDestructed
    kSetupNotSetup = ESetupStatus.kSetupNotSetup
    kSetupMissingCounterBranch = ESetupStatus.kSetupMissingCounterBranch
    kSetupMissingBranch = ESetupStatus.kSetupMissingBranch
    kSetupInternalError = ESetupStatus.kSetupInternalError
    kSetupMissingDictionary = ESetupStatus.kSetupMissingDictionary
    kSetupMismatch = ESetupStatus.kSetupMismatch
    kSetupNotACollection = ESetupStatus.kSetupNotACollection
    kSetupMatch = ESetupStatus.kSetupMatch
    kSetupNoCheck = ESetupStatus.kSetupNoCheck
    kSetupMatchLeaf = ESetupStatus.kSetupMatchLeaf
    kSetupMatchBranch = ESetupStatus.kSetupMatchBranch
    kReadSuccess = EReadStatus.kReadSuccess
    kReadNothingYet = EReadStatus.kReadNothingYet
    kReadError = EReadStatus.kReadError

    def __class_getitem__(cls, kind: Any) -> type:
        return type(f"{cls.__name__}<{kind}>", (cls,), {"_type": kind})

    def __init__(self, reader: TTreeReader, name: str) -> None:
        self._reader = reader
        self._name = str(name)
        self._leaf: Any = None
        #: The branch the name is, if it is one: what says which class its objects are.
        self._branch: Any = None
        #: The tree the leaf was found in: the reader's own, or a friend of it.
        self._holder: Any = None
        self._resolved = False
        #: ``fReadStatus``: whether the branch has been read at the reader's entry yet.
        self._read_status = self.kReadNothingYet
        #: Was ROOT's error over a branch of an array already said by this reader?
        self._complained = False
        #: The name the reader was built with, which ROOT answers until the branch is found.
        self._branch_name = self._name
        #: Whether ``_branch_name`` has been taken from the branch it reads.
        self._branch_named = False
        #: The tree (or friend) ``_buffered`` was made for, and the buffer itself.
        self._buffered_for: Any = object()
        self._buffered: ReaderBuffer | None = None
        #: The raw value's type and what makes a Python value of it, for a read that hands
        #: every entry over as it is: ``None`` until an entry shows that it does. A branch of
        #: a number holds no class of its own and is no ``TArray``, so the questions
        #: :meth:`_object_value` asks about a value's class have one answer for the read, and
        #: a loop over a reader asks them ten million times.
        self._plain: tuple[type, Any] | None = None
        #: The settled read of a plain number, until an entry shows it is not one.
        self._read: Any = None
        reader._reads.append(self)
        reader._walk = None  # a walk gathers the friends of the values there are
        self._attach()

    def _reset_for_tree(self, has_tree: bool) -> None:
        """Forget bindings to a previous tree when ``TTreeReader::SetTree`` changes it."""
        if has_tree:
            self._resolved = False
            self._leaf = None
            self._branch = None
        self._holder = None
        self._buffered_for = object()
        self._buffered = None
        self._plain = None
        self._read = None
        self._read_status = self.kReadNothingYet
        self._branch_name = self._name
        self._branch_named = False
        self._complained = False

    def _attach(self, at_entry: bool = False) -> None:
        """Find the branch this name reads, now that the reader has a tree.

        ROOT's skeleton builds its readers in the class's constructor, before ``Init``
        gives the reader the tree - the member initializers name only the reader and a
        branch - so a reader of a tree it does not have yet resolves at the first read.
        The name may also be one several branches share, which ROOT's reader resolves to
        the first of them and warns about, as its ``AddReader`` does.

        ``at_entry`` says the reader is setting an entry, which is when ROOT's ``SetProxies``
        finds the branch and ``GetBranchName`` starts answering the branch's own name rather
        than the one it was built with.
        """
        tree = self._reader._tree
        if tree is None:
            return
        if self._resolved:
            if at_entry and not self._branch_named:
                # The branch's own name is worked out of the leaf, which cannot change once
                # it is found: ROOT asks its proxy this at every entry and is told the same.
                self._branch_name = self._name if self._leaf is None else _branch_of(self._leaf)
                self._branch_named = True
            return
        leaf = self._found(tree)
        self._branch = None if leaf is None else self._where()._branch_at(self._name)
        self._leaf = leaf
        self._resolved = True
        if at_entry:
            self._branch_name = self._name if leaf is None else _branch_of(leaf)
            self._branch_named = True

    def _where(self) -> Any:
        """The tree the leaf is read from: a friend's for a name only a friend holds."""
        return self._reader._tree if self._holder is None else self._holder

    def _direct_matches(self, tree: Any, name: str | None = None) -> list[Any]:
        """Leaves matching ``self._name`` by column, leaf name, or ``branch.leaf`` spelling."""
        wanted = self._name if name is None else name
        return [one for one in tree._leaves() if wanted in _spellings(one)]

    def _found(self, tree: Any) -> Any:
        """The leaf this name reads, warning when several branches hold one of that name.

        ROOT's reader reads a name the tree does not hold from a friend of it, as
        ``TTree::GetBranch`` does - the friend's own entry, or the one its index matches - and
        a name an alias leads, ``friend.x`` of ``AddFriend(chain, "friend")``, from that friend.
        """
        self._holder = tree
        leaf = self._leaf_named(tree)
        if leaf is not None:
            return leaf
        for friend in _friends_of(tree):
            leaf = self._leaf_named(friend)
            if leaf is not None:
                self._holder = friend
                return leaf
        friend, rest = self._aliased(tree)
        if friend is not None:
            leaf = self._leaf_named(friend, rest)
            if leaf is not None:
                self._holder = friend
                return leaf
        raise KeyError(
            f"the tree {tree.GetName()!r} has no branch called {self._name!r} to read"
        )

    def _aliased(self, tree: Any) -> tuple[Any, str]:
        """The friend a name ``alias.branch`` leads to, and the branch's own name: the alias a
        ``TTree::AddFriend`` gave the friend, as ROOT's proxies find it by."""
        alias, _, rest = self._name.partition(".")
        if not rest:
            return None, ""
        for name, friend in getattr(tree, "_all_friends", list)():
            if str(name) == alias:
                return friend, rest
        return None, ""

    def _leaf_named(self, where: Any, name: str | None = None) -> Any:
        """``where``'s leaf of this name, or ``None``: the first of several, warned of."""
        wanted = self._name if name is None else name
        leaf, matches = self._matching_leaf(where, wanted)
        if leaf is not None and len(matches) > 1:
            _ambiguous(wanted)
        return leaf

    def _matching_leaf(self, where: Any, name: str) -> tuple[Any, list[Any]]:
        """``where``'s leaf called ``name`` and the leaves that answer to that name.

        A dotted name is ROOT's ``SearchBranchWithCompositeName``: the branch is what is asked
        first, and its own leaf by the last part of the name, before the tree is asked for a
        leaf of that name - a tree holding a branch ``v`` with a leaf ``a`` and a branch of
        objects ``w`` whose member is ``v.a`` has two leaves named ``v.a``, and ROOT reads
        ``v.a`` from the branch ``v``. Failing that, a tree asks by the leaf's own column or
        name, then by a leaf list's name, ``one.x``, then by a leaf's name alone, which a
        split branch of objects names twice - there ROOT reads the first of them.
        """
        asked = _of_a_branch(where, name)
        if asked is not None:
            return asked, [asked]
        leaf = where._leaf_info(name)
        matches = self._direct_matches(where, name)
        if leaf is not None:
            return leaf, matches
        if matches:
            return matches[0], matches
        matches = [one for one in where._leaves() if _unqualified(one) == name]
        return (matches[0] if matches else None), matches

    def _value(self) -> Any:
        if not self._resolved:
            self._attach()
        tree = self._reader._tree
        if tree is None or tree._read_entry < 0:
            self._read_status = self.kReadError
            raise ValueError(
                f"{self._name!r} has no value until the reader is at an entry; call Next first"
            )
        held = self._buffer()
        value = held.read(tree._read_entry) if held is not None else self._read_entry(
            tree._read_entry)
        self._read_status = self.kReadSuccess
        return value

    def _absent_from(self, tree: Any, where: str = "") -> bool:
        """Is the branch this reader reads not in ``tree``? Says ROOT's ``TBranchProxy::Setup()``.

        A chain of files has a branch in some of them and not in others, and ROOT's proxy asks
        each tree it is handed for its branch by name, naming the tree and the file when it is
        not there - which is what a diagnostic of the disappearing branch is matched on.
        """
        if not self._resolved or self._leaf is None or tree is None:
            return False
        if self._holder is not None and self._holder is not self._reader._tree:
            return False  # a friend's branch: the friend's own tree is where it is read
        if self._matched_leaf(tree) is not None:
            return False
        from ..core.messages import message

        message("Error", "TBranchProxy::Setup()",
                f"Branch '{self._branch_name}' is not available from tree "
                f"'{tree.GetName()}' in file '{where}'.")
        return True

    def _matched_leaf(self, tree: Any) -> Any:
        """The leaf of this reader's name in ``tree``, or ``None``: found as the read finds it."""
        try:
            return self._matching_leaf(tree, self._name)[0]
        except KeyError:
            return None

    def _read_entry(self, entry: int) -> Any:
        """``self._leaf``'s value at the reader's entry, from the tree that holds it."""
        where = self._where()
        owner = self._reader._tree
        if owner is not None and where is not owner and where._read_entry != entry:
            # A friend is read entry for entry with the tree it is a friend of, or at the
            # entry its index matches - what ``TTree::GetEntry`` does for its friends.
            owner._load_one_friend(where, entry)
        return where._current(self._leaf.column)

    def _object_value(self) -> Any:
        """What the branch holds at the reader's entry, as PyROOT hands it over: an object of
        the class the branch holds when C++ declared that class - ROOT's reader hands a macro
        the ``ArrayHolder`` itself, so that ``r->ToString()`` runs the class's own method -
        and otherwise, or when the class was never declared here, what it gave before."""
        raw = self._value()
        plain = self._plain
        if plain is not None and type(raw) is plain[0]:
            # An entry of the kind the last one was, of a read that hands its values over as
            # they are: the whole of the question below was answered for that kind already.
            return plain[1](raw)
        value = python_value(raw, self._leaf)
        if self._branch is None:
            return value
        return self._dress_branch_value(raw, value)

    def _dress_branch_value(self, raw: Any, value: Any) -> Any:
        """Convert a branch's decoded value into its TArray, container or declared class."""
        held = self._tarray(value, "")
        if held is not None:
            return held  # a branch of a ``TArrayD``: the values, as the array they were in
        if isinstance(value, (Mapping, list)) or hasattr(type(value), "__cpp_name__"):
            # A container of any kind - the rows a whole branch gave, the members a split
            # one did, or the very container the leaf dressed the value as - is asked what
            # the reader was declared for before it is handed over.
            if isinstance(value, Mapping) and self._branch.children:
                value = _unflattened(value, self._branch.name)
            made = self._made(value)
            return value if made is None else made
        self._plain = (_raw_type(raw), _caster(self._leaf))
        return value

    def _made(self, value: Any) -> Any:
        """The object a branch's value is handed over as, or ``None`` for the value itself.

        The class is the one the reader was declared for, which is what ROOT types its
        reader from: a branch split out of a class carries the class it was split from -
        ``ClassB`` for the branch of its member ``fC``, whose own type is ``ClassC`` -
        so a reader declared ``TTreeReaderValue<ClassC>`` must hand out a ``ClassC``.
        The branch's own ``fClassName`` is the answer only when the declared type names
        no class of this session, which a numeric reader's ``T`` never does.

        A container is the container the reader was declared for, before the branch's
        own class is asked: ROOT types its reader's ``Get`` by the template argument, so a
        ``TTreeReaderValue<std::list<double>>`` hands out a ``list<double>`` even when
        the branch's own class is another container that holds the same values.
        """
        spelled = self._type if isinstance(self._type, str) else ""
        made = made_from(spelled, value) if spelled else None
        if made is None:
            made = _container_of(self._type, value)
        if made is None:
            made = made_from(self._branch.classname, value)
        if made is None:
            made = _container_of(self._branch.classname, value)
        if made is None:
            made = self._tarray(value, spelled)
        return made

    def _tarray(self, value: Any, spelled: str) -> Any:
        """A whole ``TArrayD`` and its kin, as the array its class is in this kit.

        The entry is the values the array held - its own ``Streamer`` writes the count and then
        them, with no record round either - so the object a macro is handed is the array of
        those values, which is what ``arr->GetSize()`` and ``(*arr)[i]`` of a
        ``TTreeReaderValue<TArrayD>`` ask for. The branch's class is what the array is, and a
        reader declared for a class the branch is not keeps the branch's, as a container reader
        over another container does.
        """
        from ..vectors import TARRAYS

        held = self._branch.classname
        held = held if held in TARRAYS else spelled
        return rebuilt(held, value, None) if held in TARRAYS else None

    def _buffer(self) -> ReaderBuffer | None:
        """The storage the leaf is borrowed from, worked out once for the tree it is in.

        ``buffer_for`` asks the leaf's type and the tree's own table of buffers, which a loop
        over a reader asks at every entry of a micro benchmark; the answer is the same for as
        long as the leaf is read from the same tree, which is what the cache is keyed on.
        """
        tree = self._reader._tree
        if self._leaf is None or tree is None:
            return None
        where = self._where()
        if self._buffered_for is not where:
            self._buffered_for, self._buffered = where, buffer_for(where, self._leaf)
        return self._buffered

    def IsValid(self) -> bool:
        """``IsValid``: the branch was set up and its value read at the reader's entry, as
        ROOT insists - ``GetSetupStatus`` and ``GetReadStatus`` both zero."""
        self._attach()
        return (self._leaf is not None and self.GetSetupStatus() == self.kSetupMatch
                and self._read_status == self.kReadSuccess)

    def GetSetupStatus(self) -> int:
        """``GetSetupStatus``: whether the branch named was found, and its kind is the one asked
        for - ``kSetupNotSetup`` until the reader has a tree at all."""
        self._attach()
        return self._setup_status()

    def _setup_status(self) -> int:
        if self._resolved and self._reader.GetTree() is None:
            return self.kSetupTreeDestructed
        if not self._reader._proxies_set:
            return self.kSetupNotSetup  # ROOT finds the branch when the first entry is set
        if not self._resolved:
            return self.kSetupNotSetup  # no tree yet, or a branch the reader could not find
        if not self._reader.GetEntries():
            return self.kSetupMatchButEntryBeyondEnd
        return self._kind_status()

    def _kind_status(self) -> int:
        """What the setup makes of a leaf that was found: matched, for these two readers."""
        return self.kSetupMatch

    def GetReadStatus(self) -> int:
        """``GetReadStatus``: ``kReadNothingYet`` until this reader's branch was read, then
        ``kReadSuccess`` or ``kReadError``."""
        return self._read_status

    def ProxyRead(self) -> int:
        """``ProxyRead``: read the branch at the reader's entry, as ROOT's proxy reads it.

        With no entry set there is nothing to read: ROOT's proxy answers ``kReadNothingYet``
        for the reader it has not been given an entry by yet.
        """
        if self._read_status == self.kReadNothingYet and self._reader.GetCurrentEntry() >= 0:
            try:
                self._value()
            except (ValueError, KeyError):
                self._read_status = self.kReadError
            else:
                self._read_status = self.kReadSuccess
        return self._read_status

    def GetAddress(self) -> Any:
        """``GetAddress``: the pointer the branch is read into, ``None`` before an entry."""
        self._attach()
        if self._leaf is None or self.GetReadStatus() == self.kReadNothingYet:
            return None
        held = self._buffer()
        return None if held is None else held.reference()

    def GetLeaf(self) -> Any:
        """``GetLeaf``: the ``TLeaf`` this reader reads, once the branch is found."""
        from .branches import TLeaf

        self._attach()
        return None if self._leaf is None else TLeaf(self._where(), self._leaf)

    def GetBranchName(self) -> str:
        """``GetBranchName``: the name the reader was built with, or - once the branch is found -
        the branch's own, which ROOT answers for a name that was a leaf's, ``two.ny``."""
        return self._branch_name


class TTreeReaderValue(_Read):
    """``TTreeReaderValue<T>``: one branch's value at the reader's entry."""

    def _kind_status(self) -> int:
        """A value reader reads one value: a branch of an array is ROOT's mismatch."""
        return self.kSetupMismatch if _holds_many(self._leaf) else super()._kind_status()

    def _refuse_array(self) -> None:
        """ROOT's three errors over a value reader of a branch of an array, said once.

        ROOT sets the reader's proxy up when the first entry is asked for, so the errors a
        ``CheckDiagsRAII`` expects around ``Next()`` and the read that follows are made here.
        """
        if self._complained:
            return
        self._complained = True
        from ..core.messages import message

        leaf = self._leaf
        where = self._where()
        branch = where._branch_info(self._branch_name) if where is not None else None
        name = self._name if branch is None else branch.name
        message("Error", "TTreeReaderValueBase::CreateProxy()",
                f"Must use TTreeReaderArray to read branch {name}.")
        message("Error", "TTreeReaderValueBase::CreateProxy()",
                f"The branch {name} contains data of type {leaf.typename}[{leaf.size}]. It "
                f"cannot be accessed by a TTreeReaderValue<{leaf.typename}>.")
        message("Error", "TTreeReaderValue::TTreeReaderValue()",
                f"Value reader for branch '{self._name}' is not properly initialized.")

    def Get(self) -> Any:
        """A numeric branch's writable pointer, or the existing object/collection value."""
        if self.GetSetupStatus() == self.kSetupMismatch:
            # ROOT hands out nothing at all: the proxy such a reader would read has no address.
            self._refuse_array()
            return None
        # The read runs before the buffer check: it is what moves the current entry into
        # the borrowed storage the pointer then exposes.
        value = self._object_value()
        held = self._buffer()
        if held is not None:
            return held.reference()
        return value

    def __deref__(self) -> Any:
        """C++'s ``*value``: the number itself, or the object.

        A loop over a reader asks for one number an entry, and the whole of
        :meth:`_object_value` - which branch, which storage, what makes a Python value of
        the entry - is the same answer at every entry of a tree of plain leaves. Once an
        entry has shown that it is (:meth:`_settled`), the read is the entry's own number
        put where the loop reads it, and nothing else.
        """
        read = self._read
        if read is not None:
            value = read()
            return self._object_value() if value is None else value
        value = self._object_value()
        self._read = self._settled()
        return value

    def _settled(self) -> Any:
        """The read of a plain number once the kind it hands out is settled - or ``None``.

        What is settled is everything :meth:`_object_value` works out again at every entry:
        the storage is one number, what makes a Python value of the entry is the kind the
        last one was, and the number goes in the place a macro reads the address of it - the
        holder a tree being filled keeps, or the block the entry was loaded in. A counted
        leaf, a block of several values, text, another tree than the one settled on, an
        entry before the first, or a value of another kind answers ``None``, and the whole
        read runs, as the loop as written runs it at every entry.
        """
        buffer, plain = self._buffer(), self._plain
        where = self._where()
        if plain is None or buffer is None or buffer.counted or buffer.size != 1:
            return None
        if where is not self._reader._tree:
            # A friend's branch is read from the friend, at the entry the reader is at, which
            # is the whole question :meth:`_value` asks - so it keeps the whole read.
            return None
        storage = _settled_storage(buffer)
        if storage is None:
            return None
        return _settled_read(self, where, self._leaf.column, plain, buffer)

    def __getattr__(self, name: str) -> Any:
        """``r->ToString()``: C++'s ``operator->`` of a value reader is the object the branch
        holds, and the translation writes a member or method of it on the reader, so a name
        the reader does not have is the object's. A name of the reader's own - ``Get``,
        ``value``, ``IsValid`` - is found before this runs; a private one is never the
        object's and is refused here, without reading an entry."""
        if name.startswith("_"):
            raise AttributeError(f"{type(self).__name__} has no attribute {name!r}")
        held = self.__deref__()
        if name in _TEXT_METHODS and isinstance(held, str):
            # A ``std::string`` is Python's ``str`` here, which has no ``c_str`` of its own.
            return lambda: held
        return getattr(held, name)

    _cint_cell = True

    @property
    def value(self) -> Any:
        return self.__deref__()

    @value.setter
    def value(self, value: Any) -> None:
        self._value()
        held = self._buffer()
        if held is None:
            raise TypeError("a mutable reader value needs a fixed numeric leaf")
        held.write(0, value)

    def __float__(self) -> float:
        return float(self.__deref__())

    def __int__(self) -> int:
        return int(self.__deref__())


class _ArrayIterator:
    """``TTreeReaderArray<T>::Iterator_t``: a place among the elements the array holds now.

    ROOT's is a random-access iterator over the current entry's elements, and one past the
    last is *invalid* rather than a number: ``end()`` of an empty array is the same invalid
    iterator as ``begin()``, and every ``end()`` equals every other. Two invalid iterators
    are equal and neither is before or after the other, which is what ``<`` and ``>`` answer.

    ``_position`` is the name the C++ runtime reads a container iterator's place off, so a
    translated ``*it`` is the element there rather than the iterator itself.
    """

    def __init__(self, array: Any, index: int) -> None:
        self._array = array
        self._position = int(index)
        self._size = 0 if array is None else int(array.GetSize())
        if self._position >= self._size:
            self._array = None  # ROOT marks a place past the last element as no array at all

    def _valid(self) -> bool:
        return self._array is not None

    def IsValid(self) -> bool:
        return self._valid()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _ArrayIterator):
            return NotImplemented
        if not self._valid() and not other._valid():
            return True
        return self._array is other._array and self._position == other._position

    def __ne__(self, other: object) -> bool:
        same = self.__eq__(other)
        return same if same is NotImplemented else not same

    def __lt__(self, other: _ArrayIterator) -> bool:
        return self._ordered(other, lambda mine, theirs: mine < theirs)

    def __gt__(self, other: _ArrayIterator) -> bool:
        return self._ordered(other, lambda mine, theirs: mine > theirs)

    def __le__(self, other: _ArrayIterator) -> bool:
        return not self.__gt__(other)

    def __ge__(self, other: _ArrayIterator) -> bool:
        return not self.__lt__(other)

    def _ordered(self, other: _ArrayIterator, compare: Any) -> bool:
        """ROOT's ``<`` and ``>``: two spent iterators are equal, so neither is ahead."""
        if not self._valid() and not other._valid():
            return False
        return bool(compare(self._position, other._position))

    def __add__(self, delta: int) -> _ArrayIterator:
        return _ArrayIterator(self._array, self._position + int(delta))

    __radd__ = __add__

    def __sub__(self, other: Any) -> Any:
        """``it - j`` of two is how far apart they are; ``it - n`` is ``n`` places back."""
        if isinstance(other, _ArrayIterator):
            return self._position - other._position
        wanted = self._position - int(other)
        return _ArrayIterator(self._array, wanted if wanted >= 0 else self._size)

    # C++'s ``it += n`` moves the iterator itself, which Python's ``x += n`` cannot do to a
    # name another name also holds: an iterator answers the *new* place instead, and a macro's
    # ``auto it = arr.begin(); ++it`` leaves ``arr.begin()`` where it was, as a copy does.
    def __iadd__(self, delta: int) -> _ArrayIterator:
        return self.__add__(delta)

    def __isub__(self, delta: Any) -> Any:
        return self.__sub__(delta)

    def __getitem__(self, index: int) -> Any:
        return self._array[self._position + int(index)]

    def __deref__(self) -> Any:
        """C++'s ``*it``: the element at this place, read from the tree's own block."""
        return self._array[self._position]

    @property
    def value(self) -> Any:
        return self.__deref__()

    @value.setter
    def value(self, value: Any) -> None:
        self._array[self._position] = value


class TTreeReaderArray(_Read):
    """``TTreeReaderArray<T>``: one branch's collection at the reader's entry, as a sequence."""

    def _items(self) -> Any:
        self._attach()
        value = self._value()
        if isinstance(value, Mapping):
            return self._whole(value) if set(value) == {"This"} else self._members(value)
        return np.asarray(value).reshape(-1)

    def _whole(self, value: Mapping[str, Any]) -> list[Any]:
        """``arr[i]`` of a collection the file streamed as one value, rather than split.

        A branch of a ``std::vector`` its writer did not split holds its elements in the
        block the file's streamer information names ``This``, each an element's own
        members; ROOT's reader hands a macro the objects, so each record is made into one.
        """
        held = element_class(self._branch, self._leaf)
        elements = []
        for row in value["This"]:
            made = made_from(held, row)
            elements.append(row if made is None else made)
        return elements

    def _members(self, value: Mapping[str, Any]) -> list[Any]:
        """``arr[i]`` of a branch of objects: element ``i``, made from its members' values.

        A collection of a class this session declared reads as its members' columns; ROOT's
        reader hands a macro the objects, so ``arr[i].fPosX`` is the member's value at that
        index. GenVector's four-vectors are made as this session's ``PxPyPzEVector`` and its
        kin, and a class that was never declared here keeps the mapping it came as.
        """
        columns = [item for item in value.values() if hasattr(item, "__len__")]
        length = max((len(item) for item in columns), default=0)
        held = element_class(self._branch, self._leaf)
        elements = []
        for index in range(length):
            members = {name: (item[index] if hasattr(item, "__len__") else item)
                       for name, item in value.items()}
            made = made_from(held, members)
            if made is None:
                made = four_vector(held, members)
            elements.append(members if made is None else made)
        return elements

    def __len__(self) -> int:
        return len(self._items())

    def __getitem__(self, index: Any) -> Any:
        found = self._items()[index]
        return found.item() if isinstance(found, np.generic) else found

    def __setitem__(self, index: Any, value: Any) -> None:
        self._cint_ref(index).value = value

    def _cint_ref(self, index: Any) -> Any:
        self._value()
        held = self._buffer()
        if held is None:
            raise TypeError("a mutable reader array needs a fixed numeric leaf")
        return held.reference(index)

    def __iter__(self) -> Iterator[Any]:
        items = self._items()
        return iter(items if isinstance(items, list) else items.tolist())

    def begin(self) -> _ArrayIterator:
        """``begin``: the first element of the entry the reader is at, or the spent iterator."""
        return _ArrayIterator(self, 0)

    def end(self) -> _ArrayIterator:
        """``end``: one past the last element, which ROOT keeps as no array at all."""
        return _ArrayIterator(self, self.GetSize())

    cbegin = begin
    cend = end

    def GetSize(self) -> int:
        return len(self)

    size = GetSize

    def IsEmpty(self) -> bool:
        return len(self) == 0

    def At(self, index: int) -> Any:
        return self[index]


#: ``ROOT::Internal::TTreeReaderValueBase``: the statuses both readers report, under ROOT's
#: own name for the class they are made from. ``ROOT.Internal.TTreeReaderValueBase`` is wired
#: to it where the namespace is built, as every ``ROOT::Internal`` name is.
TTreeReaderValueBase = _Read
