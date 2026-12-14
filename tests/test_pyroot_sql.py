"""The SQL face of the namespace, run by the stdlib's own sqlite3."""

from __future__ import annotations

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.sql import (
    TSQLColumnInfo,
    TSQLFile,
    TSQLiteServer,
    TSQLResult,
    TSQLRow,
    TSQLServer,
    TSQLStatement,
    TSQLTableInfo,
)


@pytest.fixture()
def server(tmp_path):
    return TSQLiteServer.Open(str(tmp_path / "queries.db"))


def test_a_query_answers_rows_with_their_columns_and_types(server):
    """ROOT's loop is Query then Next until it answers nothing."""
    server.Exec("CREATE TABLE a (i INTEGER, s TEXT)")
    server.Exec("INSERT INTO a VALUES (7, 'seven')")
    result = server.Query("SELECT * FROM a")
    assert (result.GetFieldCount(), result.GetRowCount()) == (2, 1)
    assert (result.GetFieldName(0), result.GetFieldName(1)) == ("i", "s")
    assert (result.GetFieldType(0), result.GetFieldType(1)) == (1, 3)
    row = result.Next()
    assert row is not None
    assert row.GetFields() == ["7", "seven"]
    assert row.GetField(0) == "7"
    assert row.GetFieldLength(1) == 5
    assert result.Next() is None
    result.Close()
    assert result.Next() is None


def test_a_row_and_a_result_say_nothing_outside_their_range():
    """A macro that asks past the end gets ROOT's silence, not an IndexError."""
    row = TSQLRow(["a", None])
    assert row.GetField(5) is None
    assert row.GetFieldLength(1) == 0
    result = TSQLResult(["x"], [["1"]])
    assert (result.GetFieldName(9), result.GetFieldType(9)) == (None, 0)
    assert result.GetFieldName(-1) is None


def test_an_exec_answers_whether_the_statement_ran(server):
    server.Query("CREATE TABLE b (i INTEGER)")
    assert server.Exec("INSERT INTO b VALUES (1)") is True


def test_the_server_names_its_database_and_its_user(server):
    assert server.GetDataBase().endswith("queries.db")
    assert (server.GetHost(), server.GetUser()) == ("", "")
    assert server.GetDBMS() == "SQLite" and server.GetDB() == server.GetDataBase()
    assert server.GetPort() == 0 and server.ServerInfo().startswith("SQLite 3.")
    assert server.IsConnected() is True and TSQLServer().IsConnected() is False
    server.Close()
    assert server.IsConnected() is False


def test_a_bare_server_is_an_interface_and_says_so():
    """TSQLServer is abstract in ROOT: it answers a sentence naming what to open instead."""
    with pytest.raises(UnsupportedFeatureError, match="open a TSQLiteServer"):
        TSQLServer().Query("SELECT 1")


def test_a_server_without_a_connection_says_how_to_make_one():
    with pytest.raises(UnsupportedFeatureError, match="no connection"):
        TSQLiteServer().Query("SELECT 1")
    TSQLiteServer().Close()


def test_open_takes_a_filename_a_url_or_nothing(tmp_path):
    """ROOT's URL spelling is accepted, and no name at all is a full sentence."""
    opened = TSQLiteServer.Open("sqlite://" + str(tmp_path / "url.db"))
    opened.Exec("CREATE TABLE c (i INTEGER)")
    opened.Close()
    with pytest.raises(UnsupportedFeatureError, match="needs a database filename"):
        TSQLiteServer.Open()


def test_a_prepared_statement_binds_its_parameters_and_keeps_its_result(server):
    """The four setters are one Bind, and Get<Type> reads the first row's field."""
    server.Exec("CREATE TABLE d (i INTEGER, x REAL, s TEXT)")
    server.Exec("INSERT INTO d VALUES (4, 1.5, 'four')")
    statement = server.Statement("SELECT i, x, s FROM d WHERE i = ?")
    assert statement.IsValid() is True
    assert statement.Bind(0, 4) is True
    assert statement.Process() == 1
    assert statement.StoreResult() is True
    assert statement.NextResult() is True
    assert statement.NextResult() is False
    assert statement.NextIteration() is False
    assert (statement.GetInt(0), statement.GetDouble(1), statement.GetString(2)) == (4, 1.5, "four")


def test_a_statement_may_be_given_its_sql_after_it_is_made():
    statement = TSQLStatement(None)
    assert statement.IsValid() is False
    assert statement.Prepare("SELECT 1") is True
    assert statement.Prepare() is True
    assert statement.StoreResult() is False
    assert statement.NextResult() is False
    assert (statement.GetInt(0), statement.GetDouble(0), statement.GetString(0)) == (0, 0.0, "0")


def test_the_setters_store_what_their_type_asks_for():
    statement = TSQLStatement(None, "SELECT 1")
    statement.SetInt(0, 3)
    statement.SetDouble(1, 2)
    statement.SetString(2, 7)
    assert statement.SetNull(3) is True
    assert statement.parameters == [3, 2.0, "7", None]


def test_a_tables_columns_carry_their_sql_type(server):
    server.Exec("CREATE TABLE e (i INTEGER, s TEXT)")
    tables = server.GetTables()
    assert [table.GetName() for table in tables] == ["e"]
    assert tables[0].GetColumnsCount() == 2
    column = tables[0].GetColumnInfo(0)
    assert (column.GetName(), column.GetTypeName()) == ("i", "INTEGER")
    assert (column.GetType(), column.GetSQLType()) == (1, "INTEGER")
    assert tables[0].GetColumnInfo(9) is None
    assert [table.GetName() for table in server.GetTables("e%")] == ["e"]
    assert server.GetTables("nope%") == []


def test_a_column_of_an_unknown_type_answers_zero():
    assert TSQLColumnInfo("x", "WEIRD").GetType() == 0
    assert TSQLTableInfo().GetColumnsCount() == 0


def test_connect_opens_the_sqlite_file_of_a_url_and_keeps_what_is_put_in_it(tmp_path):
    url = f"sqlite://{tmp_path / 'kept.db'}"
    first = TSQLServer.Connect(url, "me", "pw")
    assert isinstance(first, TSQLiteServer) and first.GetUser() == "me"
    first.Exec("CREATE TABLE a (i INT, s TEXT, r REAL)")
    first.Exec("INSERT INTO a VALUES (2, NULL, 1e10)")
    first.Close()
    row = TSQLServer.Connect(url, "", "").Query("SELECT * FROM a").Next()
    assert row.GetFields() == ["2", None, "10000000000.0"]  # SQLite's own text of a number


def test_connect_gives_nothing_for_a_file_it_cannot_open_or_a_kind_there_is_not(capfd):
    assert TSQLServer.Connect("nothing://x", "", "") is None
    assert TSQLServer.Connect("sqlite://no/such/dir/x.db", "", "") is None
    assert capfd.readouterr().err == (
        "Error in <TSQLiteServer::TSQLiteServer>: opening of no/such/dir/x.db failed with "
        "error: 14 unable to open database file\n"
    )


def test_connect_to_a_server_there_is_no_client_for_says_so():
    with pytest.raises(UnsupportedFeatureError, match="has no mysql client; it opens SQLite"):
        TSQLServer.Connect("mysql://localhost/test", "nobody", "")


def test_a_file_kept_in_a_databases_tables_is_refused_in_a_sentence():
    with pytest.raises(UnsupportedFeatureError, match="MySQL or an Oracle server"):
        TSQLFile("mysql://localhost/test", "recreate", "name", "word")


def test_a_statement_sqlite_refuses_is_an_error_message_and_no_result(server, capfd):
    assert server.Exec("nonsense") is False and server.Query("bad query") is None
    assert capfd.readouterr().err == (
        'Error in <TSQLiteServer::Exec>: SQL Error: 1 near "nonsense": syntax error\n'
        'Error in <TSQLiteServer::Query>: SQL Error: 1 near "bad": syntax error\n'
    )


def test_a_real_number_is_text_as_sqlite_writes_it():
    """A third has fifteen digits or seventeen, by the version of SQLite."""
    row = TSQLRow([1.5, 2.0, 1e20, 1 / 3])
    assert row.GetFields()[:3] == ["1.5", "2.0", "1.0e+20"]
    assert row.GetField(3).startswith("0.333333333333333")


def test_a_plain_server_runs_no_statement():
    """``TSQLServer`` is the interface the others answer; on its own it has nothing to ask."""
    with pytest.raises(UnsupportedFeatureError, match="only an interface"):
        TSQLServer().Exec("CREATE TABLE a (i INTEGER)")
