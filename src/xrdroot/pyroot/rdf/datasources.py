"""``RDF::FromCSV`` and ``RDF::FromSqlite``: the arguments ROOT takes, as the sources read.

``FromCSV(file, readHeaders, delimiter, linesChunkSize, colTypes)`` or
``FromCSV(file, options)`` with an ``RCsvDS::ROptions``; a type letter or a
delimiter may come as a one-letter string or as a C ``char``'s number.
"""

from __future__ import annotations

import os
from typing import Any, ClassVar

import numpy as np

from ...rdf.csvsource import CsvOptions, from_csv
from ...rdf.sqlitesource import from_sqlite
from ...rdf.tabular import Columns
from ..core.messages import Info, Warning
from .readers import RDataSource

__all__ = ["RCsvDS", "RSqliteDS", "RLazyDS", "csv_source", "lazy_source", "sqlite_source"]


def _char(value: Any) -> str:
    return chr(value) if isinstance(value, int) else str(value)


def _types(given: Any) -> dict[str, str]:
    """``colTypes``: a map of column names to type letters, or the pairs a braced list gives."""
    pairs = given.items() if hasattr(given, "items") else (given or [])
    return {str(name): _char(letter) for name, letter in pairs}


#: The rest of ``RCsvDS::ROptions``, by the keyword a Python call spells each with -
#: ``RDF.FromCSV(f, leftTrim=True, skipFirstNLines=1, ...)``.
KEYWORDS = {"leftTrim": "fLeftTrim", "rightTrim": "fRightTrim",
            "skipBlankLines": "fSkipBlankLines", "skipFirstNLines": "fSkipFirstNLines",
            "skipLastNLines": "fSkipLastNLines", "comment": "fComment",
            "columnNames": "fColumnNames", "columns": "fColumnNames"}  # fmt: skip


def _by_keyword(options: CsvOptions, given: dict[str, Any]) -> CsvOptions:
    """``options`` with the ROOT options a call named set on it; an unknown name is refused."""
    for name, value in given.items():
        if name not in KEYWORDS:
            raise TypeError(
                f"RDF.FromCSV takes readHeaders, delimiter, linesChunkSize, colTypes or one of "
                f"{', '.join(KEYWORDS)}, not {name}")
        field_name = KEYWORDS[name]
        if field_name == "fComment":
            value = _char(value)
        elif field_name == "fColumnNames":
            value = [str(column) for column in value]
        setattr(options, field_name, value)
    return options


def csv_source(fileName: Any, readHeaders: Any = True, delimiter: Any = ",",
               linesChunkSize: int = -1, colTypes: Any = None, **rest: Any) -> Columns:  # fmt: skip
    """The CSV file's columns, read with ROOT's options; ROOT's warning of any empty integers."""
    if isinstance(readHeaders, CsvOptions):
        options = readHeaders
        options.fDelimiter = _char(options.fDelimiter)
        options.fComment = _char(options.fComment)
        options.fColumnTypes = _types(options.fColumnTypes)
    else:
        options = CsvOptions(fHeaders=bool(readHeaders), fDelimiter=_char(delimiter),
                             fLinesChunkSize=int(linesChunkSize), fColumnTypes=_types(colTypes))
    _by_keyword(options, rest)
    source = from_csv(str(fileName), options)
    source.report = _csv_report
    return source


def _csv_report(chunk: int, rows: int, warning: str | None) -> None:
    """Send diagnostics to the handler in effect when the loop starts."""
    if warning:
        Warning("RCsvDS", "%s", warning)
    if os.environ.get("ROOTDEBUG", "0") == "0":
        return
    what = f"chunk of {chunk} lines of CSV file" if chunk > 0 else "entire CSV file"
    size = chunk if chunk > 0 else rows
    for start in range(0, rows + size, size):
        Info("GetEntryRanges", "Attempted to read %s into memory, %d lines read",
             what, max(0, min(size, rows - start)))


def sqlite_source(fileName: Any, query: Any) -> Columns:
    """The rows the query gives from the SQLite file, SQLite's own complaint as ROOT's
    ``std::runtime_error``: a C++ program catches what SQLite objects to, which Python raises
    as an ``sqlite3.Error`` that no ``catch (std::runtime_error)`` would take."""
    import sqlite3  # a call that reads no SQLite pays nothing for it

    try:
        return from_sqlite(str(fileName), str(query))
    except sqlite3.Error as why:
        raise RuntimeError(str(why)) from why


#: The C++ type of a column of each NumPy kind of number, for a lazy frame's columns.
LAZY_TYPES = {"f": "double", "i": "Long64_t", "u": "ULong64_t", "b": "bool"}


def lazy_source(*pairs: Any) -> Columns:
    """``MakeLazyDataFrame(pair(name, result), ...)``: columns of results ``Take`` booked."""
    columns = {}
    for name, result in pairs:
        taken = result.GetValue() if hasattr(result, "GetValue") else result
        values = taken.data() if callable(getattr(taken, "data", None)) else taken
        columns[str(name)] = np.asarray(values)
    kinds = {name: LAZY_TYPES.get(values.dtype.kind, "std::string")
             for name, values in columns.items()}  # fmt: skip
    return Columns(columns, kinds, "RLazyDS", "LazyDS")


class RCsvDS(RDataSource):
    """Keep chunk boundaries for an event loop consuming a CSV source directly."""

    ROptions = CsvOptions
    _files_count = 1

    def __init__(self, fileName: Any, readHeaders: Any = True, delimiter: Any = ",",
                 linesChunkSize: int = -1, colTypes: Any = None, **rest: Any) -> None:
        super().__init__(csv_source(fileName, readHeaders, delimiter, linesChunkSize,
                                    colTypes, **rest))
        self._chunk = int(getattr(readHeaders, "fLinesChunkSize", linesChunkSize))


class RSqliteDS(RDataSource):
    """Each call advances the SQLite statement by one row."""

    _files_count = 1
    _chunk = 1

    #: The names ROOT gives the types the engine spells its own way: a column whose declared
    #: type SQLite does not keep - ``NULL``, which ``sqlite3_column_decltype`` answers nothing
    #: for - is typed by its first value, and a test compares the name letter by letter.
    NAMES: ClassVar[dict[str, str]] = {"void*": "void *"}

    def __init__(self, fileName: Any, query: Any) -> None:
        super().__init__(sqlite_source(fileName, query))

    def _types(self) -> dict[str, str]:
        return {name: self.NAMES.get(kind, kind) for name, kind in super()._types().items()}

    def SetNSlots(self, slots: int) -> None:
        if slots > 1:
            Warning("SetNSlots", "Currently the SQlite data source faces performance "
                    "degradation in multi-threaded mode. Consider turning off IMT.")
        super().SetNSlots(slots)


class RLazyDS(RDataSource):
    """Expose Take results by name, delaying the loop until the first read."""

    def __class_getitem__(cls, kinds: Any) -> type[RLazyDS]:
        """The Take actions carry the same template arguments as the source."""
        return cls

    def __init__(self, *pairs: Any) -> None:
        super().__init__()
        self._pairs = [(str(name), result) for name, result in pairs]
        self._declared = {name: result._kinds[0] for name, result in self._pairs
                          if getattr(result, "_kinds", ())}

    def _types(self) -> dict[str, str]:
        if len(self._declared) == len(self._pairs):
            return self._declared
        return self._xrd.types

    @property
    def _xrd(self) -> Columns:
        if self._data is None:
            data = lazy_source(*self._pairs)
            if any(len(values) != len(data) for values in data.columns.values()):
                raise RuntimeError("All columns in a lazy data source must have the same length.")
            data.types.update(self._declared)
            self._data = data
        return self._data
