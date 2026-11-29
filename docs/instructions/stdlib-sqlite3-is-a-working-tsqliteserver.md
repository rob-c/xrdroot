---
title: "Stdlib sqlite3 is a working TSQLiteServer"
kind: "instruction"
summary: "TSQLiteServer/TSQLResult/TSQLRow/TSQLStatement now run on the stdlib sqlite3 (commit 49974792); watch cursor.description returning None types and ROOT statics needing @staticmethod."
tags: [sql, sqlite3, pyroot, api-coverage, sqlio]
created: "2026-11-29T17:15:04.857Z"
updated: "2026-11-29T17:15:04.857Z"
---
`sqlite3` in the standard library is a working `TSQLiteServer`: `src/xrdroot/pyroot/sql.py` now carries `TSQLServer`, `TSQLiteServer`, `TSQLResult`, `TSQLRow`, `TSQLStatement`, `TSQLTableInfo` and `TSQLColumnInfo`, so ROOT's SQL loop — `Open`, `Query`, `Next` until it answers nothing — runs with no extra package. Committed `49974792`.

```bash
python -c "
from xrdroot.pyroot.sql import TSQLiteServer
s = TSQLiteServer.Open('/tmp/q.db')
s.Exec('CREATE TABLE a (i INTEGER, s TEXT)')
s.Exec(\"INSERT INTO a VALUES (7,'seven')\")
r = s.Query('SELECT * FROM a')
row = r.Next(); print(r.GetFieldName(0), row.GetField(0), r.GetFieldType(0))
"
pytest -q tests/test_pyroot_sql.py        # 12 passed
```

```mermaid
flowchart LR
    A["TSQLiteServer.Open('f.db')"] --> B["sqlite3.connect"]
    B --> C["Query(sql) -> TSQLResult"]
    C --> D["Next() -> TSQLRow -> GetField(i)"]
    B --> E["Statement(sql) -> Bind/Process/GetInt"]
```

## Two traps that cost a debugging round each

| trap | what happens | fix |
|---|---|---|
| `sqlite3` reports `cursor.description[i][1]` as `None` unless `detect_types` is set | every column came back as type 3, and the second as 0 because `str(None)` is `"None"` — truthy | derive the type from the first row's Python value: `int`→1, `float`→2, `bytes`→4, else 3 |
| a ROOT static declared in Python as `def GetDB()` fails `mypy` | `[misc] Method must have at least one argument` | decorate with `@staticmethod` and keep the zero-argument signature |

## Where it lives

`src/xrdroot/pyroot/sql.py`, listed in `pyroot/__init__.py`'s `LATER` submodules so it costs nothing to a macro that never says a SQL name. Tests: `tests/test_pyroot_sql.py` (12). The whole gate ran green: two-part coverage at 100 %, `ruff`, `mypy` on 1074 files, `tools/maintainability.py check` (35 553 functions) and `tools/components.py check` (1074 modules, 12 872 imports, 0 undeclared).
