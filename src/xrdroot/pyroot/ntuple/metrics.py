"""A reader's performance counters: ``EnableMetrics``, ``GetMetrics`` and ``PrintInfo(kMetrics)``.

ROOT's reader counts what its page source does once it is told to: the
vector reads and the byte ranges they asked for, the bytes of the pages and
what they unzipped to, the partial clusters loaded and the pages read and
unsealed, and how long the reading and the unzipping took - with bandwidths
and ratios worked out from those as they are printed. Its cluster pool and
page pool count what they hold.

The reading here takes a field's whole column at once rather than a cluster at
a time, so what is counted is what ROOT's page source reads for the same
field: each cluster's pages of the field's columns, in one vector read of the
byte ranges they lie in end to end, every page unsealed once. The times are
this reading's own, which no two runs - of either library - share.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np

from ...cppstd.streams import cout, endl, ostream
from ...rntuple import encoding, stored_size

__all__ = [
    "Detail",
    "ReaderMetrics",
    "RNTupleMetrics",
    "RNTuplePerfCounter",
    "RNTuplePlainCounter",
    "RNTupleAtomicCounter",
    "RNTupleTickCounter",
    "RNTupleCalcPerf",
    "RNTuplePlainTimer",
    "RNTupleAtomicTimer",
    "WriterMetrics",
]

#: ROOT's page source's counters, in the order it makes them: name, unit, description.
COUNTED = (
    ("nReadV", "", "number of vector read requests"),
    ("nRead", "", "number of byte ranges read"),
    ("szReadPayload", "B", "volume read from storage (required)"),
    ("szReadOverhead", "B", "volume read from storage (overhead)"),
    ("szUnzip", "B", "volume after unzipping"),
    ("nClusterLoaded", "", "number of partial clusters preloaded from storage"),
    ("nPageRead", "", "number of pages read from storage"),
    ("nPageUnsealed", "", "number of pages unzipped and decoded"),
    ("timeWallRead", "ns", "wall clock time spent reading"),
    ("timeWallUnzip", "ns", "wall clock time spent decompressing"),
    ("timeCpuRead", "ns", "CPU time spent reading"),
    ("timeCpuUnzip", "ns", "CPU time spent decompressing"),
)

#: The checksum ROOT writes after a page that has one, read with it.
CHECKSUM = 8


class RNTuplePerfCounter:
    """``RNTuplePerfCounter``: one counter - a number kept, or one worked out from others.

    A counter counts nothing until it is enabled, and ``RNTupleMetrics::Enable`` is
    what enables the ones a set owns, so ``metrics.Enable()`` is how a page source
    starts counting and a counter made and kept by hand, as ROOT's own tests make
    one, is enabled by calling ``Enable`` on it.
    """

    def __init__(self, name: str, unit: str, description: str, value: Callable[[], Any]) -> None:
        self._name, self._unit, self._description = name, unit, description
        self._value = value
        self._enabled = False
        #: The timers running against this counter, whose time so far it reports.
        self._in_flight: list[RNTuplePlainTimer] = []

    def __repr__(self) -> str:
        return f"<RNTuplePerfCounter {self.ToString()}>"

    def IsEnabled(self) -> bool:
        """Whether counting is on: ROOT's counters keep no count while it is off."""
        return self._enabled

    def Enable(self) -> None:
        self._enabled = True

    def Disable(self) -> None:
        self._enabled = False

    def GetName(self) -> str:
        return self._name

    def GetUnit(self) -> str:
        return self._unit

    def GetDescription(self) -> str:
        return self._description

    def GetValueAsInt(self) -> int:
        """The value as a whole number; a ratio that cannot be worked out is NaN in ROOT,
        which C++ turns into an integer no better than zero."""
        found = self.GetValue()
        return 0 if found is None or _is_nan(found) else int(found)

    def GetValueAsString(self) -> str:
        """``std::to_string`` of the value: a count as it is, a ratio to six places."""
        found = self.GetValue()
        if found is None or _is_nan(found):
            return "nan"
        return str(found) if isinstance(found, int) else f"{found:f}"

    def GetValue(self) -> Any:
        """What the counter stands at, or ``None`` for a ratio that cannot be worked out."""
        return self._value()

    def ToString(self) -> str:
        return "|".join((self._name, self._unit, self._description, self.GetValueAsString()))


def _is_nan(value: Any) -> bool:
    return isinstance(value, float) and math.isnan(value)


class RNTuplePlainCounter(RNTuplePerfCounter):
    """``RNTuplePlainCounter``: a count kept in a plain integer, added to whenever asked.

    Nothing guards the adding, so a count is the number of adds even before the counter
    is enabled; :class:`RNTupleAtomicCounter` is the one that stays at zero until then.
    """

    def __init__(self, name: Any, unit: Any, description: Any) -> None:
        self._count = 0
        super().__init__(str(name), str(unit), str(description), lambda: self._count)

    def Inc(self) -> None:
        self._count += 1

    def XAdd(self, value: Any = 1) -> int:
        """Add ``value`` and hand back what the counter stood at before, as ROOT's ``XAdd``."""
        before, self._count = self._count, self._count + int(value)
        return before

    def SetValue(self, value: Any) -> None:
        self._count = int(value)

    def GetValue(self) -> int:
        return self._count


class RNTupleAtomicCounter(RNTuplePerfCounter):
    """``RNTupleAtomicCounter``: a count that is only added to while it is enabled.

    The add is made whole against other threads, which GIL-holding Python already is;
    what the class keeps of ROOT's is that a disabled counter stays at zero however
    many times it is added to, and that ``XAdd`` hands back the count before the add.
    """

    def __init__(self, name: Any, unit: Any, description: Any) -> None:
        self._count = 0
        self._lock = threading.Lock()
        super().__init__(str(name), str(unit), str(description), lambda: self._count)

    def Inc(self) -> None:
        if self._enabled:
            with self._lock:
                self._count += 1

    def XAdd(self, value: Any = 1) -> int:
        """Add ``value`` - when enabled - and hand back the count before the add."""
        with self._lock:
            before = self._count
            if self._enabled:
                self._count = before + int(value)
            return before

    def SetValue(self, value: Any) -> None:
        with self._lock:
            self._count = int(value)

    def GetValue(self) -> int:
        """The count, with the time a timer still running against it has taken so far."""
        return self._count + sum(
            _clock() - timer._started for timer in self._in_flight if timer._started is not None
        )


class RNTupleTickCounter(RNTupleAtomicCounter):
    """``RNTupleTickCounter<C>``: CPU time taken from the clock tick, counted in nanoseconds.

    ROOT wraps the counter whose unit the clock ticks in so that ``XAdd`` of a count
    of ticks becomes nanoseconds; Python's clock already answers nanoseconds, so the
    class differs from :class:`RNTupleAtomicCounter` only in the name it answers to.
    """

    def __class_getitem__(cls, kind: Any) -> type:
        return cls


class RNTupleCalcPerf(RNTuplePerfCounter):
    """``RNTupleCalcPerf``: a value worked out from other counters of its set, when asked.

    The callable is ROOT's ``fCalc``: given the set, it answers whether the value could
    be worked out at all and the value itself - NaN when it could not, so that a ratio of
    nothing over nothing reads as ROOT's does.
    """

    def __init__(
        self, name: Any, unit: Any, description: Any, metrics: Any = None, calc: Any = None
    ) -> None:
        self._metrics, self._calc = metrics, calc
        super().__init__(str(name), str(unit), str(description), self._computed)

    def _computed(self) -> float:
        if self._calc is None:
            return math.nan
        outcome = self._calc(self._metrics)
        worked_out, value = outcome.first, outcome.second
        return float(value) if worked_out else math.nan


class RNTuplePlainTimer:
    """``RNTuplePlainTimer``: how long a scope took, added to a counter when it ends.

    The elapsed time is added on destruction, as ROOT's destructor adds it; a counter
    that is disabled throughout is added nothing, and a scope that is never left - a
    Python script with no end in sight - is not added to either.
    """

    def __init__(self, counter: Any) -> None:
        self._counter = counter
        self._started = None
        if counter is not None and counter.IsEnabled():
            self._started = _clock()
            counter._in_flight.append(self)

    def _destruct(self) -> None:
        started, self._started = self._started, None
        if started is None:
            return
        if self in self._counter._in_flight:
            self._counter._in_flight.remove(self)
        self._counter.XAdd(_clock() - started)

    def __del__(self) -> None:
        self._destruct()


class RNTupleAtomicTimer:
    """``RNTupleAtomicTimer``: wall-clock and CPU time for a scope, added as it is spent.

    ROOT adds the time its scope took when the scope ends. A translated C++ scope ends
    where its destructor is called, but a ``RNTupleAtomicTimer`` is a ROOT class no
    translation unit declares, so the translator writes no destructor call for one:
    the time is therefore already counted by the counter while the timer is running,
    so that a counter read whether or not the timer has been let go has the time spent
    in the scope - what ROOT's reader does with one is read it afterwards.
    """

    def __init__(self, wall_time: Any, cpu_time: Any = None) -> None:
        self._wall, self._cpu = wall_time, cpu_time
        self._timer = RNTuplePlainTimer(wall_time)
        self._cpu_timer = RNTuplePlainTimer(cpu_time) if cpu_time is not None else None

    def _destruct(self) -> None:
        self._timer._destruct()
        if self._cpu_timer is not None:
            self._cpu_timer._destruct()

    def __del__(self) -> None:
        self._destruct()


def _clock() -> int:
    return time.perf_counter_ns()


class RNTupleMetrics:
    """``RNTupleMetrics``: a named set of counters, and the sets it observes under it."""

    def __init__(
        self,
        name: str,
        counters: list[RNTuplePerfCounter] | None = None,
        observed: list[RNTupleMetrics] | None = None,
    ) -> None:
        self._name = name
        self._counters = list(counters or ())
        self._observed = list(observed or ())
        self._enabled = False

    def Enable(self) -> None:
        """Counting on for this set, its counters and every set it observes."""
        self._enabled = True
        for counter in self._counters:
            counter.Enable()
        for one in self._observed:
            one.Enable()

    @property
    def MakeCounter(self) -> _CounterMaker:
        """``MakeCounter<CounterT>(name, unit, description)``: a counter added to this set.

        A translated ``metrics.MakeCounter<RNTupleCalcPerf *>(...)`` subscripts the bound
        maker with the class's C++ name, so what is subscripted is told which of ROOT's
        counter classes to make and answers with a maker of that shape.
        """
        return _CounterMaker(self)

    def MakeCounterOf(self, kind: Any) -> Callable[..., Any]:
        """The maker ``MakeCounter<kind>`` answers with: one counter of the class named."""

        def make(*spec: Any) -> Any:
            return self.made(_counter_class(kind), spec)

        return make

    def made(self, kind: type, spec: tuple[Any, ...]) -> Any:
        """``kind`` made from ``spec`` and added to this set, counting if the set is."""
        made = kind(*spec)
        if self._enabled:
            made.Enable()
        self._counters.append(made)
        return made

    def ObserveMetrics(self, other: RNTupleMetrics) -> None:
        """``ObserveMetrics(set)``: ``other``'s counters joined to this set's, under its name."""
        self._observed.append(other)
        if self._enabled:
            other.Enable()

    def IsEnabled(self) -> bool:
        return self._enabled

    def GetName(self) -> str:
        return self._name

    def GetCounter(self, name: Any) -> RNTuplePerfCounter | None:
        """The counter ``name`` names under this set - ``RNTupleReader.RPageSourceFile.nRead``
        - or ``None``, as ROOT's ``nullptr``."""
        prefix = self._name + "."
        if not str(name).startswith(prefix):
            return None
        inner = str(name)[len(prefix) :]
        for counter in self._counters:
            if counter.GetName() == inner:
                return counter
        for one in self._observed:
            found = one.GetCounter(inner)
            if found is not None:
                return found
        return None

    def Print(self, output: ostream | None = None, prefix: str = "") -> None:
        """Every counter, ``prefix.set.name|unit|description|value``, then the observed sets."""
        out = cout if output is None else output
        if not self._enabled:
            out << self._name << " metrics disabled!" << endl
            return
        for counter in self._counters:
            out << prefix << self._name << "." << counter.ToString() << endl
        for one in self._observed:
            one.Print(out, prefix + self._name + ".")


class _CounterMaker:
    """``metrics.MakeCounter``, which a translated ``MakeCounter<CounterT>`` subscripts.

    C++ gives the counter's class as a template argument; the translation subscripts the
    maker with that class's name, ``ROOT::Experimental::Detail::RNTuplePlainCounter*``,
    and the maker answers with a callable that makes one of those and joins it to the set.
    """

    def __init__(self, metrics: RNTupleMetrics) -> None:
        self._metrics = metrics

    def __getitem__(self, kind: Any) -> Callable[..., Any]:
        return self._metrics.MakeCounterOf(kind)

    def __call__(self, *spec: Any) -> Any:
        return self._metrics.made(RNTuplePlainCounter, spec)


#: ROOT's counter classes, by the C++ name a ``MakeCounter<C *>`` is written with.
COUNTERS: dict[str, type] = {
    "RNTuplePlainCounter": RNTuplePlainCounter,
    "RNTupleAtomicCounter": RNTupleAtomicCounter,
    "RNTupleTickCounter": RNTupleTickCounter,
    "RNTupleCalcPerf": RNTupleCalcPerf,
}


def _counter_class(kind: Any) -> type:
    """The counter class a C++ template argument names: ``...::RNTuplePlainCounter *`` is
    :class:`RNTuplePlainCounter`, and a name this namespace does not have is refused."""
    text = str(kind).replace("*", " ").strip()
    name = text.rsplit("::", 1)[-1].strip()
    found = COUNTERS.get(name)
    if found is None:
        from ...errors import UnsupportedFeatureError

        raise UnsupportedFeatureError(
            f"ROOT has no RNTuple counter class {name}; xrdroot has {', '.join(sorted(COUNTERS))}."
        )
    return found


class WriterMetrics:
    """What one writer counts: ROOT's buffering sink over the file sink, and its pages.

    ROOT's writer is a page sink buffering sink over a page sink writing the file, and
    each is a metrics set of its own, so a counter is named for the whole stack -
    ``RNTupleWriter.RPageSinkBuf.RPageSinkFile.nPageCommitted``. What is counted is the
    pages of the cluster committed, which is one page for each physical column of it.
    """

    def __init__(self) -> None:
        #: How many pages the file sink has written, cluster after cluster.
        self.pages = 0
        committed = RNTuplePerfCounter("nPageCommitted", "", "number of pages committed",
                                       lambda: self.pages)  # fmt: skip
        self.metrics = RNTupleMetrics(
            "RNTupleWriter", [], [RNTupleMetrics("RPageSinkBuf", [], [
                RNTupleMetrics("RPageSinkFile", [committed], [])])]
        )  # fmt: skip

    def committed(self, columns: int) -> None:
        """One cluster committed: its ``columns`` pages written to the file."""
        self.pages += int(columns)


class _Detail:
    """``ROOT::Experimental::Detail``: RNTuple's counters, its timers and their sets."""

    RNTupleMetrics = RNTupleMetrics
    RNTuplePerfCounter = RNTuplePerfCounter
    RNTuplePlainCounter = RNTuplePlainCounter
    RNTupleAtomicCounter = RNTupleAtomicCounter
    RNTupleTickCounter = RNTupleTickCounter
    RNTupleCalcPerf = RNTupleCalcPerf
    RNTuplePlainTimer = RNTuplePlainTimer
    RNTupleAtomicTimer = RNTupleAtomicTimer

    def __repr__(self) -> str:
        return "<namespace ROOT::Experimental::Detail>"

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        from ...errors import UnsupportedFeatureError

        raise UnsupportedFeatureError(
            f"ROOT::Experimental::Detail::{name} is not supported: xrdroot has RNTuple's "
            "counters, RNTuplePlainCounter and RNTupleAtomicCounter, its timers, "
            "RNTuplePlainTimer and RNTupleAtomicTimer, RNTupleCalcPerf and RNTupleMetrics."
        )


#: ``ROOT::Experimental::Detail``, as far as the RNTuple has it.
Detail = _Detail()


class _PagePools:
    """ROOT's cluster cache and page cache, as a reader's counters report them.

    The reading in this library decodes a field's whole column the first time it is
    asked for, so pages never wait in a cache; what a macro measures, though, is the
    caches - how many clusters are held, how often one must be read again, and how
    many pages are unsealed and kept. This is ROOT's own accounting, kept entry by
    entry: ``RClusterPool::GetCluster`` keeps the cluster being read and the one after
    it, drops the clusters neither a pinned entry nor the look-ahead keeps, and prefetches
    the rest; ``RPageSource::UpdateLastUsedCluster`` drops the pages of the clusters the
    reading moved past; a page an unpinned cluster no longer holds is gone the moment the
    last column reading it lets it go, while a pinned cluster's pages stay in the pool
    unused (``RPagePool::ReleasePage``). A token pins the cluster of the entry it names.
    """

    def __init__(self, store: Any, values: dict[str, int], cached: dict[str, int]) -> None:
        self._store = store
        self._values = values
        self._cached = cached
        self._clusters = list(_clusters(store))
        #: How many clusters a ``GetCluster`` call reads ahead - ``RNTupleReadOptions``'.
        self._bunch = 1
        #: The cluster pool, by cluster number, in the order the clusters arrived.
        self._resident: list[int] = []
        #: The clusters asked for and not yet arrived - ROOT's I/O thread's queue.
        self._in_flight: list[int] = []
        #: The clusters whose pages were unsealed, by the entry each begins at.
        self._preloaded: dict[int, int] = {}
        self._last_used: int | None = None
        self._pinned: dict[int, int] = {}
        #: The cluster whose column the column reading last mapped - ``fCurrentCluster``.
        self._current: int | None = None
        #: The page pool: a page's reference count, the page key being cluster, column, page.
        self._pages: dict[tuple[int, int, int], int] = {}
        #: The pages no reading holds now: kept while their cluster is pinned, else gone.
        self._unused: set[tuple[int, int, int]] = set()
        #: The page each column's reading holds, as the page pool's key.
        self._held: dict[int, tuple[int, int, int]] = {}
        #: The physical columns the reader has connected: what a cluster unseals.
        self._active: list[int] = []

    # -- what a macro's entry token does ---------------------------------------------

    def cluster_of_entry(self, entry: int) -> int | None:
        """The cluster the entry is in, or ``None`` for an entry no cluster holds."""
        return _cluster_of(self._clusters, entry)

    def pin(self, cluster: int) -> None:
        """``RPageSource::PinCluster``: hold the cluster, and its pages, whatever the reading."""
        self._pinned[cluster] = self._pinned.get(cluster, 0) + 1

    def unpin(self, cluster: int) -> None:
        """``RPageSource::UnpinCluster``: let the cluster's pages go when nothing reads them."""
        count = self._pinned.get(cluster, 0) - 1
        if count > 0:
            self._pinned[cluster] = count
            return
        self._pinned.pop(cluster, None)

    # -- the reading -----------------------------------------------------------------

    def load_entry(self, entry: int, columns: list[int]) -> None:
        """One entry's columns read, as ROOT's ``REntry::Read`` maps their pages."""
        self._active = list(columns)
        for column in columns:
            self._read(column, entry)
        self._settle()

    def _read(self, column: int, entry: int) -> None:
        """One column of one entry: ``RPageSource::LoadPage`` and the column's page ref."""
        key = self._page_key(column, entry)
        if key is not None and key in self._pages:
            self._update_last_used(key[0])
            self._take(column, key)
            return
        cluster = self.cluster_of_entry(entry)
        if cluster is None or key is None:
            return
        self._update_last_used(cluster)
        if self._current != cluster:
            self._get_cluster(cluster)
            self._current = cluster
        if key in self._pages:
            self._take(column, key)
            return
        # The page is not in the pool although its cluster is: ROOT unseals it again.
        self._pages[key] = 1
        self._values["nPageUnsealed"] += 1
        self._hold(column, key)

    def _page_key(self, column: int, entry: int) -> tuple[int, int, int] | None:
        """The page of ``column`` holding ``entry``, as the page pool keeps it."""
        cluster = self.cluster_of_entry(entry)
        if cluster is None:
            return None
        pages = self._clusters[cluster].columns
        if not 0 <= column < len(pages) or pages[column].suppressed:
            return None
        found = pages[column]
        local = entry - self._clusters[cluster].first_entry
        at = int(np.searchsorted(found.starts, local, side="right")) - 1
        if at < 0 or at >= len(found.counts):
            return None
        return (cluster, column, at)

    def _get_cluster(self, cluster: int) -> None:
        """``RClusterPool::GetCluster``: the cluster being read, and the one after it."""
        provide = set(self._following(cluster, 2 * self._bunch))
        keep = self._kept()
        self._resident = [held for held in self._resident if held in provide or held in keep]
        self._arrive(provide | keep)
        self._request(provide)
        if cluster in self._in_flight:
            self._in_flight.remove(cluster)
            self._adopt(cluster)

    def _kept(self) -> set[int]:
        """The clusters the pool holds whatever it is reading: the pinned ones and their next."""
        kept = set(self._pinned)
        for pinned in self._pinned:
            kept.update(self._following(pinned, 2 * self._bunch)[1:])
        return kept

    def _arrive(self, wanted: set[int]) -> None:
        """The clusters that arrived and are still wanted are taken into the pool."""
        for other in list(self._in_flight):
            if other in wanted:
                self._in_flight.remove(other)
                self._adopt(other)

    def _request(self, provide: set[int]) -> None:
        """The wanted clusters the pool lacks are read - ROOT's work queue, one key per cluster."""
        for other in sorted(provide):
            if other in self._resident or other in self._in_flight:
                continue
            self._in_flight.append(other)
            self._values["nClusterLoaded"] += 1

    def _following(self, cluster: int, count: int) -> list[int]:
        """``cluster`` and the ones after it, ``count`` at most."""
        found = list(range(cluster, min(cluster + count, len(self._clusters))))
        return found if self._clusters else []

    def _adopt(self, cluster: int) -> None:
        """Take a cluster that arrived: unseal its pages, and count them as ROOT counts them."""
        self._resident.append(cluster)
        pages = self._pages_of(cluster)
        _read_pages(self._values, self._on_disk(cluster, pages))
        self._values["nPageUnsealed"] += len(pages)
        for key in pages:
            self._pages.setdefault(key, 0)
            self._unused.add(key)
        self._preloaded[self._clusters[cluster].first_entry] = cluster

    def _on_disk(self, cluster: int, pages: list[tuple[int, int, int]]) -> list[Any]:
        """The bytes each of a cluster's pages lies at, for the reading to account for them."""
        found: list[Any] = []
        for _cluster, column, at in pages:
            held = self._clusters[cluster].columns[column]
            offset, size = int(held.offsets[at]), int(held.sizes[at])
            found.append((offset, size, bool(held.checked[at]), self._store.schema.columns[column],
                          int(held.counts[at]), column))
        return sorted(found, key=lambda page: page[0])

    def _pages_of(self, cluster: int) -> list[tuple[int, int, int]]:
        """Every page the active columns have in one cluster, as the page pool keys them."""
        pages = self._clusters[cluster].columns
        return [
            (cluster, column, at)
            for column in self._active
            if 0 <= column < len(pages) and not pages[column].suppressed
            for at in range(len(pages[column].counts))
        ]

    def _take(self, column: int, key: tuple[int, int, int]) -> None:
        """Hold a page the pool has: its count rises, and it is no longer unused."""
        self._pages[key] += 1
        self._unused.discard(key)
        self._hold(column, key)

    def _hold(self, column: int, key: tuple[int, int, int]) -> None:
        """The page this column's reading now holds, and the one it lets go."""
        previous, self._held[column] = self._held.get(column), key
        if previous is not None:
            self._release(previous)

    def _release(self, key: tuple[int, int, int]) -> None:
        """``RPagePool::ReleasePage``: a page a pinned cluster holds stays, unused; else gone."""
        count = self._pages.get(key)
        if count is None:
            return
        if count > 1:
            self._pages[key] = count - 1
            return
        if self._pinned.get(key[0], 0) > 0:
            # The page stays in the pool with nothing holding it, until the cluster is let go.
            self._pages[key] = 0
            self._unused.add(key)
            return
        del self._pages[key]

    def _update_last_used(self, cluster: int) -> None:
        """``RPageSource::UpdateLastUsedCluster``: the pages of the clusters moved past."""
        if cluster == self._last_used:
            return
        first = self._clusters[cluster].first_entry
        order = sorted(self._preloaded)
        before = [at for at in order if at < first]
        after = [at for at in order if at >= first]
        for at in before + after[2 * self._bunch :]:
            held = self._preloaded[at]
            if self._pinned.get(held, 0) > 0:
                continue
            self._evict(held)
            del self._preloaded[at]
        self._last_used = cluster

    def _evict(self, cluster: int) -> None:
        """``RPagePool::Evict``: the pages of a cluster nothing holds now."""
        for key in [one for one in self._unused if one[0] == cluster]:
            self._unused.discard(key)
            self._pages.pop(key, None)

    def _settle(self) -> None:
        """What the two pools hold now, as their counters report it."""
        self._cached["nCluster"] = len(self._resident)
        self._cached["nPage"] = len(self._pages)


class ReaderMetrics:
    """What one reader counts: the counters, and the accounting of each field it reads."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.values = {name: 0 for name, _, _ in COUNTED}
        self.cached = {"nCluster": 0, "nPage": 0}
        #: ROOT's cluster and page caches, which a loaded entry walks page by page.
        self.pools: _PagePools | None = None
        self._counted: set[str] = set()
        #: The fields a view reads: their columns are the source's active ones, and a page
        #: of any of them is unsealed with the cluster it is in.
        self._active: set[str] = set()
        #: The clusters whose pages are unsealed now, by number: a cluster the reading has
        #: moved past is dropped and costs reading again when the reading returns to it.
        self._resident: set[int] = set()
        #: The pages in the page pool, by the cluster and column each belongs to - which is
        #: what a second ``LoadCluster`` of a cluster already resident does not read again.
        self._pool: dict[tuple[int, int], tuple[int, int, bool, Any, int, int]] = {}
        counters = [self._kept(*spec) for spec in COUNTED] + self._worked_out()
        pools = [
            RNTupleMetrics("RClusterPool", [self._cache("nCluster", "clusters")], []),
            RNTupleMetrics("RPagePool", [self._cache("nPage", "pages")], []),
        ]
        source = RNTupleMetrics("RPageSourceFile", counters, pools)
        self.metrics = RNTupleMetrics("RNTupleReader", [], [source])

    def _kept(self, name: str, unit: str, description: str) -> RNTuplePerfCounter:
        values = self.values
        return RNTuplePerfCounter(name, unit, description, lambda: values[name])

    def _cache(self, name: str, what: str) -> RNTuplePerfCounter:
        cached = self.cached
        return RNTuplePerfCounter(name, "", f"number of currently cached {what}",
                                  lambda: cached[name])  # fmt: skip

    def _worked_out(self) -> list[RNTuplePerfCounter]:
        """ROOT's bandwidths, in bytes per nanosecond times a thousand, and its ratios."""
        v = self.values
        worked = (
            ("bwRead", "MB/s", "bandwidth compressed bytes read per second",
             lambda: _per(v["szReadPayload"] + v["szReadOverhead"], v["timeWallRead"])),
            ("bwReadUnzip", "MB/s", "bandwidth uncompressed bytes read per second",
             lambda: _per(v["szUnzip"], v["timeWallRead"])),
            ("bwUnzip", "MB/s", "decompression bandwidth of uncompressed bytes per second",
             lambda: _per(v["szUnzip"], v["timeWallUnzip"])),
            ("rtReadEfficiency", "", "ratio of payload over all bytes read",
             lambda: _efficiency(v["szReadPayload"], v["szReadOverhead"])),
            ("rtCompression", "", "ratio of compressed bytes / uncompressed bytes",
             lambda: _fraction(v["szReadPayload"], v["szUnzip"])),
        )  # fmt: skip
        return [RNTuplePerfCounter(*spec) for spec in worked]

    def page_pools(self) -> _PagePools:
        """The cluster and page caches, made the first time an entry is loaded."""
        if self.pools is None:
            self.pools = _PagePools(self._store, self.values, self.cached)
        return self.pools

    def load_entry(self, entry: int, names: list[str]) -> None:
        """Count one entry's loading the way ROOT's page source does it, cluster by
        cluster and page by page, once the counters are on."""
        if not self.metrics.IsEnabled():
            return
        columns: list[int] = []
        for name in names:
            for column in _columns_of(self._store.schema, name):
                if column.id not in columns:
                    columns.append(column.id)
        if columns:
            self.page_pools().load_entry(entry, columns)

    def counts(self, name: str) -> bool:
        """Whether reading the field ``name`` now would be counted: the counters are on, the
        field is not read through a view - which counts cluster by cluster, as ROOT does -
        and have not yet counted it."""
        return self.metrics.IsEnabled() and name not in self._counted and name not in self._active

    def attach(self, name: str) -> None:
        """Register a field a view reads: its columns stay active, and the cluster of every
        entry the view is given is unsealed for all of them, as ROOT's page source does."""
        self._active.add(name)

    def detach(self, name: str) -> None:
        """A view destroyed: its field is no longer read, so the pool holds its pages no
        longer, as ROOT's view lets the reader know at its scope's end."""
        self._active.discard(name)
        self.cached["nPage"] = len({column for held in self._active
                                    for column in _columns_of(self._store.schema, held)})

    def reach(self, name: str, entry: int) -> None:
        """Count what a view's reading of ``entry`` costs the page source.

        ROOT reads an entry by unsealing the pages of the whole cluster it is in - every
        active column's - and evicts the clusters it moved past, so a field read entry by
        entry costs its clusters once each, and a cluster returned to costs its pages
        again. That is what is counted here, in the order the reading asks for it.
        """
        if not self.metrics.IsEnabled():
            return
        clusters = list(_clusters(self._store))
        found = _cluster_of(clusters, entry)
        if found is not None:
            self._visit(found, clusters[found])

    def reading(self, name: str, read: Callable[[], Any]) -> Any:
        """``read()``'s result, the field ``name``'s pages counted the first time it is read
        while the counters are on, with the time the reading took."""
        if not self.counts(name):
            return read()
        self._counted.add(name)
        wall, cpu = time.perf_counter_ns(), time.process_time_ns()
        found = read()
        wall, cpu = time.perf_counter_ns() - wall, time.process_time_ns() - cpu
        for key, spent in (("timeWallRead", wall), ("timeWallUnzip", wall),
                           ("timeCpuRead", cpu), ("timeCpuUnzip", cpu)):  # fmt: skip
            self.values[key] += spent
        self._count(name)
        return found

    def _count(self, name: str) -> None:
        """The pages of the field ``name`` - its columns and its subfields' - cluster by cluster."""
        columns = list(_columns_of(self._store.schema, name))
        for cluster in _clusters(self._store):
            pages = [
                (offset, size, checked, column, count, column.id)
                for column in columns
                if column.id < len(cluster.columns) and not cluster.columns[column.id].suppressed
                for offset, size, checked, count in _pages(cluster.columns[column.id])
            ]
            if pages:
                self._loaded(sorted(pages, key=lambda page: page[0]))
        self.cached = {"nCluster": 1, "nPage": len(columns)}

    def _drop_prior_clusters(self, found: int) -> None:
        """Evict resident clusters and pooled pages belonging to clusters before ``found``."""
        self._resident = {at for at in self._resident if at >= found}
        self._pool = {key: page for key, page in self._pool.items() if key[0] >= found}

    def _visit(self, found: int, cluster: Any) -> None:
        """Unseal the cluster being read into the page pool, reading the pages it lacks.

        A view of a field attached later reads the cluster again - ROOT's source loads a
        cluster whenever a page it wants is not in the pool, and the load counts once per
        call - so the pages already unsealed are the ones left out of the reading.
        """
        self._drop_prior_clusters(found)
        pages = [page for page in self._pages_at(cluster)
                 if (found, page[5]) not in self._pool]  # fmt: skip
        if pages:
            self._resident.add(found)
            for page in pages:
                self._pool[(found, page[5])] = page
            self._loaded(pages)
        # what the pool holds now, as its counters report it: the cluster stays cached when
        # the reading moves on, as ROOT's cluster pool keeps it, and the pages the reading
        # holds are one a column the active fields read - the entry's own, which ROOT's page
        # pool keeps until the next entry's take its place
        self.cached["nCluster"] = len(self._resident)
        self.cached["nPage"] = len({column for name in self._active
                                    for column in _columns_of(self._store.schema, name)})

    def _pages_at(self, cluster: Any) -> list[tuple[int, int, bool, Any, int, int]]:
        """The pages of every active field's columns in one cluster, by where they lie - each
        with the column it belongs to, which is what the page pool keeps it by."""
        pages: list[tuple[int, int, bool, Any, int, int]] = []
        for name in self._active:
            pages.extend(
                (offset, size, checked, column, count, column.id)
                for column in _columns_of(self._store.schema, name)
                if column.id < len(cluster.columns) and not cluster.columns[column.id].suppressed
                for offset, size, checked, count in _pages(cluster.columns[column.id])
            )
        return sorted(pages, key=lambda page: page[0])

    def _loaded(self, pages: list[tuple[int, int, bool, Any, int, int]]) -> None:
        """One partial cluster: its pages read in one vector read of their contiguous ranges."""
        self.values["nClusterLoaded"] += 1
        self.values["nPageUnsealed"] += len(pages)
        _read_pages(self.values, pages)


def _read_pages(values: dict[str, int], pages: list[Any]) -> None:
    """One partial cluster's pages: their sizes and what they unzip to, and the reads they cost."""
    ranges, end = 0, -1
    for offset, size, checked, column, count, _column in pages:
        ranges += offset != end
        end = offset + size + (CHECKSUM if checked else 0)
        values["szReadPayload"] += end - offset
        values["szUnzip"] += stored_size(encoding(column.type), column.bits, count)
    values["nReadV"] += 1
    values["nRead"] += ranges
    values["nPageRead"] += len(pages)


def _per(amount: int, spent: int) -> float | None:
    return 1000.0 * amount / spent if spent else None


def _efficiency(payload: int, overhead: int) -> float | None:
    return 1.0 / (1.0 + overhead / payload) if payload else None


def _fraction(top: int, bottom: int) -> float | None:
    return top / bottom if bottom else None


def _cluster_of(clusters: list[Any], entry: int) -> int | None:
    """The number of the cluster an entry is in, or ``None`` for an entry no cluster holds."""
    for at, cluster in enumerate(clusters):
        if cluster.first_entry <= entry < cluster.first_entry + cluster.entries:
            return at
    return None


def _clusters(store: Any) -> Iterator[Any]:
    for group in range(len(store.groups)):
        yield from store.clusters(group)


def _pages(pages: Any) -> Iterator[tuple[int, int, bool, int]]:
    for at, offset in enumerate(pages.offsets):
        yield int(offset), int(pages.sizes[at]), bool(pages.checked[at]), int(pages.counts[at])


def _columns_of(schema: Any, name: str) -> Iterator[Any]:
    """Every physical column under the field a dotted name names, its subfields' included."""
    found = _field_named(schema, name)
    if found is None:
        return
    stack = [found]
    while stack:
        field = stack.pop()
        for representation in field.columns:
            yield from (schema.columns[column] for column in representation)
        stack.extend(schema.fields[child] for child in field.children)


def _field_named(schema: Any, name: str) -> Any:
    level = [field for field in schema.fields if field.top]
    found = None
    for part in name.split("."):
        found = next((field for field in level if field.name == part), None)
        if found is None:
            return None
        level = [schema.fields[child] for child in found.children]
    return found
