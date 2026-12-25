"""What every ``TTree`` here is underneath: a store being filled, or a tree that was read.

A tree made by ``TTree(name, title)`` fills a :class:`~.store.Store`; one a
file handed back reads an :class:`xrdroot.TTree` or :class:`xrdroot.Chain`.
Either way everything that reads - ``GetEntry``, ``Draw``, ``Scan`` - reads
:meth:`_TreeCore._backing`, which for a tree being filled is what it holds so
far, written into memory and read back, made again only once more has been
filled.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..binding import handlers
from ..stl import std
from ._base import _TObjectLike, hooks
from .addresses import Address
from .batch import Batch
from .cuts import selection_aliases, selection_text
from .filling import Filled, filled
from .layout import BranchInfo, LeafInfo, from_store, from_tree
from .memory import circular, tree_record
from .store import Store, memory_tree

__all__ = ["_TreeCore", "python_value"]


class CharArray:
    """``char[n]`` as cppyy hands it back: the text, ``as_string()``, and a byte by index.

    A ``chararrayb[10]/C`` branch is a pointer to ten bytes, and cppyy gives a
    script a proxy over them rather than the ``str`` the bytes happen to hold -
    ``event.Label.as_string()`` is how ROOT's own tests read one. ``len`` is the
    declared size, as cppyy's is; ``str()`` is the C string, the bytes up to the
    first NUL.
    """

    def __init__(self, text: Any, size: int | None = None) -> None:
        self._text = str(text)
        self._size = len(self._text) if not size else int(size)

    def as_string(self) -> str:
        """``as_string()``: the bytes up to the first NUL, as a ``str``."""
        return self._text

    def __str__(self) -> str:
        return self._text

    def __repr__(self) -> str:
        return f"<char[{self._size}] {self._text!r}>"

    def __len__(self) -> int:
        return self._size

    def __getitem__(self, index: Any) -> Any:
        at = int(index)
        return ord(self._text[at]) if 0 <= at < len(self._text) else 0


def python_value(value: Any, leaf: LeafInfo) -> Any:
    """A value as a PyROOT script is handed it: a number, an array, a ``char[n]`` or a
    ``std::vector``.

    A static array of more than one dimension comes back shaped as its dimensions, which ROOT
    reads out of the leaf's *title*: ``WrapLeaf`` parses every ``[n]`` of it (``getMultiDims``,
    ``bindings/pyroot/pythonizations/src/TTreePyz.cxx:113``) and hands the buffer to cppyy with
    those dimensions, so ``array2Db[10][2]`` is a ``(10, 2)`` view and not its twenty values.
    """
    if isinstance(value, np.generic):
        return value.item()
    if leaf.vector and isinstance(value, np.ndarray):
        return std.vector[value.dtype](value)
    if leaf.classname == "TLeafC" and "[" in leaf.title:
        return CharArray(value, leaf.size)  # a char[n] branch: cppyy's proxy, not a str
    if isinstance(value, np.ndarray):
        dims = array_dims(leaf.title)
        if len(dims) > 1 and int(np.prod(dims)) == value.size:
            return value.reshape(dims)
    return value


def array_dims(title: str) -> tuple[int, ...]:
    """Every ``[n]`` a leaf's title spells, in order - ROOT's ``getMultiDims``.

    ROOT parses the dimensions out of the title because a ``TLeaf`` has no other way to say
    them: ``array2Db[10][2]/F`` is a leaf of twenty floats that a reader must shape itself.
    """
    found = []
    for part in str(title).split("[")[1:]:
        number = part.split("]")[0]
        if number.strip().isdigit():
            found.append(int(number))
    return tuple(found)


def as_root_reads(tree: Any) -> Any:
    """``tree``, reading a bare name that several of its friends have as ROOT does: it is the
    first friend's, in the order they were added."""
    tree.first_friend = True
    return tree


def _implicit_mt_enabled() -> bool:
    """``ROOT::IsImplicitMTEnabled()``, which a tree made now takes its flag from.

    A tree made while implicit multithreading is on is one ROOT fills from several threads;
    a chain made then is one that starts out threaded too.
    """
    from ...rdf.frame import IsImplicitMTEnabled

    return bool(IsImplicitMTEnabled())


class _TreeCore(_TObjectLike):
    """A tree's name, where its entries are, and what its branches are."""

    _classname = "TTree"

    def __init__(self, name: str = "", title: str = "", splitlevel: int = 99, dir: Any = None):
        super().__init__(name, title)
        self._store: Store | None = Store()
        self._source: Any = None
        self._snapshot: Any = None
        self._snapshot_entries = -1
        #: Has ``Write`` put the entries in a file, so that they are baskets on file?
        self._written = False
        #: The tree ``Write`` wrote last, whose record ``Print`` counts.
        self._wrote: Any = None
        #: The key the tree was read from, if whoever read it said: what ``Print`` counts.
        self._tree_key: Any = None
        self._layout_cache: list[BranchInfo] | None = None
        #: One ``TLeaf`` per leaf, as ROOT has: every name a leaf answers to is the same object.
        self._leaf_wrappers: dict[str, Any] = {}
        #: The length of the record of a tree being filled into a file, as ``Print`` counts it.
        self._filled_record: int | None = None
        self._addresses: dict[str, Address] = {}  # SetBranchAddress's, which a clone reads through
        self._own_addresses: dict[str, Address] = {}  # the branch's own object, for this tree
        self._disabled: set[str] = set()
        self._read_entry = -1
        #: Who is told when a chain goes on to another file: ``SetNotify``'s.
        self._notify: Any = None
        self._reader_buffers: dict[str, Any] = {}
        self._batch = Batch(self._backing)
        self._friends: list[tuple[str, Any]] = []
        self._entry_list: Any = None
        self._aliases: dict[str, str] = {}
        self._user_info: Any = None
        self._index: Any = None
        self._make_class = 0
        self._weight = 1.0
        self._estimate = 1_000_000
        #: ``TTree::SetMaxVirtualSize``: how much of its baskets the tree keeps in memory
        #: as it reads - none the read of an entry does not need, at 0 or more, and the as
        #: many clusters before the one being read as a negative size names.
        self._max_virtual_size = 0
        #: ``TTree::fIMTEnabled``: whether implicit multithreading is on for this tree, which
        #: a tree made now takes from ``ROOT::EnableImplicitMT`` and a chain hands the trees
        #: it reads, as ``TChain::SetImplicitMT`` does.
        self._implicit_mt = _implicit_mt_enabled()
        #: Which of each branch's baskets the reads so far left in memory, by basket number:
        #: what ``TBranch::GetListOfBaskets`` says, which ROOT's own tests of a tree's
        #: baskets and clusters ask.
        self._baskets_in_memory: dict[str, dict[int, Any]] = {}
        #: The ``TBasket`` a branch handed a program, by branch and basket number: ROOT's branch
        #: keeps one and answers it every time, so what a program writes into it is the branch's.
        self._basket_handles: dict[str, dict[int, Any]] = {}
        #: ``TTree::SetClusterPrefetch``: whether a read brings the whole of the entry's
        #: cluster of baskets in with it, ROOT's own hint to the reader.
        self._cluster_prefetch = False
        # ``TTree()``, ROOT's default constructor, belongs to no directory; a named one to
        # the current directory, whose ``Write`` writes it.
        self._directory = (hooks.directory() if name else None) if dir is None else dir
        append = getattr(self._directory, "Append", None)
        if append is not None:
            append(self)

    def SetName(self, name: Any) -> None:
        """``SetName``: and a tree whose branches are made keeps the name they were made under
        for their baskets - ROOT's baskets are titled by the tree when they were made, and a
        branch's basket, once written, is the one it fills next."""
        store = getattr(self, "_store", None)
        if store is not None and store.slots and store.basket_tree is None:
            store.basket_tree = self._name
        super().SetName(name)

    @classmethod
    def _over(cls, source: Any, classname: str | None = None) -> Any:
        """One of these over a tree or chain that was read, as ``TFile::Get`` hands it back."""
        made = cls.__new__(cls)
        _TreeCore.__init__(made, source.name, getattr(source, "title", ""), dir=False)
        made._directory = None
        made._store = None
        made._source = source
        made._classname = classname or made._classname
        from .friends import index_of

        made._index = index_of(source)
        if made._index is not None:
            # An index read back knows no tree until it is told: ROOT's ``TTreeIndex::Print``
            # heads its table with the tree's name and title, so a tree read from file printed
            # "*    Index of Tree: " where roottest/root/tree/cloning's index.ref has
            # "*    Index of Tree: tree/with index".
            made._index.SetTree(made)
        made._aliases = dict(getattr(source, "aliases", {}))
        return made

    def __repr__(self) -> str:
        return f"<{self._classname} {self._name!r} with {self.GetEntries()} entries>"

    def __len__(self) -> int:
        return self.GetEntries()

    def __bool__(self) -> bool:
        return True

    @property
    def _xrd(self) -> Any:
        """The :class:`xrdroot.TTree` or :class:`xrdroot.Chain` this reads, per the contract."""
        return self._backing()

    def _backing(self) -> Any:
        """What is read: the tree from the file, or what has been filled, read back."""
        if self._store is None:
            return as_root_reads(self._source)
        if self._snapshot is None or self._snapshot_entries != self._store.entries:
            store, name, title = self._store, self._name or "tree", self._title
            # A tree of no branches is the one ROOT writes asked to: the tree whose columns
            # are all its friends', which a draw reads through those friends.
            empty = not store.slots
            self._snapshot = as_root_reads(memory_tree(
                name, lambda out: store.write(out, name, title, empty=empty), self._compression()
            ))  # fmt: skip
            self._batch.columns = store.leaf_columns()
            self._snapshot_entries = store.entries
            self._befriend(self._snapshot)
        return self._snapshot

    def _compression(self) -> tuple[str | None, int | None]:
        """How the file the tree is in compresses: ROOT's zlib at level 1 if it is in none."""
        settings = getattr(self._directory, "GetCompressionSettings", None)
        if not callable(settings):
            return "zlib", 1
        from ..core.files import _compression

        return _compression(int(settings()))

    def MakeProxy(self, classname: str, macro: str = "", cutfilename: str = "",
                  option: str = "", maxUnrolling: int = 3) -> int:  # fmt: skip
        """``MakeProxy``: write ``classname.h``, the proxy class that runs a macro per entry.

        ROOT writes a class whose members are read from the tree entry by entry, include
        the macro's file in it, and hand each entry's value to the macro's own function:
        the tree is read without a selector being written by hand. ``maxUnrolling`` limits
        how deep ROOT writes a member of a nested collection; xrdroot's proxy reads each
        top-level branch whole, so it has nothing to unroll.
        """
        from .selector import make_proxy

        return make_proxy(self, classname, macro, cutfilename, option, maxUnrolling)

    def _proxy_value(self, column: str) -> Any:
        """What a generated ``MakeProxy`` member of ``column`` holds: this entry's value.

        The generated class calls this once per entry, before it runs the macro's function
        - which is what ROOT's proxy reads through, and what those members are set to.
        """
        from .selector import TBranchProxy

        if "." in column and column not in self._columns():
            alias, _, rest = column.partition(".")
            friend = self.GetFriend(alias)
            if friend is not None:
                friend._read_entry = self._read_entry
                return friend._proxy_value(rest)
        return TBranchProxy(self._current(column))

    def MakeSelector(self, name: str = "", option: str = "") -> int:
        """``MakeSelector``: write the skeleton class that reads this tree, here.

        ROOT writes ``Name.h`` and ``Name.C`` - the class, whose ``Process`` reads the
        branches through a ``TTreeReader``, and the methods it leaves to be filled in -
        into the current directory; ``option`` picks which readers, as ROOT's does.
        """
        from .selector import make_selector

        return make_selector(self, name, option)

    def MakeClass(self, classname: str = "", option: str = "") -> int:
        """``MakeClass``: write ``Name.h`` and ``Name.C`` with branch variables and ``Loop()``."""
        from .selector import make_class

        return make_class(self, classname, option)

    def Process(
        self, filename: Any, option: Any = "", nentries: int = -1, firstentry: int = 0
    ) -> int:
        """``Process``: run the selector macro ``filename`` over the entries, as ROOT does."""
        from .selector import process

        return process(self, filename, option, nentries, firstentry)

    def _changed(self) -> None:
        """Forget what was worked out from the entries, because there are more of them.

        A fill of millions comes here once an entry, so the block of entries a read last took
        is forgotten only when one was taken: a fill no read has interrupted has nothing in
        that block of the store's and is not made to empty a dictionary every entry.
        """
        self._snapshot = None
        self._layout_cache = None
        if self._batch.stop:
            self._batch.reset()

    def _befriend(self, backing: Any) -> None:
        """Give what is read the friends that can be read beside it, entry for entry."""
        if not hasattr(backing, "add_friend"):
            return
        for alias, friend in self._all_friends():
            self._attach_friend(backing, alias, friend)

    def _attach_friend(self, backing: Any, alias: str, friend: Any) -> None:
        """Attach one friend to ``backing`` when it is populated and compatible."""
        if alias in backing.friends:
            return
        files = getattr(friend, "_files", None)
        if files is not None and (not files or len({tree for _, tree in files}) > 1):
            return
        other = friend._backing()
        if len(backing) == 0 or len(other) == len(backing):
            backing.add_friend(other, alias)

    def _layout(self) -> list[BranchInfo]:
        if self._layout_cache is None:
            self._filled_record = None
            if self._store is None:
                self._layout_cache = from_tree(_first_tree(self._source))
            elif self._filling_a_file():
                self._layout_cache, self._filled_record = filled(
                    self._store, self._name or "tree", self._title, self._classname,
                    self._compression(),
                )  # fmt: skip
            elif self._wrote is not None and len(self._wrote) == self._store.entries:
                # Written, and nothing filled since: the branches as the writer left them.
                self._layout_cache = from_store(self._store, Filled(self._wrote.filling()), True)
            else:
                stats = self._backing() if self._store.slots else None
                self._layout_cache = from_store(self._store, stats, self._written)
                if self._in_memory():
                    self._layout_cache = circular(self._layout_cache, self._name, self._store)
        return self._layout_cache

    def _filling_a_file(self) -> bool:
        """Whether this is a tree being filled into a file it is not yet written to - whose
        full baskets ROOT has sent out already, each branch's last one still in memory."""
        store = self._store
        if store is None or not store.slots or store.circular or self._written:
            return False
        return hasattr(getattr(self._directory, "_xrd", self._directory), "tree")

    def _in_memory(self) -> bool:
        """Whether this is a circular tree not written: its one basket, in memory, ROOT counts."""
        return self._store is not None and bool(self._store.circular) and not self._written

    def _record(self, layout: list[BranchInfo]) -> tuple[int | None, int]:
        """What ``Print`` adds to the baskets for the tree's own record, when it is known:
        its length, and what it takes on file - nothing, for one never written."""
        if self._wrote is not None:
            known: tuple[int | None, int] = self._wrote.root_record()
            return known
        if self._tree_key is not None and 0 < getattr(self._source, "stream_version", 0) < 19:
            # Print streams legacy layouts with today's TTree header and branch versions.
            return tree_record(self._name, self._title, layout, inline=False), 0
        if self._filled_record is not None:
            return self._filled_record, 0
        return (tree_record(self._name, self._title, layout) if self._in_memory() else None), 0

    def _leaves(self) -> list[Any]:
        """Every leaf of every branch, those under a branch of objects among them."""
        return [leaf for top in self._layout() for branch in top.walk() for leaf in branch.leaves]

    def _set_branch_status(self, name: str, status: bool) -> None:
        """``TBranch::SetStatus``: one branch on or off, named exactly rather than by pattern."""
        for leaf in self._leaves():
            if name in (leaf.branch, leaf.column, leaf.name):
                (self._disabled.discard if status else self._disabled.add)(leaf.column)

    def _branch_status(self, name: str) -> bool:
        """``TBranch::GetStatus``: is any leaf of that branch still read?"""
        return any(
            leaf.column not in self._disabled
            for leaf in self._leaves()
            if name in (leaf.branch, leaf.column, leaf.name)
        )

    def _every_branch(self) -> list[BranchInfo]:
        """Every branch, at the top of the tree or under one of objects."""
        return [branch for top in self._layout() for branch in top.walk()]

    def _columns(self) -> list[str]:
        return [leaf.column for leaf in self._leaves()]

    def GetEntries(self, selection: Any = None) -> int:
        """How many entries there are - or, given a selection, how many it keeps."""
        if selection:
            return self._selected(selection)
        return self._store.entries if self._store is not None else len(self._source)

    def _selected(self, selection: Any) -> int:
        selection = selection_text(selection)
        handlers("TVirtualTreePlayer")  # which is what counts them
        kept = 0
        source = self._backing()
        aliases = selection_aliases(source, self._known_aliases())
        for batch in source.iterate(["Entry$"], cut=selection, aliases=aliases):
            kept += len(batch["Entry$"])
        return kept

    def _model(self) -> Any:
        """The tree a copy of this one has the aliases and the ``UserInfo`` of."""
        return self

    def _known_aliases(self) -> dict[str, str]:
        """The names ``SetAlias`` gave expressions, here or in the file the tree is from."""
        return dict(self._aliases)

    def _selection_aliases(self) -> dict[str, str] | None:
        """What a selection is compiled with: ROOT's ``SetAlias`` names, this tree's own
        ``name.branch`` prefix, and the session's cuts.

        A graphical cut is a name a selection may write, as it is in ROOT, and it
        arrives the way an alias does; see :mod:`~xrdroot.pyroot.trees.cuts`.
        """
        backing = self._backing()
        combined = self._known_aliases()
        if self._name:
            for column in backing.keys():
                combined.setdefault(f"{self._name}.{column}", column)
        return selection_aliases(backing, combined)

    def GetEntriesFast(self) -> int:
        return self.GetEntries()

    def GetReadEntry(self) -> int:
        return self._read_entry

    def SetNotify(self, obj: Any) -> None:
        """``SetNotify(obj)``: have ``obj->Notify()`` called as each file of a chain is opened."""
        self._notify = obj

    def GetNotify(self) -> Any:
        return self._notify

    def GetChainEntryNumber(self, entry: int) -> int:
        """Convert an entry local to the current tree to its position in the chain."""
        return self._in_chain(int(entry))

    def _in_chain(self, entry: int) -> int:
        """An entry of the tree being read by its number in all there is: the same, here."""
        return entry

    def _current(self, column: str) -> Any:
        """The value of ``column`` in the entry last read, or ``None`` before any was."""
        if self._read_entry < 0:
            return None
        held = self._reader_buffers.get(column)
        if held is not None and held.entry == self._read_entry:
            return held.peek()
        return self._value_at(column, self._read_entry)

    def _value_at(self, column: str, entry: int) -> Any:
        """``column``'s value at one entry: the block of entries last read, or a read of it.

        A chain answers this from the tree of the file the entry is in, and a friend from its
        own tree, so this is the one place a reader's value comes from.
        """
        return self._batch.value(column, entry)

    def GetDirectory(self) -> Any:
        return self._directory

    def GetCurrentFile(self) -> Any:
        """``TTree::GetCurrentFile``: the file this tree is in, or the one it was read from.

        ROOT's own is ``GetDirectory()->GetFile()``: a tree being filled answers the file it
        goes into, which is the directory it was given, and one read from a file answers that
        file. A chain hands each of its trees the file it is reading, which moves on with
        the entries, so ``chain.GetTree()->GetCurrentFile()`` is the chain's own.
        """
        if self._directory is not None:
            return self._directory
        told = getattr(self, "_current_file", None)
        if told is not None:
            return told()
        return _file_read_from(self._source)

    def SetClusterPrefetch(self, prefetch: bool = True) -> None:
        """``TTree::SetClusterPrefetch``: toggle cluster prefetching hint."""
        self._cluster_prefetch = bool(prefetch)

    def GetClusterIterator(self, firstentry: int = 0) -> TClusterIterator:
        """``TTree::GetClusterIterator(firstentry)``: iterate basket/cluster entry boundaries."""
        return TClusterIterator(self, int(firstentry))

    def SetMaxVirtualSize(self, maxVirtualSize: int = 0) -> None:
        """``SetMaxVirtualSize``: how much of a branch's baskets a read keeps in memory.

        ROOT drops each basket once the entry it held is read, keeping the cluster being
        read when cluster prefetching is on, and a negative size keeps that many clusters
        before it as well: what ``TBranch::GetListOfBaskets`` then answers.
        """
        self._max_virtual_size = int(maxVirtualSize)

    def SetImplicitMT(self, enabled: bool = True) -> None:
        """``TTree::SetImplicitMT``: whether this tree's entries may be filled by many threads.

        ROOT keeps the flag on the tree and hands it to each branch as the branch is made,
        so that a program can ask a tree it is filling whether it is running threaded. What
        is read here is the same flag: a branch is filled by this kit's own code either way.
        """
        self._implicit_mt = bool(enabled)

    def GetImplicitMT(self) -> bool:
        """``TTree::GetImplicitMT``: as ``SetImplicitMT`` left it, or as the tree was made."""
        return bool(self._implicit_mt)

    def GetMaxVirtualSize(self) -> int:
        return int(self._max_virtual_size)

    def _reader_branch(self, name: str) -> Any:
        """The reader's own branch of this name, or ``None`` for one it does not read.

        A branch of several leaves is read once per leaf - ``branch.leaf`` - and all of
        them are the one branch's record.
        """
        for branch in getattr(self._backing(), "branches", {}).values():
            if branch.record.name == name:
                return branch
        return None

    def _reader_record(self, name: str) -> Any:
        """The file's record of this branch - where its baskets are and how long each is."""
        branch = self._reader_branch(name)
        return None if branch is None else branch.record

    def _leaf_by_path(self, name: str) -> Any:
        """The leaf a dotted name leads to, as ``TTree::SearchBranchWithCompositeName`` finds one.

        ROOT names a leaf of a split object by the branches above it - ``GetLeaf("c.a")`` and
        ``GetLeaf("a")`` answer the same leaf, which is what ``ColumnWithSimpleStruct`` asks
        (ROOT-10942) - so a name with a branch's name in front of the leaf's is looked for
        down every branch of the tree. A branch of a file names its children by their whole
        path already (``topbranch.fCoordinates.fX``), so the prefix goes in front only where
        the child does not carry it, and the leaf's own name comes last either way.
        """
        for top in self._layout():
            for branch in top.walk():
                prefix = _branch_path(branch, top)
                for leaf in branch.leaves:
                    if name in (prefix, f"{prefix}.{leaf.name}"):
                        return leaf
        return None


def _branch_path(branch: Any, top: Any) -> str:
    """The name a leaf of ``branch`` carries in front of its own: its path in the tree.

    A branch under a split object is named for its own member alone in a tree made here
    (``a`` under ``c``) and by its whole path in one read from a file (``c.a``), so the top
    branch's name goes in front of it only where it is not there already.
    """
    name = str(branch.name).rstrip(".")
    above = str(top.name).rstrip(".")
    if branch is top or not above or name.startswith(f"{above}."):
        return name
    return f"{above}.{name}"


class TClusterIterator:
    """``TTree::TClusterIterator``: steps through a tree's cluster entry boundaries."""

    def __init__(self, tree: Any, firstentry: int = 0) -> None:
        self._tree = tree
        self._total = int(tree.GetEntries())
        self._boundaries = _cluster_boundaries(tree, self._total)
        self._pos = 0
        while self._pos < len(self._boundaries) and self._boundaries[self._pos] < firstentry:
            self._pos += 1
        self._start = -1
        self._next = self._peek_next()

    def _peek_next(self) -> int:
        return self._boundaries[self._pos] if self._pos < len(self._boundaries) else self._total

    def Next(self) -> int:
        """Advance to the next cluster and return its starting entry (or total entries at end)."""
        if self._pos >= len(self._boundaries):
            self._start = self._total
            self._next = self._total
            return self._total
        self._start = self._boundaries[self._pos]
        self._pos += 1
        self._next = self._peek_next()
        return self._start

    __call__ = Next

    def GetStartEntry(self) -> int:
        return self._start

    def GetNextEntry(self) -> int:
        return self._next


def _cluster_boundaries(tree: Any, total: int) -> list[int]:
    """Extract sorted unique cluster start entries for ``tree``."""
    if total <= 0:
        return []
    source = getattr(tree, "_source", None)
    starts = _basket_starts(source) if source is not None else []
    if starts:
        return starts
    autoflush = int(getattr(tree, "_auto_flush", 0) or 0)
    if autoflush > 0:
        return list(range(0, total, autoflush))
    return [0]


def _basket_starts(source: Any) -> list[int]:
    """Every cluster's first entry, as the file recorded them - the last cluster's too.

    ``fClusterRangeEnd`` ends each cluster ``FlushBaskets`` marked but the last, whose end
    is the tree's own entry count: a tree flushed every ten entries holds clusters from 0,
    10, 20 and so on, and :class:`Clustering.ranges` walks them the way ROOT's
    ``TTree::TClusterIterator`` does, from the ends and their sizes, or from ``fAutoFlush``
    where the tree recorded none.
    """
    clustering = getattr(source, "clustering", None)
    ranges = getattr(clustering, "ranges", None)
    if ranges is None:
        return []
    return [start for start, _stop in ranges()]


def _first_tree(source: Any) -> Any:
    """The tree whose branches stand for all of them: the first file's, for a chain."""
    return source.tree(0) if hasattr(source, "spans") else source


def _file_read_from(source: Any) -> Any:
    """The ``TFile`` a tree read from a file was read by, or ``None`` for one not in one.

    A tree read from a file keeps the reader of the file itself, not the ``TFile`` a script
    holds, and ROOT's ``TTree::GetCurrentFile`` answers that ``TFile``: the one ``gROOT``
    lists whose reader this is.
    """
    if source is None:
        return None
    from ..core.troot import gROOT

    for held in gROOT.GetListOfFiles():
        if getattr(held, "_reading", None) is source:
            return held
    return None
