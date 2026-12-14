"""``TSQLServer`` and its SQLite implementation: SQL over a file, read through ``sqlite3``.

ROOT's SQL face is a small set of abstract classes - a server hands out results, a result
hands out rows, a row hands out fields - with ``TSQLiteServer`` as the implementation for a
``.db`` file. Python's standard library ships exactly that engine, so a macro that queries a
SQLite database runs here with no extra package: ``TSQLiteServer.Open("dummy")`` answers a
server, ``server.Query(sql)`` a result, and ``result.Next()`` the rows one at a time, which
is the loop every ROOT SQL macro writes.
"""

from __future__ import annotations

import functools
import sqlite3
import typing as _typing

from ..errors import UnsupportedFeatureError
from .core.messages import message

__all__ = [
    "TSQLColumnInfo",
    "TSQLFile",
    "TSQLResult",
    "TSQLRow",
    "TSQLServer",
    "TSQLStatement",
    "TSQLTableInfo",
    "TSQLiteServer",
]

#: The SQL types ``sqlite3`` may report, as the ``TSQLServer::EFieldType`` ROOT numbers them.
FIELD_TYPES = {
    "INTEGER": 1,
    "REAL": 2,
    "TEXT": 3,
    "BLOB": 4,
    "NULL": 5,
}


def _type_of(value: _typing.Any) -> str:
    """The SQL type a value reads as, since ``sqlite3`` reports none unless asked to."""
    return {int: "INTEGER", float: "REAL", bytes: "BLOB"}.get(type(value), "TEXT")


def _text(value: _typing.Any) -> str | None:
    """A field as SQLite writes it: a real number is asked of SQLite, whose digits are fifteen
    or seventeen by its version."""
    if not isinstance(value, float):
        return None if value is None else str(value)
    return str(_writer().execute("SELECT CAST(? AS TEXT)", (value,)).fetchone()[0])


@functools.cache
def _writer() -> sqlite3.Connection:
    """A connection to no file, which numbers are written as text by."""
    return sqlite3.connect(":memory:", check_same_thread=False)


class TSQLRow:
    """One row of a result: each field as the text ROOT's ``GetField`` returns."""

    def __init__(self, fields: _typing.Sequence[_typing.Any] = ()) -> None:
        #: The field values in column order, with SQL's ``NULL`` kept as ``None``.
        self.fields: list[_typing.Any] = [_text(value) for value in fields]

    def GetField(self, index: int) -> _typing.Any:
        """One field as text, or ``None`` where the row holds SQL's ``NULL``."""
        return self.fields[index] if 0 <= index < len(self.fields) else None

    def GetFieldLength(self, index: int) -> int:
        """How many characters the field's text holds."""
        field = self.GetField(index)
        return 0 if field is None else len(field)

    def GetFields(self) -> list[_typing.Any]:
        return list(self.fields)


class TSQLResult:
    """A query's answer: its rows, taken one at a time, and the names of its columns."""

    def __init__(self, columns: _typing.Sequence[str] = (),
                 rows: _typing.Sequence[_typing.Sequence[_typing.Any]] = (),
                 types: _typing.Sequence[int] = ()) -> None:  # fmt: skip
        self.columns = [str(name) for name in columns]
        self.rows = [TSQLRow(row) for row in rows]
        self.types = list(types) or [3] * len(self.columns)
        self._next = 0

    def Next(self) -> TSQLRow | None:
        """The next row, or ``None`` once the rows are exhausted - ROOT's own loop."""
        row = self.rows[self._next] if self._next < len(self.rows) else None
        self._next += 1
        return row

    def GetRowCount(self) -> int:
        return len(self.rows)

    def GetFieldCount(self) -> int:
        return len(self.columns)

    def GetFieldName(self, index: int) -> str | None:
        return self.columns[index] if 0 <= index < len(self.columns) else None

    def GetFieldType(self, index: int) -> int:
        return self.types[index] if 0 <= index < len(self.types) else 0

    def Close(self) -> None:
        """A result read into memory needs no closing; ROOT's call is kept for the loop."""
        self._next = len(self.rows)


class TSQLStatement:
    """``TSQLStatement``: a prepared statement, its parameters bound before each iteration."""

    def __init__(self, connection: _typing.Any, sql: str = "") -> None:
        self._connection = connection
        self.sql = str(sql)
        self.parameters: list[_typing.Any] = []
        self.result: TSQLResult | None = None
        self._cursor: _typing.Any = None
        self._at_result = False

    def Prepare(self, sql: _typing.Any = None) -> bool:
        """Name the statement's SQL, or reuse what the constructor fixed."""
        if sql is not None:
            self.sql = str(sql)
        return bool(self.sql)

    def IsValid(self) -> bool:
        return bool(self.sql)

    def Bind(self, index: int, value: _typing.Any) -> bool:
        """ROOT binds one parameter at a time, numbering them from zero as the fields are."""
        while len(self.parameters) <= index:
            self.parameters.append(None)
        self.parameters[index] = value
        return True

    def SetInt(self, index: int, value: int) -> bool:
        return self.Bind(index, int(value))

    def SetDouble(self, index: int, value: float) -> bool:
        return self.Bind(index, float(value))

    def SetString(self, index: int, value: str) -> bool:
        return self.Bind(index, str(value))

    def SetNull(self, index: int) -> bool:
        return self.Bind(index, None)

    def Process(self) -> int:
        """Run the statement, keeping its rows for :meth:`NextResult` to hand out."""
        self._cursor = self._connection.execute(self.sql, list(self.parameters))
        rows = self._cursor.fetchall() if self._cursor.description else []
        columns = [column[0] for column in self._cursor.description or ()]
        self.result = TSQLResult(columns, rows)
        self._at_result = False
        return len(self.result.rows)

    def NextIteration(self) -> bool:
        """One more run of the same SQL; there is only ever one here, so it never repeats."""
        return False

    def NextResult(self) -> bool:
        """Whether there is a result to read: true once per :meth:`Process`."""
        if self._at_result or self.result is None:
            return False
        self._at_result = True
        return True

    def StoreResult(self) -> bool:
        return self.result is not None

    def GetInt(self, index: int) -> int:
        return int(self._field(index))

    def GetDouble(self, index: int) -> float:
        return float(self._field(index))

    def GetString(self, index: int) -> str:
        return str(self._field(index))

    def _field(self, index: int) -> _typing.Any:
        rows = self.result.rows if self.result is not None else []
        field = rows[0].fields[index] if rows and index < len(rows[0].fields) else 0
        return field if field is not None else 0


class TSQLColumnInfo:
    """One column of a table: its name and the SQL type it holds."""

    def __init__(self, name: str = "", type_name: str = "") -> None:
        self.name = str(name)
        self.type_name = str(type_name)

    def GetName(self) -> str:
        return self.name

    def GetTypeName(self) -> str:
        return self.type_name

    def GetType(self) -> int:
        return FIELD_TYPES.get(self.type_name.upper(), 0)

    def GetSQLType(self) -> str:
        return self.type_name


class TSQLTableInfo:
    """One table of a database: its name and its columns."""

    def __init__(self, name: str = "", columns: _typing.Sequence[TSQLColumnInfo] = ()) -> None:
        self.name = str(name)
        self.columns = list(columns)

    def GetName(self) -> str:
        return self.name

    def GetColumnInfo(self, index: int) -> TSQLColumnInfo | None:
        return self.columns[index] if 0 <= index < len(self.columns) else None

    def GetColumnsCount(self) -> int:
        return len(self.columns)


#: The kinds of server ROOT connects to through a client library of theirs.
CLIENTS = frozenset({"mysql", "mysqls", "pgsql", "oracle", "odbc", "odbcn", "odbcd", "sapdb"})


class TSQLServer:
    """``TSQLServer``: the abstract face - a connection hands out query results."""

    classname = "TSQLServer"
    CLASS_TITLE = "abstract SQL server"

    #: The URL or file this server was opened on, and the credentials it was given.
    url = ""
    user = ""
    password = ""

    def Query(self, sql: str) -> TSQLResult | None:
        """Ask the database a question."""
        raise UnsupportedFeatureError(
            "a plain TSQLServer is only an interface; open a TSQLiteServer with "
            'TSQLiteServer.Open("file.db") and query that'
        )

    @staticmethod
    def Connect(url: _typing.Any, user: _typing.Any = "",
                password: _typing.Any = "") -> TSQLServer | None:  # fmt: skip
        """``TSQLServer::Connect("sqlite://file.db", "", "")``: the server of a URL's kind, or
        nothing where it cannot be opened or is of no kind ROOT has."""
        kind = str(url).partition(":")[0]
        if kind in CLIENTS:
            raise UnsupportedFeatureError(
                f"TSQLServer::Connect cannot reach {str(url)!r}, as xrdroot has no {kind} client; "
                'it opens SQLite files, as in TSQLServer::Connect("sqlite://file.db", "", "").'
            )
        return _opened(str(url), str(user)) if str(url).startswith("sqlite://") else None

    def Exec(self, sql: str) -> bool:
        """Run a statement that answers no rows, as ``CREATE TABLE`` does; whether it ran."""
        return self.Query(sql) is not None

    def GetDataBase(self) -> str:
        return self.url

    def GetDBMS(self) -> str:
        """``GetDBMS()``: the kind of database this server speaks to."""
        return "SQLite"

    def GetPort(self) -> int:
        return 0

    def IsConnected(self) -> bool:
        return False

    def GetHost(self) -> str:
        return ""

    def GetUser(self) -> str:
        return self.user

    def GetDB(self) -> str:
        """``GetDB()``: the database that is open, a file for SQLite."""
        return self.url

    def Close(self) -> None:
        """Close the connection."""


class TSQLFile:
    """``TSQLFile``: a file whose objects are rows of a database's tables, which is refused."""

    def __init__(self, dbname: _typing.Any, *_given: _typing.Any) -> None:
        raise UnsupportedFeatureError(
            f"TSQLFile cannot keep objects in {str(dbname)!r}: ROOT keeps them in the tables of a "
            "MySQL or an Oracle server, and xrdroot has a client of neither. Write them to a ROOT "
            "file with TFile, or put their numbers in a table of your own with "
            'TSQLServer::Connect("sqlite://file.db", "", "").'
        )


class TSQLiteServer(TSQLServer):
    """``TSQLiteServer``: SQL over a ``.db`` file, run by Python's ``sqlite3``."""

    classname = "TSQLiteServer"
    CLASS_TITLE = "SQLite server"

    def __init__(self, connection: _typing.Any = None, url: str = "") -> None:
        self._connection = connection
        self.url = str(url)
        self.user = ""
        self.password = ""

    @classmethod
    def Open(cls, url: _typing.Any = "", *_: _typing.Any) -> TSQLiteServer:
        """ROOT's way in: a filename, or the ``sqlite://`` URL a macro writes."""
        name = str(url)
        for prefix in ("sqlite://", "sqlite:"):
            if name.startswith(prefix):
                name = name[len(prefix) :]
                break
        if not name:
            raise UnsupportedFeatureError(
                "TSQLiteServer.Open needs a database filename; pass the .db file to open"
            )
        # each statement is kept as it is run, as SQLite itself does and ROOT leaves it
        return cls(sqlite3.connect(name, isolation_level=None), name)

    def IsConnected(self) -> bool:
        return self._connection is not None

    def ServerInfo(self) -> str:
        """``ServerInfo()``: the library's name and version."""
        return f"SQLite {sqlite3.sqlite_version}"

    def Exec(self, sql: str) -> bool:
        """Run a statement that answers no rows; whether it ran, said on ``stderr`` if not."""
        return self._ran(sql, "Exec") is not None

    def Query(self, sql: str) -> TSQLResult | None:
        """Run one statement and keep its rows; one SQLite refuses gives nothing, and what is
        wrong with it on ``stderr``."""
        return self._ran(sql, "Query")

    def _ran(self, sql: str, method: str) -> TSQLResult | None:
        if self._connection is None:
            raise UnsupportedFeatureError(
                "this TSQLiteServer has no connection; open it with "
                'TSQLiteServer.Open("file.db") rather than the bare constructor'
            )
        try:
            cursor = self._connection.execute(str(sql))
        except sqlite3.Error as wrong:
            message("Error", f"TSQLiteServer::{method}", "SQL Error: 1 %s", str(wrong))
            return None
        columns = [column[0] for column in cursor.description or ()]
        rows = cursor.fetchall() if cursor.description else []
        first = rows[0] if rows else ()
        types = [FIELD_TYPES.get(_type_of(first[index]), 3) for index in range(len(columns))]
        return TSQLResult(columns, rows, types)

    def Statement(self, sql: str = "") -> TSQLStatement:
        """A prepared statement on this connection, ROOT's ``Statement("...")``."""
        return TSQLStatement(self._connection, sql)

    def GetTables(self, wildcard: str = "") -> list[TSQLTableInfo]:
        """Every table, or the ones whose name matches ``wildcard``'s ``%`` pattern."""
        pattern = str(wildcard) or "%"
        cursor = self._connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?", (pattern,)
        )
        tables = []
        for (name,) in cursor.fetchall():
            columns = [
                TSQLColumnInfo(row[1], row[2] or "")
                for row in self._connection.execute(f'PRAGMA table_info("{name}")')
            ]
            tables.append(TSQLTableInfo(name, columns))  # fmt: skip
        return tables

    def Close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None


def _opened(url: str, user: str) -> TSQLServer | None:
    """The SQLite file a URL names, made if it is not there, or nothing where it cannot be."""
    try:
        made = TSQLiteServer.Open(url)
    except sqlite3.Error as wrong:
        message("Error", "TSQLiteServer::TSQLiteServer", "opening of %s failed with error: 14 %s",
                url.removeprefix("sqlite://"), str(wrong))  # fmt: skip
        return None
    made.user = user
    return made
