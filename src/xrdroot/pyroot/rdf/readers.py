"""The slot readers used by ROOT's in-memory data sources.

A reader may be booked before a lazy result has run. Its slot selects the
current row, while the entry passed to TryGet is the event loop's number.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.containers import string
from ...errors import UnsupportedFeatureError
from ...rdf.tabular import Columns
from ...wclasses import TYPES
from ..core.objects import typed
from ..stl import std
from .treeutils import Pair, _ClusterRanges

#: A counter without an explicit size needs a Range before the first action.
UNBOUNDED = (1 << 63) - 1


def _canonical(name: str) -> str:
    name = name.removeprefix("std::")
    return TYPES[name][1] if name in TYPES else name


class _Reader:
    """Keep a slot and a column together across entry changes and repeated loops."""

    def __init__(self, source: RDataSource, slot: int, name: str) -> None:
        self._source, self._slot, self._name = source, slot, name

    @typed
    def TryGet(self, kind: Any, entry: int) -> Any:
        row = self._source._positions.get(self._slot, int(entry))
        return self._source._value(self._name, row)


class RDataSource:
    """A ROOT column source with a separate cursor for every processing slot."""

    _chunk = -1
    _files_count = 0

    def __init__(self, data: Columns | None = None) -> None:
        self._data = data
        self._slots = 1
        self._next = 0
        self._positions: dict[int, int] = {}

    @property
    def _xrd(self) -> Columns:
        if self._data is None:
            raise NotImplementedError("Supply columns or implement the data source.")
        return self._data

    def _types(self) -> dict[str, str]:
        return self._xrd.types

    def GetColumnNames(self) -> Any:
        return std.vector("string")(list(self._types()))

    def HasColumn(self, name: str) -> bool:
        return str(name) in self._types()

    def GetTypeName(self, name: str) -> Any:
        if not self.HasColumn(name):
            raise RuntimeError(f'The data source has no column named "{name}".')
        return string(self._types()[str(name)])

    def GetNFiles(self) -> int:
        return self._files_count

    def SetNSlots(self, slots: int) -> None:
        if slots < 1:
            raise ValueError("A data source needs at least one slot.")
        self._slots = int(slots)

    def Initialize(self) -> None:
        self._next = 0
        self._positions.clear()
        self._size = len(self._xrd)

    def GetEntryRanges(self) -> _ClusterRanges:
        """Distribute the remainder over the earliest slots, omitting empty ranges."""
        start = self._next
        stop = self._size if self._chunk <= 0 else min(self._size, start + self._chunk)
        self._next = stop
        count, extra = divmod(stop - start, self._slots)
        ranges = _ClusterRanges()
        for slot in range(min(stop - start, self._slots)):
            end = start + count + (slot < extra)
            ranges.append(Pair(start, end))
            start = end
        return ranges

    def InitSlot(self, slot: int, first: int) -> None:
        if not 0 <= slot < self._slots:
            raise IndexError(f"Slot {slot} is outside this data source.")
        self._positions[slot] = int(first)

    def SetEntry(self, slot: int, entry: int) -> bool:
        self.InitSlot(slot, entry)
        return True

    def _value(self, name: str, row: int) -> Any:
        value = self._xrd.columns[name][row]
        return value.item() if isinstance(value, np.generic) else value

    def _wrong_type(self, name: str, expected: str) -> str:
        return (f'The type selected for column "{name}" does not correspond to column type, '
                f'which is {expected}')

    def GetColumnReaders(self, slot: int, name: str, kind: Any) -> _Reader:
        expected = str(self.GetTypeName(name))
        if _canonical(expected) != _canonical(str(kind)):
            raise RuntimeError(self._wrong_type(name, expected))
        return _Reader(self, slot, str(name))


class _Counter(Columns):
    """Generate just the requested span so even a large counter needs bounded memory."""

    def __init__(self, size: int, odd: bool) -> None:
        super().__init__({"col0": []}, {"col0": "ULong64_t"}, "TrivialDS")
        self.entries = size // 2 if odd else size
        self._odd = odd
        self._unbounded = size == UNBOUNDED

    def read(self, name: str, start: int, stop: int) -> Any:
        numbers = np.arange(start, stop, dtype=np.uint64)
        return numbers * 2 + 1 if self._odd else numbers

    def spans(self, low: int, high: int, step: int, slots: int) -> list[tuple[int, int]]:
        if self._unbounded and high >= self.entries:
            raise UnsupportedFeatureError(
                "An unbounded counter requires an initial Range. Give it an end entry."
            )
        return super().spans(low, high, step, slots)


class RTrivialDS(RDataSource):
    """The public reader visits every number, and SetEntry can reject even ones."""

    def __init__(self, size: int = UNBOUNDED, skipEvenEntries: bool = False) -> None:
        self._extent, self._odd = int(size), bool(skipEvenEntries)
        super().__init__(_Counter(self._extent, self._odd))

    def Initialize(self) -> None:
        super().Initialize()
        self._size = self._extent

    def SetEntry(self, slot: int, entry: int) -> bool:
        self.InitSlot(slot, entry)
        return not self._odd or bool(entry % 2)

    def _value(self, name: str, row: int) -> int:
        return row

    def _wrong_type(self, name: str, expected: str) -> str:
        return f'The type specified for the column "{name}" is not {expected}.'
