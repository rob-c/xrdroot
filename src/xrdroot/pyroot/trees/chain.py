"""``TChain``: one tree's name across many files, read as one tree.

``Add`` takes a file, a wildcard of them, a file with the tree's name after
it (``run1.root/events``, or ``run1.root?#events``), or another chain; everything a ``TTree`` reads
with, a chain reads with, entry numbers counting across the files in the
order they were added. The reading is :class:`xrdroot.Chain`'s.
"""

from __future__ import annotations

import glob
import os
import re
import weakref
from collections.abc import Iterator
from functools import partial
from typing import Any, cast

import numpy as np

from ...chain import Chain
from ...wtree import CHAIN_UNKNOWN, ChainRecord
from ..core.messages import message
from ..core.paths import expanded
from ._base import ListOf, _TObjectLike, null_list
from .entrylist import file_name
from .tree import TTree

__all__ = ["TChain"]

def _current_file_of(reference: weakref.ReferenceType[Any]) -> Any:
    """The file a chain is reading, through a weak reference, without owning the chain."""
    return cast(Any, reference()).GetCurrentFile()


_URL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*://[^/]+)(/?)(.*)$")
_MULTI_SLASH = re.compile(r"/{2,}")
#: Live named ``TChain`` instances, so ``AddFriend("T2")`` finds an in-memory chain by name.
_CHAINS: weakref.WeakValueDictionary[str, Any] = weakref.WeakValueDictionary()


def _normalise_remote(path: str) -> str:
    """Collapse repeated ``//`` in a remote URL path while preserving ``scheme://host//``."""
    match = _URL_RE.match(path)
    if not match:
        return path
    prefix, slash, rest = match.groups()
    if rest.startswith("/"):
        return f"{prefix}//{_MULTI_SLASH.sub('/', rest.lstrip('/'))}"
    return f"{prefix}{slash}{_MULTI_SLASH.sub('/', rest)}"


def _is_root_file_split(head: str, rest: str) -> bool:
    """Whether ``head.root/rest`` names a tree inside a ROOT file rather than a ``*.root`` dir."""
    return bool(rest) and not rest.endswith(".root") and not os.path.isdir(head + ".root")


def _split(name: str, tree: str) -> tuple[str, str]:
    """A file and the tree in it, from ``file?#tree``, ``file?q&#tree``, ``file.root/tree``."""
    text = str(name)
    before, sharp, frag = text.partition("#")
    if sharp and "?" in before and "=" not in frag:
        path = before[:-1] if before.endswith("?") else before
        return (_normalise_remote(path) if "://" in path else path), frag
    head, dot_root, rest = text.rpartition(".root/")
    if dot_root and _is_root_file_split(head, rest):
        path = head + ".root"
        if "://" in path:
            return _normalise_remote(path), rest.lstrip("/")
        return path, rest
    return (_normalise_remote(text) if "://" in text else text), tree


def _has_glob(text: str) -> bool:
    return any(mark in text for mark in "*?[")


def _glob_local(pattern: str) -> list[str]:
    """Expand a local glob pattern to sorted regular files, returning ``[]`` if none match."""
    matches = sorted(p for p in glob.glob(pattern) if os.path.isfile(p))
    if not matches:
        return []
    first_seg = pattern.split("/")[0]
    if "/" not in pattern or _has_glob(first_seg):
        return [os.path.join(os.getcwd(), p) if not os.path.isabs(p) else p for p in matches]
    return matches


class _Element(_TObjectLike):
    """``TChainElement``: one file of a chain; the tree's name, and the file's as its title."""

    _classname = "TChainElement"
    _entries = TTree.kMaxEntries
    _result = 0

    def GetEntries(self) -> int:
        return self._entries

    def GetLoadResult(self) -> int:
        return self._result

    def loaded(self, count: int, result: int) -> None:
        """ROOT reports a failed file once when traversal first reaches it."""
        self._entries, self._result = count, result
        path = self.GetTitle()
        if result == -3:
            message("Error", "TFile::TFile", f"file {path} does not exist")
        elif result == -4:
            message(
                "Error",
                "TChain::LoadTree",
                f"Cannot find tree with name {self.GetName()} in file {path}",
            )


class _Source(Chain):
    """Keep a zero-length slot for a missing file or tree, just as LoadTree does."""

    failures: dict[int, int]

    def _schema_indices(self) -> Iterator[int]:
        """Indices of the files that can supply a branch layout.

        Every file is taken to record the same tree, but one the chain could not open or find
        the tree in has no layout to give: ``TChain::LoadTree`` reports it once and reads on,
        so the schema comes from the first file that did open.
        """
        return iter([index for index in range(len(self._links)) if self._usable(index)])

    def _usable(self, index: int) -> bool:
        """Whether one file's tree can be laid out, counting it first if that is not known yet."""
        if self._counts is None:
            self._count(index)
        return index not in self.failures

    def tree(self, index: int) -> Any:
        """The tree of one file, its classes noted as opening the file notes them.

        ROOT's ``TChain::Add`` opens every file it is handed, and an open notes the layouts it
        describes against the classes they belong to: a class no dictionary in this session
        covers is warned about there, which is where ``roottest/root/tree/evolution``'s
        ``SimpleRead.ref`` gets the two "no dictionary for class Simple/Content" lines that
        precede its table. A file opened once is noted once - a chain keeps its files open.
        """
        link = self._links[index]
        opening = link.file is None
        held = super().tree(index)
        if opening:
            from ..core.files import _note_layouts

            _note_layouts(link.file)
        return held

    def _count(self, index: int) -> int:
        try:
            return super()._count(index)
        except FileNotFoundError:
            self.failures[index] = -3
        except KeyError:
            self.failures[index] = -4
        return 0


class _FilesList(ListOf):
    """Non-null ``TObjArray``-like file list returned by ``TChain::GetListOfFiles``."""

    def __bool__(self) -> bool:
        return True


def _located(path: str) -> str:
    """Where a name with ``~`` or ``$VARIABLE`` in it is, which ROOT asks as it opens the file."""
    return expanded(path)


def _matching(path: str) -> list[str]:
    """The files ``path`` names: itself, or those its wildcard matches - each in the folder as
    it was written, a variable in it left for the opening."""
    located = _located(path)
    if "://" in located or not _has_glob(located):
        return [path]
    found = _glob_local(located)
    if located == path:
        return found
    return [os.path.join(os.path.dirname(path), os.path.basename(each)) for each in found]


def _synced(entries: Any, files: list[tuple[str, str]]) -> None:
    """Each sub-list of ``entries`` numbered by the file of the chain it is of, refusing as
    ``TChain::SetEntryList(..., "sync")`` refuses lists that are not the chain's files."""
    from ...cppstd.objects import CppRuntimeError as RuntimeError

    where = "In 'TChain::SetEntryList': "
    lists = entries._lists
    if lists is None:
        raise RuntimeError(
            f"{where}the input TEntryList doesn't have sub entry lists. Please "
            "make sure too add them through TEntryList::AddSubList"
        )
    if len(lists) != len(files):
        raise RuntimeError(
            f"{where}the number of sub entry lists in the input TEntryList "
            f"({len(lists)}) is not equal to the number of files in the chain "
            f"({len(files)})"
        )
    for index, (sub, (path, tree)) in enumerate(zip(lists, files, strict=True)):
        if (sub.GetTreeName(), sub.GetFileName()) != (tree, path):
            raise RuntimeError(
                f"{where}the sub entry list at index {index} doesn't correspond to "
                f"treename '{tree}' and filename '{path}': it has treename "
                f"'{sub.GetTreeName()}' and filename '{sub.GetFileName()}'"
            )
        sub.SetTreeNumber(index)


class TChain(TTree):
    """``TChain``: see the module's docstring."""

    _classname = "TChain"
    #: ``TChain::kBigNumber``: sentinel entry count matching ``TTree::kMaxEntries``.
    kBigNumber = TTree.kMaxEntries

    #: The ``TFile`` of the entry read last, while ``gROOT`` still lists it: ROOT's chain
    #: opens the file it reads, and holds no file at all once that one is deleted.
    _file: Any = None

    def GetFile(self) -> Any:
        """``TChain::GetFile()``: the file of the currently loaded tree - the first, opened to
        answer, when nothing has been read yet - or ``None`` of a chain with no files."""
        if self._read_entry < 0 and self._files:
            self.LoadTree(0)
        return self.GetCurrentFile()

    #: Which of the chain's files the file read last is, or ``-1`` for none.
    _file_number = -1
    #: The chain's number for the first entry of the file read last.
    _offset = 0
    #: Was the chain told ``TTree::kMaxEntries`` entries - "nothing told me" - for its files.
    _told_unknown = False

    def __init__(self, name: str = "", title: str = "", *rest: Any) -> None:
        self._loaded_trees: dict[int, Any] = {}
        self._pending_addresses: list[tuple[str, Any, Any]] = []
        self._notifying_tree: int | None = None
        super().__init__(name, title, dir=False)
        self._directory = None
        self._store = None
        self._files: list[tuple[str, str]] = []
        #: Apply patterns in call order once the first tree supplies its leaves.
        self._patterns: list[tuple[str, int]] = []
        self._applied = 0
        self._elements: list[_Element] = []
        self._visited = 0
        #: The entries of the entry list by their numbers here, and how many it had then.
        self._chosen: tuple[int, Any] | None = None
        if self._name:
            _CHAINS[self._name] = self
        from ..core.troot import gROOT

        cleanups = gROOT.GetListOfCleanups()
        self._cleanup_proxy = weakref.proxy(self)
        cleanups.Add(self._cleanup_proxy)
        self._unregister = weakref.finalize(self, cleanups.discard, self._cleanup_proxy)

    @classmethod
    def _from_record(cls, record: dict[str, Any]) -> TChain:
        """Keep deferred inputs lazy, even when their paths contain wildcards."""
        label = record["TTree"]["TNamed"]
        made = cls(label["fName"], label["fTitle"])
        for entry in record["fFiles"]:
            name, path = entry["fName"], entry["fTitle"]
            made._files.append((path, name))
            element = _Element(name, path)
            count = entry["fEntries"]
            element._entries = cls.kMaxEntries if count == CHAIN_UNKNOWN else count
            made._elements.append(element)
        made._patterns = [
            (s["fName"], s["fStatus"]) for s in record["fStatus"] if s["fStatus"] in (0, 1)
        ]
        return made

    def _changed(self) -> None:
        super()._changed()
        self._loaded_trees.clear()
        self._applied = 0

    def _backing(self) -> Any:
        if self._source is None:
            if not self._files:
                raise ValueError(f"the chain {self._name!r} has no files; Add some first")
            paths = [_located(path) for path, _ in self._files]
            tree_names = [tree for _, tree in self._files]
            first_name = self._name or tree_names[0]
            self._source = _Source(first_name, paths, tree_names=tree_names)
            self._source.failures = {}
            self._befriend(self._source)
        return self._source

    def GetEntries(self, selection: str | None = None) -> int:
        if not self._files:
            return 0
        if selection:
            return self._selected(selection)
        return len(self._backing())

    def _layout(self) -> list[Any]:
        self._backing()
        layout = super()._layout()
        if self._applied < len(self._patterns):
            leaves = [leaf for top in layout for branch in top.walk() for leaf in branch.leaves]
            for pattern, status in self._patterns[self._applied :]:
                self._apply_status(leaves, pattern, status)
            self._applied = len(self._patterns)
        return layout

    def SetBranchStatus(self, pattern: str, status: Any = 1, found: Any = None) -> None:
        """A chain may be configured before any file is added or even exists."""
        self._patterns.append((str(pattern), int(bool(status))))
        self._propagate_branch_status(pattern, status)

    def GetEntriesFast(self) -> int:
        """``TChain::GetEntriesFast``: the entries the chain holds, opening no file for them.

        A chain told a file's entries - ``Add(file, n)`` - answers their sum without opening
        anything, as ROOT's does. One told ``TTree::kMaxEntries`` was told nothing, and
        answers that count until its files are opened, which is how ROOT's
        ``TChain::AddFile`` treats a count it was not given.
        """
        told = [element.GetEntries() for element in self.GetListOfFiles()]
        unknown = bool(told) and all(count >= TTree.kMaxEntries for count in told)
        if unknown and self._told_unknown:
            return TTree.kMaxEntries
        return sum(told) if told and not unknown else self.GetEntries()

    def Add(self, name: Any, nentries: int = -1) -> int:
        """Add a file, the files a wildcard matches, or another chain's; how many were added."""
        before = len(self._files)
        if isinstance(name, TChain):
            self._files.extend(name._files)
        else:
            path, tree = _split(str(name), self._name)
            self._files.extend((each, tree) for each in _matching(path))
        if nentries > 0:
            self.GetListOfFiles()
            if int(nentries) >= TTree.kMaxEntries:
                self._told_unknown = True
            for element in self._elements[before:]:
                element._entries = nentries
        self._release_source()
        self._index = None
        self._changed()
        self._bind_pending()
        return len(self._files) - before

    def _bind_pending(self) -> None:
        """Bind addresses deferred before files were added to this chain."""
        if not self._files or not self._pending_addresses:
            return
        remaining: list[tuple[str, Any, Any]] = []
        for bname, address, ptr in self._pending_addresses:
            if self._branch_info(bname) is not None or self._leaf_info(bname) is not None:
                self.SetBranchAddress(bname, address, ptr)
            else:
                remaining.append((bname, address, ptr))
        self._pending_addresses = remaining

    def AddFile(self, name: str, nentries: int = -1, tname: str = "") -> int:
        return self.Add(f"{name}/{tname}" if tname else name, nentries)

    def SetEntryList(self, entries: Any, option: str = "") -> None:
        """``SetEntryList(list[, "sync"])``: go through those entries; with ``"sync"`` the
        list's sub-lists are the chain's files in order, each numbered as its file is. A list of
        other trees is refused, unless it is empty: then the chain goes through no entry."""
        if not null_list(entries) and "sync" in str(option).lower():
            _synced(entries, self._files)
        if not null_list(entries) and entries.GetN() and not self._any_is_ours(entries):
            message("Error", "TChain::SetEntryList", "No list found for the trees in this chain")
            entries = None
        self._chosen = None
        super().SetEntryList(entries, option)

    def _any_is_ours(self, entries: Any) -> bool:
        return any(sub is not None for sub in self._sub_lists(entries))

    def _sub_lists(self, entries: Any) -> list[Any]:
        """Which of the lists in ``entries`` is of each file's tree, or ``None`` if none is."""
        lists = [entries] if entries._lists is None else entries._lists
        named = {(sub.GetTreeName(), file_name(sub.GetFileName())): sub for sub in lists}
        return [named.get((tree, file_name(path))) for path, tree in self._files]

    def _listed(self) -> Any:
        """Each file's listed entries, which are numbered in its own tree, as the chain's."""
        if self._chosen is None or self._chosen[0] != self._entry_list.GetN():
            starts = self._backing().starts()
            subs = zip(starts, self._sub_lists(self._entry_list), strict=False)
            found = [start + sub._entries() for start, sub in subs if sub is not None]
            none = np.zeros(0, dtype=np.int64)
            self._chosen = self._entry_list.GetN(), np.concatenate([none, *found])
        return self._chosen[1]

    def _listed_elements(self) -> list[Any] | None:
        """Which elements of each listed entry the entry list keeps, entry by entry, in the
        chain's own order, or ``None`` when it keeps whole entries."""
        subs = self._sub_lists(self._entry_list)
        if not any(sub is not None and sub._subentries for sub in subs):
            return None
        found: list[Any] = []
        for sub in subs:
            if sub is not None:
                found.extend(sub._subentries.get(int(entry)) for entry in sub._entries())
        return found

    def _enter_in(self, entries: Any, kept: list[int], elements: Any = None) -> None:
        """Into the sub-list of each file, which is there even if none of its entries is."""
        starts = self._backing().starts()
        for (path, tree), start, end in zip(self._files, starts[:-1], starts[1:], strict=True):
            own = entries._target(tree, file_name(path))
            inside = [entry for entry in kept if start <= entry < end]
            own._enter_many(
                [entry - start for entry in inside],
                None,
                None
                if elements is None
                else {entry - start: elements[entry] for entry in inside if entry in elements},
            )

    def GetNtrees(self) -> int:
        return len(self._files)

    def GetListOfFiles(self) -> ListOf:
        for path, tree in self._files[len(self._elements) :]:
            self._elements.append(_Element(tree, path))
        return _FilesList(self._elements)

    def ls(self, option: str = "") -> None:
        """List the files without forcing the chain to open any of them."""
        super().ls(option)
        for element in self.GetListOfFiles():
            entries = element.GetEntries()
            count = "<not calculated>" if entries == self.kMaxEntries else str(entries)
            print(f" {element.GetTitle()}tree:{element.GetName()} entries={count}")

    def Print(self, option: str = "") -> None:
        """Each tree has its own key, baskets and on-disk compression factor."""
        from . import wrap
        from .printing import STARS

        for index, (path, name) in enumerate(self._files):
            self._report_through(index)
            source = self._backing()
            if index in source.failures:
                continue
            tree = source.tree(index)
            key = source._links[index].file.key(name)
            print(STARS, f"*Chain   :{self._name:<10}: {path:<54} *", STARS, sep="\n")
            wrap(tree, key.classname, key).Print(option)

    def _report_through(self, index: int) -> None:
        """GetEntries can count ahead without changing the elements returned to the user."""
        if index < self._visited:
            return
        from ..core.files import _note_layouts

        source = self._backing()
        counts = source.counts
        failures = getattr(source, "failures", {})
        elements = self.GetListOfFiles()
        for at in range(self._visited, index + 1):
            elements[at].loaded(counts[at], failures.get(at, 0))
            # Column reads such as Draw can bypass the TFile facade entirely.
            if at not in failures:
                _note_layouts(source._links[at].file)
        self._visited = index + 1

    def Draw(  # type: ignore[override]  # TTree::Draw has a different signature from TObject.
        self,
        varexp: str,
        selection: str = "",
        option: str = "",
        nentries: int = TTree.kMaxEntries,
        firstentry: int = 0,
    ) -> int:
        """``TChain::Draw``: nothing is drawn where no file has been added, and nothing is said.

        ROOT's chain draws through the tree its first element holds, and a chain without files
        holds none - so ``ch->Add("MC2*.root")``, a pattern that matches nothing, leaves a chain
        that a ``Draw`` quietly answers ``-1`` for, as roottest's ``testFriend3.cc`` needs.
        """
        if not self._files:
            return -1
        chosen = super().Draw(varexp, selection, option, nentries, firstentry)
        if nentries:
            last = int(firstentry) + int(nentries) - 1
            all_files = nentries < 0 or last >= self.GetEntries()
            self._report_through(len(self._files) - 1 if all_files else self._home(last)[0])
        return chosen

    def Scan(
        self,
        varexp: str = "",
        selection: str = "",
        option: str = "",
        nentries: int = TTree.kMaxEntries,
        firstentry: int = 0,
    ) -> int:
        """``TChain::Scan`` on a chain with no files yet: ROOT prints no table and no complaint."""
        if not self._files:
            return -1
        return super().Scan(varexp, selection, option, nentries, firstentry)

    def Project(
        self,
        hname: str,
        varexp: str,
        selection: str = "",
        option: str = "",
        nentries: int = TTree.kMaxEntries,
        firstentry: int = 0,
    ) -> int:
        """``TChain::Project`` with no files yet: no histogram, and no word of it."""
        if not self._files:
            return -1
        return super().Project(hname, varexp, selection, option, nentries, firstentry)

    def GetTreeNumber(self) -> int:
        """Which file the entry last read is in, counting from zero."""
        if self._notifying_tree is not None:
            return self._notifying_tree
        if self._read_entry < 0:
            return -1
        return self._home(self._read_entry)[0]

    def _home(self, entry: int) -> tuple[int, int]:
        starts = self._backing().starts()
        number = max(at for at, start in enumerate(starts[:-1]) if start <= entry)
        return number, entry - starts[number]

    def _notify_empty(self, low: int, high: int) -> None:
        """Invoke ``Notify()`` for any 0-entry trees in ``range(low, high)``."""
        if self._notify is None or low >= high:
            return
        starts = self._backing().starts()
        for idx in range(low, high):
            if starts[idx] == starts[idx + 1]:
                self._notifying_tree = idx
                try:
                    self._notify.Notify()
                finally:
                    self._notifying_tree = None
                self._file_number = idx

    def LoadTree(self, entry: int) -> int:
        """Make ``entry`` the one being read; its number in its own file's tree comes back."""
        total = self.GetEntries()
        if not 0 <= entry < total:
            if entry >= total and self._files:
                self._report_through(len(self._files) - 1)
                self._notify_empty(self._file_number + 1, len(self._files))
            return int(entry) if self._load_tree_friends(int(entry)) else -2
        number, local = self._home(int(entry))
        self._notify_empty(self._file_number + 1, number)
        self._read_entry = int(entry)
        self._take_up(int(entry))
        self._load_tree_friends(int(entry))
        return local

    def GetEntry(self, entry: int = 0, getall: int = 0) -> int:
        """``TChain::GetEntry``: the entry read; the file it was read from is held after."""
        read = super().GetEntry(entry, getall)
        self._take_up(int(entry))
        return read

    def GetCurrentFile(self) -> Any:
        """``TChain::GetCurrentFile``: the file the entry read last is in, or ``None``.

        ROOT's chain points at the file it opened, and at nothing once that file is
        deleted - ``gROOT->GetListOfFiles()->Delete()``, or the file closed by hand. So
        the file is handed back only while ``gROOT`` still lists it, and a chain asked
        afterwards says it holds none, as ``TChain::RecursiveRemove`` leaves it.
        """
        held = self._file
        if held is None or self._still_listed(held):
            return held
        self._let_go()
        return None

    def _still_listed(self, held: Any) -> bool:
        """Whether ``gROOT`` still lists ``held``: a file is open exactly while it is there."""
        from ..core.troot import gROOT

        return held in gROOT.GetListOfFiles()

    def _let_go(self) -> None:
        """Hold no file: the one there is closed, as ``~TChain`` closes the file it opened.

        A file deleted from ``gROOT``'s list is closed here too, because ROOT's deleting it
        is what the chain is told about; ``TFile::Close`` on one already closed does nothing.
        """
        held, self._file, self._file_number = self._file, None, -1
        if held is not None:
            held.Close()

    def _take_up(self, entry: int) -> None:
        """Open the file of ``entry``, letting go of the one read before.

        ROOT's chain holds one file at a time: ``TChain::LoadTree`` opens the file of the
        entry it reads and deletes the one before, and opens that file again when it has
        been deleted since - which is what a file no longer listed comes to here.
        """
        if not 0 <= entry < self.GetEntries():
            return
        number, local = self._home(entry)
        self._report_through(number)
        if number == self._file_number and self.GetCurrentFile() is not None:
            return
        self._let_go()
        self._file = self._open_file(self._files[number][0])
        self._file_number, self._offset = number, entry - local
        if self._cache is not None:
            self._file.SetCacheRead(self._cache, self)
            self._cache._prefetch_entry(entry)
        if self._notify is not None:
            self._notify.Notify()

    def _in_chain(self, entry: int) -> int:
        """An entry of the file being read, by its number in the whole chain."""
        return entry + self._offset

    def _read_cache(self, create: bool = True) -> Any:
        """No cache while there is no file: its size is remembered, as ROOT remembers it."""
        return super()._read_cache(create) if self._files else None

    def GetReadCache(self, file: Any = None, create: Any = False) -> Any:
        """``TChain::GetReadCache(file, create)``: the read cache of ``file``'s tree.

        ROOT's cache is the file's, made for the tree being read out of it, so a chain asked
        for the cache of a file it has just read gives that cache - made, when ``create``
        says so, if nothing has made one yet - and ``None`` for a file it does not read.
        """
        del file
        return self._read_cache(create=bool(create)) if self._files else None

    def CopyTree(
        self,
        selection: str = "",
        option: str = "",
        nentries: int = TTree.kMaxEntries,
        firstentry: int = 0,
    ) -> Any:
        """``TChain::CopyTree``: ROOT refuses a chain with friends, as its friends' entries
        are not the chain's own; a chain without any copies its trees' entries."""
        if self._friends:
            from ..core.messages import message

            message(
                "Error",
                "TChain::CopyTree",
                "TChain::CopyTree is not supported if the TChain instance has friends.",
            )
            return None
        return super().CopyTree(selection, option, nentries, firstentry)

    def GetStatus(self) -> Any:
        """``TChain::GetStatus``: list facade whose ``Delete()`` resets branch addresses/status."""
        return _ChainStatusList(self)

    def _open_file(self, path: str) -> Any:
        """The ``TFile`` of one file of the chain, opened and the script left where it was.

        ``TChain::LoadTree`` opens its file inside a ``TDirectory::TContext``, so that
        reading a chain does not move where the objects a script makes are kept.
        """
        from ..core.directories import current_directory, set_current
        from ..core.files import TFile

        previous = current_directory()
        try:
            return TFile(path)
        finally:
            set_current(previous)

    def Reset(self, option: str = "") -> None:
        """Release the current file and discard the chain's file list before reusing it."""
        self._let_go()
        self._release_source()
        self.GetStatus().Delete()
        self.SetEntryList(None)
        self._files.clear()
        self._elements.clear()
        self._visited = self._offset = 0
        self._read_entry = -1
        self._index = None
        self._changed()

    def __del__(self) -> None:
        """Close the files the chain opened when Python drops it, as ROOT's destructor does."""
        self._destruct()

    def _destruct(self) -> None:
        """``~TChain``: the file the chain opened is closed, as ROOT's destructor closes it."""
        self._let_go()
        self._release_source()
        self._unregister()
        if _CHAINS.get(self._name) is self:
            del _CHAINS[self._name]

    def _release_source(self) -> None:
        if isinstance(self._source, _Source):
            self._source.close()
        self._source = None

    def _model(self) -> Any:
        """A chain is copied from its first tree, which ROOT loads to copy it."""
        if not self._files:
            return self
        self.LoadTree(0)
        return self.GetTree()

    def _known_aliases(self) -> dict[str, str]:
        """The chain's own names for expressions, and those of the tree it is reading."""
        theirs = self.GetTree()._aliases if self._files else {}
        return {**theirs, **self._aliases}

    def GetTree(self) -> Any:
        """The tree of the file the entry last read is in, as a cached ``TTree`` wrapper."""
        return self._wrapped_tree(max(self.GetTreeNumber(), 0))

    def _wrapped_tree(self, number: int) -> Any:
        """The tree of one file of the chain, wrapped once and kept."""
        from . import wrap

        cached = self._loaded_trees.get(number)
        if cached is None:
            cached = wrap(self._backing().tree(number))
            # ROOT's tree of a chain is the tree the chain opened, and its ``GetCurrentFile``
            # is the file the chain is reading, which moves on with the entries.
            cached._current_file = partial(_current_file_of, weakref.ref(self))
            cached.SetImplicitMT(self._implicit_mt)
            self._loaded_trees[number] = cached
        return cached

    def _value_at(self, column: str, entry: int) -> Any:
        """``column``'s value at ``entry``, from the tree of the file that entry is in.

        ROOT's chain reads through the tree it loaded for the file the entry is in, so a
        branch only some of a chain's files hold - ROOT-10019's disappearing branch - is read
        from a file that has it, and a file that has it not is that tree's to refuse rather
        than the whole chain's.
        """
        if entry < 0 or not self._files:
            return super()._value_at(column, entry)
        number, local = self._home(entry)
        tree = self._wrapped_tree(number)
        tree._read_entry = int(local)
        return tree._current(column)

    def SetImplicitMT(self, enabled: bool = True) -> None:
        """``TChain::SetImplicitMT``: the trees the chain reads are told so as it loads them.

        A chain has a flag of its own and ROOT hands it to every tree it opens, which is what
        ``GetTree()->GetImplicitMT()`` answers after ``LoadTree`` - ROOT-8720, which a program
        asks to be sure a chain's threading reaches the trees it reads.
        """
        super().SetImplicitMT(enabled)
        for tree in getattr(self, "_loaded_trees", {}).values():
            tree.SetImplicitMT(self._implicit_mt)

    def GetTreeOffset(self) -> list[int]:
        return list(self._backing().starts())

    def Write(self, name: str | None = None, option: int = 0, bufsize: int = 0) -> int:
        """``TChain::Write``: write this chain's descriptor to the current directory."""
        del option, bufsize
        from ..core.directories import current_directory

        directory = current_directory()
        if hasattr(directory, "_writable"):
            return int(directory.WriteTObject(self, name or self._name))
        directory.Add(self)
        return 1 if (name or self._name) else 0

    def _chain_record(self, writer: Any) -> ChainRecord:
        files = [
            (
                str(e.GetName()),
                str(e.GetTitle()),
                CHAIN_UNKNOWN if e.GetEntries() == self.kMaxEntries else e.GetEntries(),
            )
            for e in self.GetListOfFiles()
        ]
        return ChainRecord(writer, self._name, self._title, files, list(self._patterns))

    def _write_into(self, directory: Any, name: str) -> int:
        writer = directory._writable()
        record = self._chain_record(writer)
        writer.write(name, record, title=self._title)
        key = directory._note_key(name, self._title, "TChain")
        key._key = record
        return 1

    def _copy_to_fill(self) -> TTree:
        """A chain's copy is of its first file's tree, title and all, as ROOT's ``CloneTree`` is.

        The chain is titled by whoever made it - ``TChain("tree")`` has none - while the tree it
        copies has one, and that is the title the copy is written with:
        ``roottest/root/tree/cloning``'s ``index.ref`` heads its printed index with
        ``tree/with index`` even for the merged file, whose tree was copied from the chain.
        """
        made = super()._copy_to_fill()
        held = str(getattr(self._backing().tree(0), "title", "") or "")
        if held:
            made.SetTitle(held)
        return made

    def _cloned_class(self) -> str:
        """A copy of a chain is of the class of its first file's tree, as ROOT clones that."""
        return str(self._backing().classname(0))

    def Merge(self, target: Any, basketsize: Any = 0, option: Any = "") -> int:
        """``TChain::Merge(file, basketsize, option)``: every entry of every file, one tree.

        The tree goes into ``target`` - a file, or the name of one made afresh - named
        as the chain is, and is written there; the file is then closed, as ROOT deletes
        it, unless ``option`` says ``"keep"``. ``Merge(name, option)`` is the same with
        the option second. How many files the tree was written to comes back: one, as
        this tree never outgrows its file.
        """
        from ..core.collections import TCollection
        from ..core.directories import current_directory, set_current
        from ..core.files import TFile
        from ..core.messages import Error

        if isinstance(target, TCollection):
            Error("TChain::Merge", "not implemented")
            return -1
        if isinstance(basketsize, str):
            option = basketsize
        previous = current_directory()
        # ROOT's two signatures are ``Merge(TFile *)`` and ``Merge(const char *name, ...)``; a
        # ``TString`` - which is what ``Form`` hands back, as runindex.C's does - is the name,
        # not a file, so the test for a directory is the file's own ability to be written into.
        file = target if hasattr(target, "_writable") else TFile(str(target), "RECREATE")
        merged = self.CloneTree()
        self._merge_index(merged, str(option).lower())
        merged.SetName(self._name.rpartition("/")[2])
        # Written through the target file rather than into whatever directory the clone thinks
        # it has: a clone made in memory is in no file, so ``SetDirectory`` followed by ``Write``
        # refused with "in memory, in no file" - ``roottest/root/tree/cloning``'s runindex.C
        # merges a chain of an object branch and gave up at its ``c.Merge(filename, opt)``.
        merged._write_into(file, merged.GetName())
        set_current(previous)
        if "keep" not in str(option).lower():
            file.Close()
        return 1

    def _merge_index(self, merged: TTree, options: str) -> None:
        """Use stored keys where available, rebuilding gaps unless the caller opts out."""
        from .friends import index_of

        if "noindex" in options:
            merged.SetTreeIndex(None)
            return
        source = self._backing()
        parts = [index_of(source.tree(i)) for i in range(len(self._files))]
        stored = [part for part in parts if part is not None]
        if stored:
            self._join_indices(merged, options, stored, len(stored) == len(parts))

    @staticmethod
    def _join_indices(merged: TTree, options: str, stored: list[Any], complete: bool) -> None:
        from .friends import TTreeIndex

        first = stored[0]
        if not complete and "dropindex" in options:
            merged.SetTreeIndex(None)
        elif "asisindex" in options or complete:
            keys = [key for part in stored for key in part.keys]
            merged.SetTreeIndex(TTreeIndex(first.major, first.minor, keys, tree=merged))
        elif merged.GetTreeIndex() is None:
            merged.BuildIndex(first.major, first.minor)

    def SaveAs(self, filename: str = "", option: str = "") -> None:
        """``TChain::SaveAs``: save as a C++ macro recreating the chain, files and friends."""
        from pathlib import Path

        target = str(filename) or f"{self._name}.C"
        lines = [
            "{",
            f'   TChain *chain = new TChain("{self._name}", "{self._title}");',
            *(f'   chain->AddFile("{path}");' for path, _ in self._files),
            *self._friend_macro_lines(str(option)),
            *self._style_macro_lines(),
            "   gROOT->GetListOfDataSets()->Add(chain);",
            "}",
        ]
        Path(target).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _friend_macro_lines(self, option: str) -> list[str]:
        """Emit ``chain->AddFriend(...)`` lines when friends are saved with the chain."""
        if "friend" not in option.lower():
            return []
        lines: list[str] = []
        for alias, friend in self._friends:
            fpath = getattr(friend, "_friend_file", "")
            if fpath:
                fname = friend.GetName()
                spec = f"{alias}={fname}" if alias and alias != fname else fname
                lines.append(f'   chain->AddFriend("{spec}", "{fpath}");')
        return lines

    def _style_macro_lines(self) -> list[str]:
        """Emit non-default marker/line/fill attribute setters for ``SaveAs``."""
        attrs = (
            ("SetMarkerStyle", self.GetMarkerStyle(), 1),
            ("SetMarkerColor", self.GetMarkerColor(), 1),
            ("SetLineColor", self.GetLineColor(), 602),
            ("SetLineStyle", self.GetLineStyle(), 1),
            ("SetLineWidth", self.GetLineWidth(), 1),
            ("SetFillColor", self.GetFillColor(), 0),
            ("SetFillStyle", self.GetFillStyle(), 1001),
        )
        return [f"   chain->{setter}({val});" for setter, val, default in attrs if val != default]


class _ChainStatusList:
    """List facade for ``TChain::GetStatus()`` whose ``Delete()`` resets branch state."""

    def __init__(self, chain: TChain) -> None:
        self._chain = chain

    def Delete(self, option: Any = "") -> None:
        del option
        self._chain._addresses.clear()
        self._chain._disabled.clear()
        self._chain._patterns.clear()
        self._chain._applied = 0
        self._chain._pending_addresses.clear()

    def Clear(self, option: Any = "") -> None:
        self.Delete(option)
