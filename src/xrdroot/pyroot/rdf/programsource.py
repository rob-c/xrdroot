"""``RDataFrame`` over a program's own ``ROOT::RDF::RDataSource``.

ROOT's loop drives a data source through a fixed protocol: it tells it how many slots it runs
with, takes the entry ranges it offers until it offers none, and reads each column through the
readers the source hands it - setting the slot's entry, then taking the value the reader points
at. A C++ program's own source, translated, is driven the same way here.

What xrdroot's own sources give - a table of arrays (``Columns``) - a program's gives one entry
at a time, so this is a :class:`~xrdroot.rdf.sources.Source` of its own: the ranges are taken
once, and a batch of a column is read entry by entry.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np

from ...pycxx.runtime.objects import held
from ...rdf.sources import Source
from ...tree import Jagged

#: What ROOT prefixes the size of a collection with: ``R_rdf_sizeof_var`` is ``#var``'s column.
SIZE_PREFIX = "R_rdf_sizeof_"

#: The C++ type names a column of collections goes by, whose rows are a ``Jagged``.
COLLECTIONS = ("std::vector<", "ROOT::RVec<", "std::array<")


def short_name(name: str) -> str:
    """``#var``: the name ROOT's frame knows the source's ``R_rdf_sizeof_var`` column by."""
    if name.startswith(SIZE_PREFIX):
        return f"#{name[len(SIZE_PREFIX):]}"
    return name


def _overrides(source: Any, method: str) -> bool:
    """Whether the program's class answers ``method`` itself.

    ROOT asks a source for a reader slot by slot and falls back to the older
    ``GetColumnReadersImpl`` - one ``void *`` per slot, a cursor a reader is made of - when
    that gives nothing. A source of a program's own implements one of the two.
    """
    from .readers import RDataSource

    return getattr(type(source), method, None) is not getattr(RDataSource, method, None)


def _element_dtype(kind: str) -> Any:
    """The NumPy type a collection's elements are held as, by the C++ type its column declares:
    a ``std::vector<int>`` is a row of ``int32`` and not of whatever ``asarray`` guesses."""
    from pycxx.std.objects import DTYPES

    inner = kind.removeprefix("std::vector<").removesuffix(">")
    found = DTYPES.get(inner)
    return np.dtype(found) if found is not None else None


def _rows(rows: list[Any], kind: str = "") -> Any:
    """A batch of a collection column as the ``Jagged`` xrdroot reads and writes one: the
    elements in one array, and where each row starts in it."""
    given = [list(row) for row in rows]
    elements = np.asarray([element for row in given for element in row], _element_dtype(kind))
    offsets = np.concatenate([np.zeros(1, dtype=np.int64), np.cumsum([len(row) for row in given])])
    return Jagged(elements, offsets.astype(np.int64))


def _column(values: list[Any], kind: str = "") -> Any:
    """A batch of one column as the engine reads one.

    A collection is the ``Jagged`` of its rows, as a frame's own collection columns are;
    numbers are an array of them; and anything else - a record, the object a reader points
    at - an array of objects, which is what ROOT's own readers hand back.
    """
    if kind.startswith(COLLECTIONS):
        return _rows(values, kind)
    if not values:
        return np.asarray(values)
    if all(isinstance(value, (bool, int, float, np.generic)) for value in values):
        return np.asarray(values)
    return np.asarray(values, dtype=object)


class ProgramSource(Source):
    """A frame over a ``ROOT::RDF::RDataSource`` a macro declared itself."""

    data_source = "custom"

    def __init__(self, source: Any, slots: int = 1) -> None:
        self.source = source
        self._slots = max(1, int(slots))
        self.source.SetNSlots(self._slots)
        self.label = f"Dataframe from datasource {source.GetLabel()}"
        self._sizes: dict[str, str] = {}
        names: list[str] = []
        for each in source.GetColumnNames():
            name = str(each)
            short = short_name(name)
            if short == name:
                names.append(name)
            else:
                self._sizes[short] = name
        self._names = names
        self._types = {name: str(source.GetTypeName(name)) for name in names}
        for short, full in self._sizes.items():
            self._types[short] = str(source.GetTypeName(full))
        self._readers: dict[tuple[str, int], Any] = {}
        self._cursors: dict[str, list[Any]] = {}
        for name in self._types:
            self._ask(name)
        self._ranges = self._spans()

    def _spans(self) -> list[tuple[int, int, int]]:
        """Every range the source offers, once, with the slot ROOT would give it: one range per
        slot per call, and an empty answer the end of the data.

        ROOT documents that a range is never offered twice, and a source that answers with
        only ranges already taken has nothing left to give: an endless stream of one range is
        what a translated source's ``std::move`` of its own list leaves - a move does not empty
        the list here - so the repeated range is the end of the data, not more of it.
        """
        self._initialise()
        found: list[tuple[int, int, int]] = []
        while True:
            given = self.source.GetEntryRanges()
            pairs = [(int(pair.first), int(pair.second)) for pair in given]
            taken = {(low, high) for low, high, _ in found}
            if not pairs or all(pair in taken for pair in pairs):
                return found
            found.extend((low, high, at % self._slots) for at, (low, high) in enumerate(pairs))

    def _initialise(self) -> None:
        """ROOT's ``Initialize``: called before every event loop, for the source to put its
        cursor back. A source of a program's own that declares none has ROOT's no-op to run,
        and not xrdroot's - the base here resets the cursor of a table it holds, and a
        program's source holds none."""
        if _overrides(self.source, "Initialize"):
            self.source.Initialize()

    def __len__(self) -> int:
        return sum(high - low for low, high, _ in self._ranges)

    def names(self) -> list[str]:
        return [*self._names, *self._sizes]

    def readable(self) -> list[str]:
        """What a ``Snapshot`` or an ``AsNumpy`` takes when nobody says which: ROOT never
        writes a size column it derived itself, only the collections they count."""
        return list(self._names)

    def cxx_type(self, name: str) -> str | None:
        return self._types.get(name)

    def describe(self) -> str:
        return self.label

    def read(self, name: str, start: int, stop: int) -> Any:
        asked = self._sizes.get(name, name)
        kind = self._types[name]
        return _column([self._value(asked, kind, slot, entry)
                        for slot, entry in self._entries(start, stop)], kind)

    def _yield_span(
        self, low: int, high: int, slot: int, number: int, start: int, stop: int
    ) -> Iterator[tuple[int, int]]:
        """Initialise ``slot`` for ``[low, high)`` and yield entries within ``[start, stop)``."""
        self.source.InitSlot(slot, low)
        first = low + max(0, start - number)
        last = min(high, low + (stop - number))
        for entry in range(first, last):
            yield slot, entry

    def _entries(self, start: int, stop: int) -> Iterator[tuple[int, int]]:
        """The slots and the entries ``start`` up to ``stop``, in the data's own numbering: the
        slot is told the range it starts on and each entry before a reader is asked for it."""
        number = 0
        for low, high, slot in self._ranges:
            if number >= stop:
                return
            size = high - low
            if number + size > start:
                yield from self._yield_span(low, high, slot, number, start, stop)
            number += size

    def _value(self, name: str, kind: str, slot: int, entry: int) -> Any:
        if not self.source.SetEntry(slot, entry):
            raise NotImplementedError(
                f"The data source refused entry {entry} of column {name!r}. xrdroot reads a "
                f"batch of a column whole, so a source that drops entries one at a time is "
                f"not yet supported: skip them with a Filter instead."
            )
        reader = self._readers.get((name, slot))
        if reader is not None:
            return held(reader.TryGet[kind](entry))
        cursors = self._cursors[name]
        return held(held(cursors[min(slot, len(cursors) - 1)]))

    def _ask(self, name: str) -> None:
        """Take the readers of ``name`` from the source, once, before the loop reads it: ROOT
        asks a source for its readers between event loops and never during one."""
        kind = self._types[name]
        name = self._sizes.get(name, name)  # a size column has the source's own name
        if _overrides(self.source, "GetColumnReaders"):
            for slot in range(self._slots):
                reader = self.source.GetColumnReaders(slot, name, kind)
                if reader:
                    self._readers[(name, slot)] = reader
            if self._readers:
                return
        cursors = list(self.source.GetColumnReadersImpl(name, kind))
        self._cursors[name] = cursors or [None]
