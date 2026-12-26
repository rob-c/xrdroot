"""The slot readers used by ROOT's in-memory data sources.

A reader may be booked before a lazy result has run. Its slot selects the
current row, while the entry passed to TryGet is the event loop's number.
"""

from __future__ import annotations

import re
from os import PathLike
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
    """The name two spellings of one type are compared by: a ``std::`` prefix and the spaces
    around a pointer's ``*`` name no type - ROOT writes ``void *`` where a ``typeid`` writes
    ``void*`` - and a name the type table knows is its C++ one."""
    from ..ntuple.fields import CPP_ITEMS

    text = name.removeprefix("std::")
    text = CPP_ITEMS.get(text.removesuffix("_t"), text)
    if text in TYPES:
        return str(TYPES[text][1])
    return re.sub(r"\s*\*\s*", "*", text)


class RColumnReaderBase:
    """``ROOT::Detail::RDF::RColumnReaderBase``: what a data source of a program's own hands
    the event loop, which asks it for the address of the slot's value.

    ``GetImpl(entry)`` is the ``void *`` C++ returns - here the object itself, which is what
    a translated ``*reader->TryGet<T>(entry)`` dereferences - and ``TryGet<T>`` is the typed
    pointer it is read as. A reader names a slot of a source rather than holding a value, so
    a copy of it is the same reader: a ``std::vector<std::unique_ptr<RColumnReaderBase>>``
    filled by a test keeps reading the slots the loop sets.
    """

    #: Translated GetColumnReaders<T> dereferences a pointer to the slot value.
    _cint_cell = True

    def GetImpl(self, entry: int) -> Any:
        """The address of the slot's value for ``entry``, as C++'s pure virtual."""
        raise NotImplementedError(
            "A column reader gives its slot's value from GetImpl, as ROOT's does."
        )

    @typed
    def TryGet(self, kind: Any, entry: int) -> Any:
        return self.GetImpl(int(entry))

    def __copy__(self) -> RColumnReaderBase:
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> RColumnReaderBase:
        return self


class _Reader(RColumnReaderBase):
    """Keep a slot and a column together across entry changes and repeated loops."""

    def __init__(self, source: RDataSource, slot: int, name: str) -> None:
        self._source, self._slot, self._name = source, slot, name

    @property
    def value(self) -> Any:
        return self.TryGet(0)

    def GetImpl(self, entry: int) -> Any:
        """The slot's current row of the column, which SetEntry put there."""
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

    @property
    def fNSlots(self) -> int:
        """ROOT's protected ``fNSlots``: the slots the loop runs with - which a source of a
        program's own reads to hand out one range per slot (``RStreamingDS``) - set by
        ``SetNSlots``, as ROOT sets it."""
        return self._slots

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
        """A column's value as the C++ type it has, which is what a reader's pointer names:
        a number as Python's own, and a collection as the ``std::vector`` of its elements -
        a BLOB is a row of bytes, whose ``size()`` a test asks for."""
        value = self._xrd.columns[name][row]
        if isinstance(value, np.generic):
            return value.item()
        if isinstance(value, np.ndarray) and value.ndim == 1:
            return std.vector[value.dtype](value)
        return value

    def _wrong_type(self, name: str, expected: str) -> str:
        return (f'The type selected for column "{name}" does not correspond to column type, '
                f'which is {expected}')

    @typed
    def GetColumnReaders(self, template: Any, slot: Any, name: Any = None, kind: Any = None) -> Any:
        if template is not None:
            return [self._reader(i, str(slot), template) for i in range(self._slots)]
        return self._reader(slot, str(name), kind)

    def _reader(self, slot: int, name: str, kind: Any) -> _Reader:
        expected = str(self.GetTypeName(name))
        if _canonical(expected) != _canonical(str(kind)):
            raise RuntimeError(self._wrong_type(name, expected))
        return _Reader(self, slot, str(name))


class RRootDS(RDataSource):
    """Expose a tree or chain through ROOT's slot-based data source interface."""

    def __init__(self, tree: str, files: Any) -> None:
        from ...rdf import _schema
        from .frame import RDataFrame

        super().__init__()
        self._frame = RDataFrame(str(tree), files)
        self._files_count = self._frame.GetNFiles()
        self._branches = [record.name for record in _schema(self._xrd.table).records]
        self._configured = False

    @property
    def _xrd(self) -> Any:
        return self._frame._inner._graph.source

    def close(self) -> None:
        self._frame.close()

    def _types(self) -> dict[str, str]:
        return {name: self._frame.GetColumnType(name) for name in self._branches}

    def SetNSlots(self, slots: int) -> None:
        if self._configured:
            raise AssertionError(
                "Setting the number of slots even if the number of slots is different from zero."
            )
        super().SetNSlots(slots)
        self._configured = True

    def _value(self, name: str, row: int) -> Any:
        from ...rdf.values import Objects

        rows = self._xrd.read(name, row, row + 1)
        return rows.rows[0] if isinstance(rows, Objects) else rows[0]

    def _wrong_type(self, name: str, expected: str) -> str:
        return f'The type of column "{name}" is {expected} but a different one has been selected.'


def ntuple_column_type(kind: str) -> str:
    """An on-disk cardinality is read by RDF as the integer that holds the count."""
    if kind.startswith("ROOT::RNTupleCardinality<"):
        return kind.partition("<")[2][:-1]
    if kind.startswith("std::vector<"):
        return f"ROOT::VecOps::RVec<{ntuple_column_type(kind[12:-1])}>"
    return kind


def _ntuple_schema(source: Any) -> dict[str, str]:
    """Expose anonymous collections of scalars and the members of anonymous records."""
    fields = {}
    for name in source.names():
        kind = str(source.cxx_type(name))
        if not kind:
            node = source.parts()[0].table[name].node
            item = node.item.field.type
            if not item:
                continue
            kind = f"std::vector<{item}>"
        fields[name] = ntuple_column_type(kind)
    for size in source.size_columns():
        if size.removeprefix("R_rdf_sizeof_") in fields:
            fields[size] = ntuple_column_type(str(source.cxx_type(size)))
    return fields


class RNTupleDS(RDataSource):
    """Expose RNTuple fields, projections and collection sizes through the slot interface."""

    def __init__(self, ntuple: str, files: Any) -> None:
        from ...rdf.sources import Joined, open_named

        super().__init__()
        single = isinstance(files, (str, string, PathLike))
        paths = str(files) if single else [str(p) for p in files]
        source = open_named(str(ntuple), paths)
        if not isinstance(source, Joined):
            source.close()
            raise RuntimeError(f'RNTupleDS: "{ntuple}" is not an RNTuple.')
        self._source = source
        self._files_count = len(source.targets)
        self._schema = _ntuple_schema(source)

    @property
    def _xrd(self) -> Any:
        return self._source

    def _types(self) -> dict[str, str]:
        return self._schema

    def GetTypeName(self, name: str) -> Any:
        if not self.HasColumn(name):
            raise RuntimeError(f'RNTupleDS: There is no column with name "{name}"')
        return super().GetTypeName(name)

    def _value(self, name: str, row: int) -> Any:
        return self._source.read(name, row, row + 1)[0]

    def close(self) -> None:
        self._source.close()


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


def ntuple_callback(frame: Any, function: Any, columns: Any, slot: bool) -> Any:
    """Bind the requested C++ argument types to physical RNTuple fields once per booking."""
    from functools import wraps

    source = frame._graph.source
    if source.data_source != "RNTupleDS":
        return function
    parameters = getattr(function, "__cpp_parameters__", ())[int(slot):]
    conversions = []
    for index, name in enumerate(columns):
        kind = parameters[index][0] if index < len(parameters) else "auto"
        stored = source.cxx_type(name)
        if stored:
            convert = _conversion(name, kind, stored)
            if convert is not None:
                conversions.append((index + int(slot), convert))
    if not conversions:
        return function

    @wraps(function)
    def converted(*args: Any) -> Any:
        values = list(args)
        for position, convert in conversions:
            values[position] = convert(values[position])
        return function(*values)

    converted._rdf_ntuple_rows = True  # type: ignore[attr-defined]
    return converted


def _conversion(name: str, requested: str, stored: str) -> Any:
    from ...cppstd.containers import NUMBERS
    from ..ntuple.fields import field_type

    scalar = NUMBERS.get(requested)
    if scalar and np.dtype(scalar).kind in "iu":
        return _checked_integer(name, np.iinfo(scalar))
    if requested == "auto":
        from .objects import _declared_class

        return field_type(stored).value if _declared_class(stored) is not None else None
    if stored.startswith(("std::vector<", "ROOT::VecOps::RVec<")):
        return _collection_argument(name, requested, stored)
    if requested == stored and requested not in ("std::string", "float", "double", "bool"):
        return field_type(requested).value
    return None


def _checked_integer(name: str, limits: Any) -> Any:
    from ..ntuple.model import RException

    def checked(value: Any) -> int:
        number = int(value)
        if not limits.min <= number <= limits.max:
            raise RException(f"RNTupleDS: integer overflow reading {name!r}.")
        return number

    return checked


def _collection_argument(name: str, requested: str, stored: str) -> Any:
    """A vector can bind to another sequence type with the same element schema."""
    from ..ntuple.fields import field_type

    wanted = field_type(requested)
    actual = field_type(stored)
    compatible = _element(wanted) == _element(actual)
    widening = (_element(actual), _element(wanted)) == ("float", "double")
    if not (wanted.vector or wanted.collection) or not (compatible or widening):
        raise RuntimeError(f'RNTupleDS: invalid type "{wanted.cxx}" for column "{name}" '
                           f'with on-disk type "{stored}"')
    if wanted.vector and "RVec" in requested:
        from .rvec import RVec

        return RVec["double"] if widening else _unchanged
    return wanted.value


def _unchanged(row: Any) -> Any:
    return row


def _element(kind: Any) -> str:
    return str(kind.cxx.partition("<")[2][:-1]).replace(
        "ROOT::VecOps::RVec<", "std::vector<"
    )
