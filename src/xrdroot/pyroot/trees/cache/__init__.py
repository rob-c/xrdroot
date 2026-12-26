"""``TTreeCache`` and ``TTreePerfStats``: ROOT's read cache over a tree's baskets, and what
the reads it saves really cost.

xrdroot reads a tree a basket at a time - the block of entries one branch keeps together -
and every basket is a read of the file, so walking a tree of five branches costs five reads
per cluster of entries even though the branches' baskets were written next to each other.
ROOT's answer is ``TTreeCache``: the baskets of the branches being used for a whole cluster
are fetched together, before they are asked for, and the reads after that one are served
from memory. A cache here does exactly that over :mod:`xrdroot`'s own reader - the basket a
read asks for is not fetched alone but with every cached branch's basket of the same
cluster, in one call to the file, and each of those baskets then comes back from memory
when its turn comes. :class:`TTreePerfStats` counts those calls, so that what a loop costs
in reads can be printed rather than guessed at.

The cache is made by ``TTree::SetCacheSize`` and driven by its kin - ``AddBranchToCache``,
``DropBranchFromCache``, ``SetCacheEntryRange`` and ``StopCacheLearningPhase`` in
:mod:`.tree` - and one may be made directly, as ROOT's own ``new TTreeCache(tree, size)``.

Two things differ from ROOT, both said here rather than left to be discovered. A basket of
a branch whose baskets ROOT wrote to a file of their own (``TBranch::SetFile``) is not
cached: its bytes are in another file, read through that file's own source. And the cache
prefetches during the learning phase as well as after it: every branch added is prefetched
from the first read, and stopping the learning phase narrows that to the branches actually
read, which is what ROOT learns in its hundred entries.
"""

from __future__ import annotations

import fnmatch
import struct
import time
from bisect import bisect_right
from typing import Any, TypeAlias

import numpy as np

from ....compression import decompress
from ....cppstd.buffers import CharBuffer
from ....objects import DEFAULT_CACHE
from ...core.compressions import _unzip_header_fields
from ...core.messages import Error, message
from .._base import ListOf, _TObjectLike

__all__ = ["TTreeCache", "TTreeCacheUnzip", "TTreePerfStats"]

#: ``TTreeCache::fgLearnEntries``: the entries a cache watches before it decides which of its
#: branches are worth prefetching, unless ``SetLearnEntries`` says otherwise.
LEARN_ENTRIES = 100

#: One basket a read brings home: the record that owns it, where it starts and how long it is.
_Basket: TypeAlias = tuple[Any, int, int]


class _Reads:
    """Every read a tree's file has served, and what it brought.

    One of these belongs to a tree (see :func:`reads_of`), so that a cache counting its own
    prefetches and a ``TTreePerfStats`` counting from the outside read the same numbers, in
    the order the reads happened: a performance statistic is a graph of the reads against the
    entry being read at the time.
    """

    __slots__ = ("calls", "bytes", "events", "tree")

    def __init__(self, tree: Any = None) -> None:
        self.calls = 0
        self.bytes = 0
        #: One ``(entry, offset, bytes)`` per read, in the order the file served them.
        self.events: list[tuple[int, int, int]] = []
        self.tree = tree

    def add(self, offset: int, size: int) -> None:
        """One read of ``size`` bytes from ``offset``, now."""
        self.calls += 1
        self.bytes += int(size)
        reading = self.tree
        asking = getattr(reading, "GetReadEntry", None)
        entry = -1 if asking is None else int(asking())
        self.events.append((entry, int(offset), int(size)))


def reads_of(tree: Any) -> _Reads:
    """The reads of ``tree``'s file, made on the first asking and kept with the tree."""
    held = getattr(tree, "_reads", None)
    if held is None:
        held = _Reads(tree)
        tree._reads = held
    return held


class _CountedSource:
    """A branch's source with every read of it counted, and nothing else changed.

    What a branch reads through is its source's ``read``, so a wrapper here sees each basket
    that is really fetched - the cache's prefetches and the plain reads a miss makes alike -
    which is what makes the count a count of reads rather than of baskets asked for.
    """

    __slots__ = ("_inner", "_reads")

    def __init__(self, inner: Any, reads: _Reads) -> None:
        self._inner = inner
        self._reads = reads

    @property
    def name(self) -> str:
        return str(self._inner.name)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def _fetch(self, offset: int, size: int) -> bytes:
        """The bytes the file holds there, counted as the one read they took."""
        data: bytes = self._inner.read(offset, size)
        self._reads.add(offset, size)
        return data

    def read(self, offset: int, size: int) -> bytes:
        return self._fetch(offset, size)

    def stream(self) -> None:
        """No streaming: what is read ahead on other connections could not be counted."""

    def window(self, offset: int, size: int, span: int) -> bytes:
        """A window of the file, as a network source serves one: read by that source."""
        return self._inner.window(offset, size, span)  # type: ignore[no-any-return]


def counted(branch: Any, reads: _Reads) -> _CountedSource:
    """``branch``'s source with its reads counted, wrapping it only once."""
    held = branch._source
    if isinstance(held, _CachedSource):
        held = held._inner
    if isinstance(held, _CountedSource):
        return held
    made = _CountedSource(held, reads)
    branch._source = made
    return made


class _CachedSource(_CountedSource):
    """One branch's source, served out of the cache when its basket is home already."""

    __slots__ = ("_cache", "_branch", "_plan")

    def __init__(self, cache: TTreeCache, branch: Any, plan: _Plan, inner: _CountedSource) -> None:
        super().__init__(inner, inner._reads)
        self._cache = cache
        self._branch = branch
        self._plan = plan

    def read(self, offset: int, size: int) -> bytes:
        return self._cache.served(self, offset, size)

    def _fetch(self, offset: int, size: int) -> bytes:
        """The bytes from the file, counted once - by the source this one wraps."""
        fetched: bytes = self._inner._fetch(offset, size)
        return fetched


class _Plan:
    """Where one tree's cached baskets lie: how the entries fall into clusters, and which
    baskets a read of one basket brings home.

    A branch's basket holds a run of entries, and every cached branch writes its baskets as
    a cluster is flushed - so the baskets of one cluster lie next to one another in the file,
    whichever branch made them, and one read of the run between the first of them and the
    last brings the whole cluster home.
    """

    __slots__ = ("ranges", "records", "seeks", "starts")

    def __init__(self, tree: Any, records: list[Any]) -> None:
        self.ranges = tree.clustering.ranges()
        self.starts = [start for start, _ in self.ranges]
        self.records = records
        self.seeks: dict[int, dict[int, int]] = {}

    def cluster(self, entry: int) -> tuple[int, int] | None:
        """The first entry and the entry after the last of the cluster ``entry`` is in."""
        if not self.ranges:
            return None
        at = max(bisect_right(self.starts, int(entry)) - 1, 0)
        return self.ranges[at]  # type: ignore[no-any-return]

    def index_of(self, record: Any, offset: int) -> int | None:
        """Which basket of ``record`` the bytes at ``offset`` are, if they are one of its."""
        found = self.seeks.get(id(record))
        if found is None:
            found = self.seeks[id(record)] = {
                int(seek): at for at, seek in enumerate(record.basket_seek)
            }
        return found.get(int(offset))

    def group(
        self, branch: Any, offset: int, low: int, high: int, wanted: Any
    ) -> list[_Basket] | None:
        """The baskets one read brings home with the one at ``offset`` of ``branch``.

        ``None`` says no read of the cache's can bring this basket: it is outside the entry
        range the cache was given, or the branch keeps no place of its own in the file to
        read it from. Each basket is named with the record it belongs to, because one read
        of the file brings home the baskets of several branches.
        """
        found = self._span_of(branch.record, offset, low, high)
        if found is None:
            return None
        runs = self._over(found, wanted)
        return runs or None

    def _span_of(
        self, record: Any, offset: int, low: int, high: int
    ) -> tuple[int, int] | None:
        """The entries of the cluster the basket at ``offset`` is in, when it may be taken."""
        index = self.index_of(record, offset)
        if index is None or index >= len(record.basket_entry):
            return None
        found = self.cluster(record.basket_entry[index])
        if found is None:
            return None
        return None if found[1] <= low or found[0] >= high else found

    def _over(self, found: tuple[int, int], wanted: Any) -> list[_Basket]:
        """Every basket of the records wanted that holds an entry of this cluster."""
        runs: list[_Basket] = []
        for record in self.records:
            if wanted is not None and record not in wanted:
                continue
            runs.extend(self._touched(record, found[0], found[1]))
        return runs

    def _touched(self, record: Any, start: int, stop: int) -> list[_Basket]:
        """The baskets of ``record`` holding any of the entries ``[start, stop)``."""
        entries = record.basket_entry
        count = min(len(entries), len(record.basket_seek), len(record.basket_bytes))
        at = max(bisect_right(entries, start) - 1, 0)
        found: list[_Basket] = []
        while at < count and entries[at] < stop:
            if _in_file(record, at):
                found.append((record, int(record.basket_seek[at]), int(record.basket_bytes[at])))
            at += 1
        return found


def _span(runs: list[_Basket]) -> int:
    """The bytes one read of these baskets asks the file for: first basket to last."""
    start = min(seek for _, seek, _ in runs)
    return max(seek + count for _, seek, count in runs) - start


def _in_file(record: Any, at: int) -> bool:
    """Is this basket's own record out in the file, and so read by its seek point?"""
    inline = at < len(record.baskets) and record.baskets[at] is not None
    return not inline and int(record.basket_bytes[at]) > 0


def prefetchable(branch: Any) -> bool:
    """Is this a branch whose baskets the cache can bring home?

    A split object's own branch holds no baskets - its members' branches do - and a branch
    whose baskets ROOT wrote into a file of their own is read through that file's source,
    which this cache does not wrap.
    """
    record = getattr(branch, "record", None)
    return bool(record is not None and record.basket_seek and not record.file_name)


def trees_of(tree: Any) -> list[Any]:
    """The xrdroot trees a tree here reads: its own, or a chain's one for each file.

    A tree being filled reads nothing from a file - what it holds is in memory - so it is
    none of them, and a cache over one does nothing at all.
    """
    if tree is None or getattr(tree, "_store", None) is not None:
        return []
    backing = tree._backing()
    if hasattr(backing, "spans"):
        return [backing.tree(index) for index in range(len(backing.files))]
    return [backing]


def _rate(size: Any, seconds: float) -> float:
    """``size`` a second, or an infinity where nothing was measured, as ROOT prints it."""
    return float("inf") if seconds <= 0 else float(size) / seconds


def matches(tree: Any, info: Any, pattern: str) -> bool:
    """Does the branch ``info`` answer to ``pattern`` - by its name, or its long one, or all?"""
    if pattern in ("", "*"):
        return True
    longname = f"{tree.GetName()}.{info.name}"
    return fnmatch.fnmatchcase(info.name, pattern) or fnmatch.fnmatchcase(longname, pattern)


class TTreeCache(_TObjectLike):
    """``TTreeCache``: the baskets of the branches it was given, brought home a cluster at a time.

        >>> cache = TTreeCache(tree, 1_000_000)      # doctest: +SKIP
        >>> cache.AddBranch("*")
        >>> cache.GetCachedBranches().GetEntries()   # doctest: +SKIP
        2

    Made by ``tree.SetCacheSize(size)``, which is how ROOT's own is made, or directly as
    ``TTreeCache(tree, size)``: either way the file is told - ``TFile::GetCacheRead(tree)``
    answers this cache - and every branch is cached until one is dropped.
    """

    _classname = "TTreeCache"

    #: ``TTreeCache::fgLearnEntries``, which ``TTree::SetCacheLearnEntries`` sets.
    _learn_entries = LEARN_ENTRIES

    def __init__(self, tree: Any = None, bufsize: int = 0) -> None:
        super().__init__("TTreeCache", "")
        self._tree = None
        self._buffer_size = int(bufsize) if int(bufsize) > 0 else DEFAULT_CACHE
        #: The branches of the cache, by the names ``GetCachedBranches`` hands back.
        self._infos: list[str] = []
        #: The columns their leaves are read as, which is what a wrapper is put on.
        self._columns: list[str] = []
        #: Each xrdroot branch given a wrapper, with the wrapper, to be taken off again.
        self._installed: list[tuple[Any, _CachedSource]] = []
        self._reads: _Reads | None = None
        #: The baskets held, by their seek point, the order they were taken in, and how
        #: many bytes they are all told.
        self._blocks: dict[tuple[Any, int], bytes] = {}
        self._order: list[tuple[Any, int]] = []
        self._kept = 0
        self._hit = self._miss = self._prefetched = 0
        self._bytes = 0
        self._optimize_misses = False
        self._miss_ok = self._miss_pref = self._miss_miss = 0
        self._miss_clusters: set[int] = set()
        self._miss_learned = False
        #: The branches read while learning, and the ones a read brings baskets home for.
        self._used: set[Any] = set()
        self._prefetch: set[Any] | None = None
        self._learning = True
        self._manual = False
        self._enabled = True
        self._entry_min = 0
        self._entry_max = 1 << 62
        if tree is not None:
            self._attach(tree)
            self.AddBranch("*")

    def __repr__(self) -> str:
        return f"<TTreeCache over {self._tree!r} with {len(self._infos)} branches>"

    # -- the tree and its file ------------------------------------------------------------

    def _attach(self, tree: Any) -> None:
        """Take on ``tree``: its reads counted, its file told, its entries spanned."""
        self._tree = tree
        self._reads = reads_of(tree)
        self._entry_min = 0
        self._entry_max = max(int(tree.GetEntries()), 1)
        self._learning = True
        tree._cache = self
        tree._cache_size = self._buffer_size
        file = tree.GetCurrentFile()
        if file is not None:
            file.SetCacheRead(self, tree)

    def GetTree(self) -> Any:
        return self._tree

    def GetFile(self) -> Any:
        return None if self._tree is None else self._tree.GetCurrentFile()

    def UpdateBranches(self, tree: Any) -> None:
        """Read ``tree`` from now on, the branches cached here being the ones it has too.

        ROOT calls this as a chain moves from one file's tree to the next, so that the
        branches learnt on the first are the ones cached in the rest.
        """
        if tree is None or tree is self._tree:
            return
        self._attach(tree)
        self._install()

    # -- what is cached -------------------------------------------------------------------

    def _matching(self, pattern: str) -> list[Any]:
        """The branches of the tree that answer to ``pattern``."""
        if self._tree is None:
            return []
        return [info for info in self._tree._layout() if matches(self._tree, info, pattern)]

    def AddBranch(self, name: str, subbranches: bool = False) -> int:
        """Cache ``name``'s baskets - a name, a wildcard, or ``"*"`` for every branch.

        0 when they are cached, -1 for a name the tree has no branch of, as ROOT answers.
        """
        infos = self._matching(str(name))
        if not infos:
            message("Error", "TTreeCache::AddBranch", "unknown branch -> %s", name)
            return -1
        taken = [each for info in infos for each in (info.walk() if subbranches else [info])]
        for info in taken:
            self._take(info)
        self._install()
        return 0

    def _take(self, info: Any) -> None:
        """Cache one branch: its name, and the columns its leaves - or its members' - read as."""
        if info.name not in self._infos:
            self._infos.append(info.name)
        self._rebuild()

    def _rebuild(self) -> None:
        """Work out the columns of the cached branches: what a wrapper is put on, in order.

        A branch that holds only the branches under it - a split object - keeps no column of
        its own, so caching it caches the columns it is made of.
        """
        self._columns = []
        if self._tree is None:
            return
        for info in self._tree._layout():
            if info.name not in self._infos:
                continue
            for each in info.walk():
                for leaf in each.leaves:
                    if leaf.column not in self._columns:
                        self._columns.append(leaf.column)

    def DropBranch(self, name: str, subbranches: bool = False) -> int:
        """Take ``name``'s baskets out of the cache again; -1 for a name there is no branch of."""
        infos = self._matching(str(name))
        if not infos:
            message("Error", "TTreeCache::DropBranch", "unknown branch -> %s", name)
            return -1
        dropped = {each.name for info in infos for each in (info.walk() if subbranches else [info])}
        self._infos = [name for name in self._infos if name not in dropped]
        self._rebuild()
        self._install()
        return 0

    def GetCachedBranches(self) -> ListOf:
        """The branches cached, as ``TBranch``s in the order they were added."""
        if self._tree is None:
            return ListOf()
        found = [self._tree.GetBranch(name) for name in self._infos]
        return ListOf(branch for branch in found if branch is not None)

    def IsEnabled(self) -> bool:
        return self._enabled

    def Disable(self) -> None:
        self._enabled = False

    def Enable(self) -> None:
        self._enabled = True

    # -- the wrappers on the branches ------------------------------------------------------

    def _install(self) -> None:
        """Put a prefetching source on every cached branch, and none on any other."""
        self._uninstall()
        reads = self._reads or _Reads()
        self._reads = reads
        for held in trees_of(self._tree):
            self._install_in(held, reads)
        self._prefetch = {branch.record for branch, _ in self._installed}

    def _install_in(self, held: Any, reads: _Reads) -> None:
        """Wrap the cached columns of one tree read here, and plan its clusters' baskets."""
        wanted = [
            branch for branch in (held.branches.get(column) for column in self._columns)
            if prefetchable(branch)
        ]  # fmt: skip
        if not wanted:
            return
        plan = _Plan(held, [branch.record for branch in wanted])
        for branch in wanted:
            wrapper = _CachedSource(self, branch, plan, counted(branch, reads))
            branch._source = wrapper
            self._installed.append((branch, wrapper))

    def _uninstall(self) -> None:
        """Take every wrapper off again, putting back the source it wrapped."""
        for branch, wrapper in self._installed:
            if branch._source is wrapper:
                branch._source = wrapper._inner
        self._installed = []
        self._prefetch = None

    # -- the buffer -----------------------------------------------------------------------

    def GetBufferSize(self) -> int:
        return self._buffer_size

    def SetBufferSize(self, buffersize: int) -> int:
        """How many bytes of baskets to keep: 0 when that is the size it already had, 1 when
        it changed - as ``TFileCacheRead::SetBufferSize`` answers."""
        size = int(buffersize)
        if size <= 0:
            return -1
        previous, self._buffer_size = self._buffer_size, size
        self._make_room(0)
        return 0 if previous == size else 1

    def ResetCache(self) -> None:
        """Forget every basket held, so that the next read fetches again."""
        self._blocks = {}
        self._order = []
        self._kept = 0

    def _make_room(self, size: int) -> None:
        """Drop the oldest baskets until ``size`` more bytes fit in the buffer."""
        while self._order and self._kept + size > self._buffer_size:
            self._kept -= len(self._blocks.pop(self._order.pop(0), b""))

    def _keep(self, runs: list[_Basket], raw: bytes, start: int) -> None:
        """Keep each basket of ``runs``, cut out of the bytes a read of the run brought.

        A basket is kept against its own branch's record as well as its seek point: two
        files of a chain put their first basket at the same place in themselves, and one
        file's bytes served for the other's would be a basket of the wrong tree.
        """
        for record, seek, count in runs:
            held = (record, seek)
            self._blocks[held] = raw[seek - start : seek - start + count]
            self._order.append(held)
            self._kept += count

    # -- reading through it ---------------------------------------------------------------

    def served(self, source: _CachedSource, offset: int, size: int) -> bytes:
        """The bytes at ``offset`` of ``source``'s branch, out of memory when they are home."""
        record = source._branch.record
        held = self._blocks.get((record, int(offset)))
        if held is not None and len(held) >= size:
            self._hit += 1
            self._used.add(source._branch)
            return held[:size]
        runs = self._runs(source, offset)
        if runs is None:
            self._miss += 1
            self._bytes += size
            return source._fetch(offset, size)
        self._fetch_runs(source, runs)
        self._hit += 1
        self._used.add(source._branch)
        return self._blocks[(record, int(offset))][:size]

    def _runs(self, source: _CachedSource, offset: int) -> list[_Basket] | None:
        """The baskets to bring home, or ``None`` when this read cannot be served from the
        cache - turned off, outside the entry range, or a cluster larger than the buffer."""
        if not self._enabled:
            return None
        self._stop_watching(int(self._tree.GetReadEntry()) if self._tree is not None else -1)
        runs = source._plan.group(
            source._branch, offset, self._entry_min, self._entry_max, self._prefetch
        )
        if runs is None:
            return None
        return None if _span(runs) > self._buffer_size else runs

    def _fetch_runs(self, source: _CachedSource, runs: list[_Basket]) -> None:
        """One read of the run from the first basket to the last, kept basket by basket."""
        start = min(seek for _, seek, _ in runs)
        size = _span(runs)
        self._make_room(size)
        raw = source._fetch(start, size)
        self._keep(runs, raw, start)
        self._prefetched += len(runs)
        self._bytes += size

    def FillBuffer(self) -> bool:
        """Bring the cached branches' baskets for the cluster now being read home, in one read.

        ``True`` when it fetched anything: ``False`` for a cache with no branch, a read
        outside the entry range, or a cluster whose baskets are home already.
        """
        tree = self._tree
        if tree is None or not self._installed:
            return False
        self._stop_watching(int(tree.GetReadEntry()))
        entry = max(int(tree.GetReadEntry()), self._entry_min)
        return self.prefetch(self._installed[0][1], entry)

    def _entry_read(self, entry: int) -> None:
        """The tree is about to read ``entry``: past the watched ones the learning phase ends.

        ROOT ends it from ``TTree::GetEntry``, which knows the entry even when every basket
        of it is home already and the file is not asked for anything at all.
        """
        idx = int(entry)
        self._stop_watching(idx)
        if self._optimize_misses:
            self._record_miss_cache(idx)
        if not self._installed and self._enabled and not self._entry_min <= idx < self._entry_max:
            self._miss += 1

    def _cluster_index(self, entry: int) -> int:
        """Zero-based cluster index containing ``entry`` for in-memory or file-backed trees."""
        store = getattr(self._tree, "_store", None)
        if store is not None:
            return sum(1 for boundary in store.clusters if entry >= boundary)
        if self._installed:
            plan = self._installed[0][1]._plan
            return max(0, bisect_right(plan.starts, entry) - 1)
        return 0

    def _record_miss_cache(self, entry: int) -> None:
        """Track miss-cache basket prefetches and hits when ``SetOptimizeMisses(True)`` is on."""
        if self._tree is None:
            return
        cluster = self._cluster_index(entry)
        if cluster in self._miss_clusters:
            return
        self._miss_clusters.add(cluster)
        cols = list(self._tree._columns())
        active = sum(1 for col in cols if self._tree._active(col))
        if not active:
            return
        fetched = len(cols) if not self._miss_learned else active
        self._miss_learned = True
        self._miss_pref += fetched
        self._miss_ok += active

    def _prefetch_entry(self, entry: int) -> None:
        """Prefetch the cluster holding ``entry`` into the cache buffer."""
        if not self._enabled or not self._installed or self._tree is None:
            return
        if hasattr(self._tree, "_home"):
            tree_num, local = self._tree._home(int(entry))
            backing = self._tree._backing().tree(tree_num)
            for branch, wrapper in self._installed:
                if branch in backing.branches.values():
                    self.prefetch(wrapper, local)
                    return
        else:
            self.prefetch(self._installed[0][1], int(entry))

    def ReadBuffer(self, buf: Any, pos: int, length: int) -> int:
        """``TTreeCache::ReadBuffer``: serve ``[pos, pos + length)`` from cache (1=hit, 0=miss)."""
        start, size = int(pos), int(length)
        for (_, seek), raw in self._blocks.items():
            if seek <= start and start + size <= seek + len(raw):
                if buf is not None and buf != 0 and hasattr(buf, "__setitem__"):
                    offset = start - seek
                    buf[:size] = raw[offset : offset + size]
                return 1
        return 0

    def SetOptimizeMisses(self, opt: bool = True) -> None:
        """``SetOptimizeMisses``: enable or disable the secondary miss cache."""
        self._optimize_misses = bool(opt)
        if not self._optimize_misses:
            self._miss_clusters.clear()
            self._miss_learned = False

    def GetOptimizeMisses(self) -> bool:
        """``GetOptimizeMisses``: whether the secondary miss cache is enabled."""
        return self._optimize_misses

    def GetMissEfficiency(self) -> float:
        """``GetMissEfficiency``: baskets used from the miss cache over baskets it fetched."""
        if not self._miss_pref:
            return 0.0
        return float(self._miss_ok) / float(self._miss_pref)

    def GetMissEfficiencyRel(self) -> float:
        """``GetMissEfficiencyRel``: share of miss-cache lookups served from the miss cache."""
        seen = self._miss_ok + self._miss_miss
        if not seen:
            return 0.0
        return float(self._miss_ok) / float(seen)

    def _stop_watching(self, entry: int) -> None:
        """Stop the learning phase once an entry past the ones it watches is read, as ROOT does."""
        if self._learning and entry >= self._entry_min + TTreeCache._learn_entries:
            self.StopLearningPhase()

    def prefetch(self, source: _CachedSource, entry: int) -> bool:
        """Bring home the baskets of ``source``'s plan for ``entry``, if they are not home."""
        found = source._plan.cluster(entry)
        if found is None or not self._entry_min <= entry < self._entry_max:
            return False
        runs = self._wanted(source._plan, found)
        if not runs or all(self._home(record, seek, count) for record, seek, count in runs):
            return False
        self._fetch_runs(source, runs)
        return True

    def _wanted(self, plan: _Plan, found: tuple[int, int]) -> list[_Basket]:
        """The baskets of a cluster's entries that a read brings home, over the records wanted."""
        runs: list[_Basket] = []
        for record in plan.records:
            if self._prefetch is None or record in self._prefetch:
                runs.extend(plan._touched(record, found[0], found[1]))
        return runs

    def _home(self, record: Any, seek: int, count: int) -> bool:
        """Is this basket's whole record held already?"""
        held = self._blocks.get((record, seek))
        return held is not None and len(held) >= count

    # -- the entry range and the learning phase --------------------------------------------

    def SetEntryRange(self, emin: int, emax: int) -> None:
        """Cache the baskets of the entries ``emin`` to ``emax``, and fetch no other.

        A range that begins somewhere else starts the learning phase again, as ROOT's does
        when the user has not stopped it by hand.
        """
        previous, self._entry_min = self._entry_min, int(emin)
        self._entry_max = int(emax) + 1
        if self._learning and not self._manual and self._entry_min != previous:
            self.StartLearningPhase()
        self.ResetCache()

    def GetEntryMin(self) -> int:
        return self._entry_min

    def GetEntryMax(self) -> int:
        return self._entry_max - 1

    def IsLearning(self) -> bool:
        return self._learning

    def StartLearningPhase(self) -> None:
        """Watch which branches are read again, from the beginning of the entry range."""
        self._learning = True
        self._manual = False
        self._used = set()
        self._prefetch = {branch.record for branch, _ in self._installed}
        self.ResetCache()

    def StopLearningPhase(self) -> None:
        """Prefetch for the branches read so far, and no others - what ROOT learns by watching.

        The baskets already home stay home: only which branches are prefetched changes.
        """
        self._learning = False
        self._manual = True
        if self._used:
            self._prefetch = {branch.record for branch in self._used}

    @staticmethod
    def SetLearnEntries(n: int = 10) -> None:
        """How many entries a cache watches before it settles on its branches; at least one."""
        TTreeCache._learn_entries = max(int(n), 1)

    @staticmethod
    def GetLearnEntries() -> int:
        return TTreeCache._learn_entries

    # -- what it cost ---------------------------------------------------------------------

    def GetEfficiency(self) -> float:
        """The baskets found in the cache over the baskets it fetched, as ROOT works it out."""
        if not self._prefetched:
            return 0.0
        return float(self._hit) / float(self._prefetched)

    def GetEfficiencyRel(self) -> float:
        """Every basket read since the cache was made, found or not: the share of them in it."""
        seen = self._hit + self._miss
        if not seen:
            return 0.0
        return float(self._hit) / float(seen)

    def GetNoCacheReadCalls(self) -> int:
        """The reads the cache did not serve, which its branches made straight from the file."""
        return self._miss

    def GetBytesRead(self) -> int:
        """Every byte the file was asked for through this cache, prefetched bytes and all."""
        return self._bytes

    def Print(self, option: str = "") -> None:
        """``TTreeCache::Print``: the branches, the efficiencies and the learning phase's size."""
        tree = self._tree
        file = self.GetFile()
        print(
            f"******TreeCache statistics for tree: {tree.GetName() if tree else 'no tree set'} "
            f"in file: {file.GetName() if file else 'no file set'} ******"
        )
        if not self._infos:
            return
        print(f"Number of branches in the cache ...: {len(self._infos)}")
        print(f"Cache Efficiency ..................: {self.GetEfficiency():f}")
        print(f"Cache Efficiency Rel...............: {self.GetEfficiencyRel():f}")
        print(f"Secondary Efficiency ..............: {self.GetMissEfficiency():f}")
        print(f"Secondary Efficiency Rel ..........: {self.GetMissEfficiencyRel():f}")
        print(f"Learn entries......................: {TTreeCache.GetLearnEntries()}")
        lowered = str(option or "").lower()
        if "cachedbranches" in lowered:
            print("Cached branches....................:")
            for branch in self.GetCachedBranches():
                print(f"Branch name........................: {branch.GetName()}")


class TTreeCacheUnzip(TTreeCache):
    """``TTreeCacheUnzip``: a basket's blocks inflated into a fresh buffer."""

    _classname = "TTreeCacheUnzip"

    def __init__(self, tree: Any = None, bufsize: int = 0) -> None:
        super().__init__(tree, bufsize)

    def UnzipBuffer(self, dest: Any, src: Any) -> int:
        """``UnzipBuffer``: inflate the record ``src`` points at into ``*dest``, or -1.

        ``dest`` is a pointer variable (a ``Cell``), and unzipping a compressed record
        allocates the buffer it writes the key header and the uncompressed object into.
        """
        raw = _slice_bytes(src, 16)
        front = struct.unpack(">ihiih", raw)
        nbytes, objlen, keylen = int(front[0]), int(front[2]), int(front[4])
        if not objlen:
            objlen = nbytes - keylen
        remain = nbytes - keylen
        alloc = not dest.value
        if alloc and objlen > remain:
            header = _unzip_header_fields(_slice_bytes(src[keylen:], 9))
            if header is None:
                self._failed(nbytes, keylen, objlen, 0, 0, 0, 0)
                return -1
            dest.value = CharBuffer(keylen + objlen)
        if objlen > remain:
            payload = _slice_bytes(src[keylen:], remain)
            data, nin, nbuf = _inflate(payload, remain, objlen)
            if data is None:
                self._failed(nbytes, keylen, objlen, 0, 0, nin, nbuf)
                if alloc:
                    dest.value = None
                return -1
            dest.value[:keylen] = np.frombuffer(_slice_bytes(src, keylen), dtype=np.int8)
            dest.value[keylen : keylen + objlen] = np.frombuffer(data, dtype=np.int8)
            return keylen + objlen
        raw_all = _slice_bytes(src, keylen + objlen)
        if alloc:
            dest.value = CharBuffer(keylen + objlen)
        dest.value[: keylen + objlen] = np.frombuffer(raw_all, dtype=np.int8)
        return keylen + objlen

    def _failed(self, nbytes: int, keylen: int, objlen: int, noutot: int, nout: int,
                nin: int, nbuf: int) -> None:  # fmt: skip
        Error(
            "TTreeCacheUnzip::UnzipBuffer",
            "nbytes = %d, keylen = %d, objlen = %d, noutot = %d, nout=%d, nin=%d, nbuf=%d",
            nbytes,
            keylen,
            objlen,
            noutot,
            nout,
            nin,
            nbuf,
        )


def _slice_bytes(src: Any, length: int) -> bytes:
    """``length`` bytes from a char pointer, a ``CharBuffer`` slice or an ``ItemRef``."""
    return bytes(np.asarray(src[:length], dtype=np.uint8).tobytes())


def _inflate(payload: bytes, remain: int, objlen: int) -> tuple[bytes | None, int, int]:
    """The uncompressed object, the source size and the target size the first header says."""
    if len(payload) < 9:
        return None, 0, 0
    header = _unzip_header_fields(payload[:9])
    if header is None:
        return None, 0, 0
    nin, nbuf = header
    if nin > remain or nbuf > objlen:
        return None, nin, nbuf
    try:
        return decompress(payload, objlen), nin, nbuf
    except Exception:
        return None, nin, nbuf


class TTreePerfStats(_TObjectLike):
    """``TTreePerfStats``: what reading a tree's file cost, counted as the reads happen.

        >>> ps = TTreePerfStats("ioperf", tree)      # doctest: +SKIP
        >>> for entry in range(tree.GetEntries()):   # doctest: +SKIP
        ...     tree.GetEntry(entry)
        >>> ps.Print()                               # doctest: +SKIP
        >>> ps.GetReadCalls()                        # doctest: +SKIP
        15

    It counts the reads the file served while it was watching, which is what a cache is
    meant to bring down, and ``SaveAs`` writes them into a file as the ``TGraph`` ROOT draws
    them from: one point per read, the entry being read against the bytes the read began at.
    """

    _classname = "TTreePerfStats"

    def __init__(self, name: Any = "", tree: Any = None) -> None:
        super().__init__(str(name), "")
        self._warn_implicit_mt()
        self._tree = tree
        self._reads: _Reads | None = None
        self._base = (0, 0, 0)
        self._started = time.perf_counter()
        self._cpu_started = time.process_time()
        #: Time spent in the file's own reads, which a local file here cannot see apart from
        #: the rest: ROOT times each read through ``TFile::ReadBuffer``'s hook.
        self._disk_time = 0.0
        if tree is not None:
            self._watch(tree)

    @staticmethod
    def _warn_implicit_mt() -> None:
        """ROOT's warning over a measurement made while implicit multithreading is on.

        ``TTreePerfStats`` counts the reads of one thread's cache, and a tree filled or read by
        several threads does not make those reads in one order: ROOT says so once, where the
        object is made, which is ROOT-10972's own case.
        """
        from ...rdf import IsImplicitMTEnabled

        if IsImplicitMTEnabled():
            message("Warning", "TTreePerfStats::TTreePerfStats",
                    "Results obtained with ImplicitMT enabled are not reliable.")

    def _watch(self, tree: Any) -> None:
        """Count every read of every branch of every tree this one reads."""
        reads = reads_of(tree)
        self._reads = reads
        self._base = (reads.calls, reads.bytes, len(reads.events))
        for held in trees_of(tree):
            for branch in held.branches.values():
                if prefetchable(branch):
                    counted(branch, reads)

    def GetTree(self) -> Any:
        return self._tree

    def GetReadCalls(self) -> int:
        """The reads the file served while this was watching."""
        return 0 if self._reads is None else self._reads.calls - self._base[0]

    def GetBytesRead(self) -> int:
        return 0 if self._reads is None else self._reads.bytes - self._base[1]

    def GetBytesReadExtra(self) -> int:
        """The bytes read past what was asked for, which this reader never asks for."""
        return 0

    def GetReadaheadSize(self) -> int:
        from ...core.files import TFile

        return int(TFile.GetReadaheadSize())

    def GetNleaves(self) -> int:
        return 0 if self._tree is None else len(self._tree.GetListOfLeaves())

    def GetTreeCacheSize(self) -> int:
        return 0 if self._tree is None else int(self._tree.GetCacheSize())

    def GetRealTime(self) -> float:
        return time.perf_counter() - self._started

    def GetCpuTime(self) -> float:
        return time.process_time() - self._cpu_started

    def GetDiskTime(self) -> float:
        return self._disk_time

    def Finish(self) -> None:
        """Stop counting: ROOT calls this as it prints, and the numbers stay as they are."""

    def _compress(self) -> float:
        """The tree's unzipped bytes over its zipped ones, as ``TTree::Print`` states it."""
        if self._tree is None:
            return 1.0
        layout = self._tree._layout()
        zipped = sum(branch.zip_bytes for top in layout for branch in top.walk())
        unzipped = sum(branch.tot_bytes for top in layout for branch in top.walk())
        return float(unzipped) / float(zipped) if zipped else 1.0

    def Print(self, option: str = "") -> None:
        """``TTreePerfStats::Print``: what the reads cost, in the lines ROOT prints."""
        calls, total = self.GetReadCalls(), self.GetBytesRead()
        real, cpu = self.GetRealTime(), self.GetCpuTime()
        compress = self._compress()
        print(f"TreeCache = {int(self.GetTreeCacheSize() / 1000000)} MBytes")
        print(f"N leaves  = {self.GetNleaves()}")
        print(f"ReadTotal = {1e-6 * total:g} MBytes")
        print(f"ReadUnZip = {1e-6 * total * compress:g} MBytes")
        print(f"ReadCalls = {calls}")
        print(f"ReadSize  = {_rate(total, calls) / 1000:7.3f} KBytes/read")
        print(f"Readahead = {self.GetReadaheadSize() // 1000} KBytes")
        print(f"Readextra = {0.0:5.2f} per cent")
        print(f"Real Time = {real:7.3f} seconds")
        print(f"CPU  Time = {cpu:7.3f} seconds")
        print(f"Disk Time = {self.GetDiskTime():7.3f} seconds")
        print(f"Disk IO   = {1e-6 * _rate(total, self.GetDiskTime()):7.3f} MBytes/s")
        print(f"ReadUZRT  = {1e-6 * _rate(total * compress, real):7.3f} MBytes/s")
        print(f"ReadUZCP  = {1e-6 * _rate(total * compress, cpu):7.3f} MBytes/s")
        print(f"ReadRT    = {1e-6 * _rate(total, real):7.3f} MBytes/s")
        print(f"ReadCP    = {1e-6 * _rate(total, cpu):7.3f} MBytes/s")

    def SaveAs(self, filename: str = "", option: str = "") -> None:
        """Write the reads into a ROOT file of their own, as the graph ROOT draws them from."""
        from ...core.files import TFile
        from ...core.graphs import TGraphErrors

        self.Finish()
        name = str(filename)
        graph = TGraphErrors()
        events = [] if self._reads is None else self._reads.events[self._base[2] :]
        for at, (entry, offset, size) in enumerate(events):
            graph.SetPoint(at, entry, 1e-6 * offset)
            graph.SetPointError(at, 0.001, 1e-9 * size)
        target = TFile(name, "RECREATE")
        target.WriteTObject(graph, self.GetName() or "ioperf")
        target.Close()
        message("Info", "TTreePerfStats::SaveAs", "ROOT file %s has been created", name)
