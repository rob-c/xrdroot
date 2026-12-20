"""``RDF::FromCSV`` and ``RDF::FromSqlite``: the arguments ROOT takes, as the sources read.

``FromCSV(file, readHeaders, delimiter, linesChunkSize, colTypes)`` or
``FromCSV(file, options)`` with an ``RCsvDS::ROptions``; a type letter or a
delimiter may come as a one-letter string or as a C ``char``'s number.
"""

from __future__ import annotations

import os
import re
from collections.abc import Collection
from contextlib import closing
from typing import Any, ClassVar

import numpy as np

from ...cppstd.containers import string
from ...rdf.csvsource import CsvOptions, from_csv
from ...rdf.sources import NTUPLES, Joined
from ...rdf.sqlitesource import DECLARED as SQLITE_TYPES
from ...rdf.sqlitesource import from_sqlite
from ...rdf.tabular import REMOTE, Columns
from ..core.messages import Info, Warning
from ..stl import std
from .readers import RDataSource

__all__ = ["RCsvDS", "RSqliteDS", "RLazyDS", "RNTupleDS",
           "csv_source", "lazy_source", "sqlite_source"]  # fmt: skip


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
        return _declared_as_root_declares(str(fileName), str(query),
                                          from_sqlite(str(fileName), str(query)))
    except sqlite3.Error as why:
        raise RuntimeError(str(why)) from why


#: How ROOT types a column whose declaration SQLite keeps none of: by its first value.
UNTYPED = {int: "Long64_t", float: "double", str: "std::string",
           bytes: "std::vector<unsigned char>"}  # fmt: skip

#: The tables a query reads, by the names after ``FROM`` and ``JOIN``.
TABLES = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][\w$]*)", re.IGNORECASE)


def _declarations(db: Any, query: str) -> dict[str, str]:
    """Each column of the query's tables and the type its ``CREATE TABLE`` declares.

    A column declared with no type at all - ``fnull NULL`` - is answered ``""``, which is
    what ``sqlite3_column_decltype`` - the one thing ROOT's ``RSqliteDS`` types a column
    by - says of it too.
    """
    declared: dict[str, str] = {}
    for table in TABLES.findall(query):
        for row in db.execute(f"PRAGMA table_info({table})"):
            declared[str(row[1])] = str(row[2] or "")
    return declared


def _first_values(db: Any, query: str, names: Collection[str]) -> dict[str, Any]:
    """The first row's own values, of the columns ``names``: as SQLite holds them, before a
    column's type has been decided - a ``NULL`` column's value is no bytes at all."""
    cursor = db.execute(f"SELECT * FROM ({query.strip().rstrip(';')}) LIMIT 1")
    columns = [str(column[0]) for column in cursor.description or []]
    row = cursor.fetchone() or [None] * len(columns)
    return {name: value for name, value in zip(columns, row, strict=False) if name in names}


def _declared_as_root_declares(path: str, query: str, columns: Columns) -> Columns:
    """``columns`` typed as ROOT types them: by the declaration the column's table gives it.

    The engine reads a query's declarations through a temporary view of it, whose
    ``table_info`` reports SQLite's *affinity* for a column the table declares nothing of -
    ``BLOB`` for ``fnull NULL`` - where ROOT asks ``sqlite3_column_decltype`` of the prepared
    statement, is answered nothing, and types the column by its first value. A column the
    first row holds a NULL in is therefore a ``void *``, which is what this kit's readers
    give as a null pointer, and a column a table declares a type ROOT does not know - a
    ``VARCHAR`` - is ROOT's complaint.
    """
    if path.startswith(REMOTE):
        return columns  # a URL is the engine's to fetch; ROOT types what it downloaded
    import sqlite3  # a call that reads no SQLite pays nothing for it

    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        declared = _declarations(db, query)
        names = [name for name in columns.types if name in declared]
        unknown = [declared[name] for name in names
                   if declared[name] and declared[name].upper() not in SQLITE_TYPES]  # fmt: skip
        if unknown:
            raise ValueError(
                f"Unexpected column decl type {unknown[0]!r} in this SQLite query.")
        untyped = [name for name in names if not declared[name]]
        if not untyped:
            return columns
        first = _first_values(db, query, untyped)
    for name in untyped:
        kind = UNTYPED.get(type(first.get(name)), "void*")
        columns.types[name] = kind
        if kind == "void*":  # a null pointer of every row, as SQLite reads no bytes for one
            columns.columns[name] = np.full(len(columns.columns[name]), None, dtype=object)
    return columns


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


#: What ROOT's ``RNTupleDS`` calls the columns of a collection of numbers: an ``RVec`` of
#: them. A collection that is not a vector - a ``std::set``, a ``std::map`` - keeps the type
#: name the file records it with.
VECTORS = ("std::vector<", "ROOT::VecOps::RVec<", "std::array<")

#: ``ROOT::RNTupleCardinality<T>``: a count of a collection, which is a ``T`` to a frame.
CARDINALITY = "ROOT::RNTupleCardinality<"


def _elements(node: Any) -> str:
    """The C++ type of a collection's column as ROOT's ``RNTupleDS`` spells it: an ``RVec``
    of the item - or of the item's own ``RVec``, for a collection of collections."""
    from pyrootfile.rntuple.fields import Cardinality, Collection, Leaf

    if isinstance(node, Cardinality):
        inner = node.field.type
        return inner[len(CARDINALITY) : -1] if inner.startswith(CARDINALITY) else inner
    if isinstance(node, Collection) and node.field.type.startswith(VECTORS):
        inner = node.item.field.type if isinstance(node.item, Leaf) else _elements(node.item)
        return f"ROOT::VecOps::RVec<{inner}>"
    return str(node.field.type)


def _files_of(files: Any) -> list[str]:
    """The files an ``RNTupleDS`` is made of: one name, a ``std::vector`` of them, or a list."""
    if isinstance(files, (str, os.PathLike)):
        return [str(files)]
    return [str(each) for each in files]


class RNTupleDS(Joined):
    """``ROOT::RDF::RNTupleDS``: an RNTuple (or a chain of them) as columns, with sizes.

    ROOT's own data source over an RNTuple - one file or a chain of them, and a tree in a
    subdirectory by its path - which lists every top-level field, every record member under
    it as ``record.member``, and the ``R_rdf_sizeof_<field>`` column of every collection,
    which ``#<field>`` asks for and which no column list names.

    ``Joined`` already is what a chain of RNTuples is - a name and the files it is in, read
    end to end - so this is that, with the names ROOT's data source answers to.
    """

    def __init__(self, name: Any = "", files: Any = None) -> None:
        self._name = str(name)
        super().__init__(self._name, _files_of(files))
        self._slots = 1

    def SetNSlots(self, slots: Any) -> None:
        """``SetNSlots(n)``: how many worker slots the loop reads the RNTuple with, which
        changes nothing here - a batch of a column is read whole, whatever the slots."""
        self._slots = max(1, int(slots))

    @property
    def fNSlots(self) -> int:
        return self._slots

    # -- what ROOT's frame and a macro ask a data source -----------------------------

    def GetLabel(self) -> str:
        return NTUPLES

    def GetColumnNames(self) -> Any:
        """Every column of the RNTuple, the size columns of its collections among them."""
        return std.vector("string")([*self.names(), *self.sizes()])

    def GetTopLevelFieldNames(self) -> Any:
        """The fields the RNTuple has at its top: no member of a record and no size column."""
        return std.vector("string")(list(self._fields()))

    def HasColumn(self, name: Any) -> bool:
        return str(name) in self.names() or str(name) in self.sizes()

    def GetTypeName(self, name: Any) -> Any:
        wanted = str(name)
        if not self.HasColumn(wanted):
            raise RuntimeError(f'RNTupleDS: There is no column with name "{wanted}"')
        return string(self._type_of(wanted))

    def GetNFiles(self) -> int:
        return len(self.targets)

    def Initialize(self) -> None:
        """``Initialize()``: before every event loop, the cursor is at the first entry."""
        self._size = len(self)

    def _types(self) -> dict[str, str]:
        return {name: self._type_of(name) for name in [*self.names(), *self.sizes()]}

    def _type_of(self, name: str) -> str:
        """A column's type as ROOT's ``RNTupleDS`` names it, from the field it reads."""
        node = self._table()[name].node
        return _elements(node)

    def _fields(self) -> list[str]:
        table = self._table()
        return [str(name) for name in table.keys()]

    def _table(self) -> Any:
        """The RNTuple the first file holds, whose schema every column is named from."""
        return self.parts()[0].table
