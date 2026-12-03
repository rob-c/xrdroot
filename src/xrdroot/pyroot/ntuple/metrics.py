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

import time
from collections.abc import Callable, Iterator
from typing import Any

from ...cppstd.streams import cout, endl, ostream
from ...rntuple import encoding, stored_size

__all__ = ["RNTupleMetrics", "RNTuplePerfCounter", "ReaderMetrics"]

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
    """``RNTuplePerfCounter``: one counter - a number kept, or one worked out from others."""

    def __init__(self, name: str, unit: str, description: str, value: Callable[[], Any]) -> None:
        self._name, self._unit, self._description = name, unit, description
        self._value = value

    def __repr__(self) -> str:
        return f"<RNTuplePerfCounter {self.ToString()}>"

    def GetName(self) -> str:
        return self._name

    def GetUnit(self) -> str:
        return self._unit

    def GetDescription(self) -> str:
        return self._description

    def GetValueAsInt(self) -> int:
        """The value as a whole number; a ratio that cannot be worked out is NaN in ROOT,
        which C++ turns into an integer no better than zero."""
        found = self._value()
        return 0 if found is None else int(found)

    def GetValueAsString(self) -> str:
        """``std::to_string`` of the value: a count as it is, a ratio to six places."""
        found = self._value()
        if found is None:
            return "nan"
        return str(found) if isinstance(found, int) else f"{found:f}"

    def ToString(self) -> str:
        return "|".join((self._name, self._unit, self._description, self.GetValueAsString()))


class RNTupleMetrics:
    """``RNTupleMetrics``: a named set of counters, and the sets it observes under it."""

    def __init__(
        self, name: str, counters: list[RNTuplePerfCounter], observed: list[RNTupleMetrics]
    ) -> None:
        self._name, self._counters, self._observed = name, counters, observed
        self._enabled = False

    def Enable(self) -> None:
        self._enabled = True
        for one in self._observed:
            one.Enable()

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


class ReaderMetrics:
    """What one reader counts: the counters, and the accounting of each field it reads."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.values = {name: 0 for name, _, _ in COUNTED}
        self.cached = {"nCluster": 0, "nPage": 0}
        self._counted: set[str] = set()
        counters = [self._kept(*spec) for spec in COUNTED] + self._worked_out()
        pools = [
            RNTupleMetrics("RClusterPool", [self._cache("nCluster", "clusters")], []),
            RNTupleMetrics("RPagePool", [self._cache("nPage", "pages")], []),
        ]
        source = RNTupleMetrics("RPageSourceFile", counters, pools)
        self.metrics = RNTupleMetrics("RNTupleReader", [], [source])

    def _kept(self, name: str, unit: str, description: str) -> RNTuplePerfCounter:
        return RNTuplePerfCounter(name, unit, description, lambda: self.values[name])

    def _cache(self, name: str, what: str) -> RNTuplePerfCounter:
        return RNTuplePerfCounter(name, "", f"number of currently cached {what}",
                                  lambda: self.cached[name])  # fmt: skip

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

    def counts(self, name: str) -> bool:
        """Whether reading the field ``name`` now would be counted: the counters are on and
        have not yet counted it."""
        return self.metrics.IsEnabled() and name not in self._counted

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
                (offset, size, checked, column, count)
                for column in columns
                if column.id < len(cluster.columns) and not cluster.columns[column.id].suppressed
                for offset, size, checked, count in _pages(cluster.columns[column.id])
            ]
            if pages:
                self._loaded(sorted(pages, key=lambda page: page[0]))
        self.cached = {"nCluster": 1, "nPage": len(columns)}

    def _loaded(self, pages: list[tuple[int, int, bool, Any, int]]) -> None:
        """One partial cluster: its pages read in one vector read of their contiguous ranges."""
        v = self.values
        ranges, end = 0, -1
        for offset, size, checked, column, count in pages:
            ranges += offset != end
            end = offset + size + (CHECKSUM if checked else 0)
            v["szReadPayload"] += end - offset
            v["szUnzip"] += stored_size(encoding(column.type), column.bits, count)
        v["nReadV"] += 1
        v["nRead"] += ranges
        v["nClusterLoaded"] += 1
        v["nPageRead"] += len(pages)
        v["nPageUnsealed"] += len(pages)


def _per(amount: int, spent: int) -> float | None:
    return 1000.0 * amount / spent if spent else None


def _efficiency(payload: int, overhead: int) -> float | None:
    return 1.0 / (1.0 + overhead / payload) if payload else None


def _fraction(top: int, bottom: int) -> float | None:
    return top / bottom if bottom else None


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
