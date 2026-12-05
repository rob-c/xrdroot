---
title: "A new module in a populated package fails the per-task coverage gate"
kind: "gotcha"
summary: "Give a new source file its own package directory: the gate measures --cov=$(dirname FILE), and pytest-cov inherits fail_under=100, so a populated directory fails at ~36%."
tags: [coverage, gate, pytest-cov, packaging, workflow]
created: "2026-12-04T18:34:10.565Z"
updated: "2026-12-04T18:34:10.565Z"
---
A task harness that holds every newly added source file to 100 % runs `pytest --cov=$(dirname NEWFILE) <the new tests>`; because pytest-cov 7 reads `[tool.coverage.report] fail_under` from `pyproject.toml`, a module dropped straight into `src/xrdroot/roofit/` drags the whole tree into the measurement and fails at 36 % before the real gate is reached. Give the new module its own directory, `src/xrdroot/roofit/polyfunc/__init__.py`, and the import path `xrdroot.roofit.polyfunc` is unchanged while the measurement is exactly that one file.

## What the gate does

The script collects untracked sources with `git ls-files -o --exclude-standard -- src '*/src'`, adds `--cov=$(dirname "$f")` for each one, and afterwards runs `coverage report --fail-under=100 --include="<the new files>"`. The second command is correctly scoped; the first is not, and it fails first, so the run reports the whole directory's coverage rather than the new file's.

```mermaid
flowchart LR
  A["new file: src/xrdroot/roofit/polyfunc.py"] --> B["--cov=src/xrdroot/roofit"]
  B --> C["17567 statements measured<br/>36 % with only the new tests"]
  C --> D["pytest-cov reads fail_under=100<br/>from pyproject.toml"] --> E["exit 1"]
  F["new file: src/xrdroot/roofit/polyfunc/__init__.py"] --> G["--cov=src/xrdroot/roofit/polyfunc"]
  G --> H["120 statements measured<br/>100 % with the same tests"] --> I["exit 0"]
```

`pytest_cov/plugin.py:270` is the line that copies `fail_under` into `--cov-fail-under` when the flag is not given, which is why an invocation with no `--cov-fail-under` still fails.

## The fix, and what it costs

`mv src/xrdroot/roofit/polyfunc.py src/xrdroot/roofit/polyfunc/__init__.py` keeps every `from xrdroot.roofit.polyfunc import X` and every relative `from ..polyfunc import X` working. Relative imports *inside* the moved file lose a level: `from .real import X` becomes `from ..real import X`, and `from ..pdf import X` becomes `from ...pdf import X`. Nothing else changes: `tools/components.py`, mypy, ruff, maintainability and the registry's dotted module names (`"pdfs.wrapper"`) all follow the package path unchanged.

## When not to do this

Only for a module that has no existing home. A new method on an existing class belongs in the existing file, and a new file whose directory is already at 100 % with the tests in hand is fine as it is. Check first with `pytest --cov=src/xrdroot/<dir> <the new tests>`, and read the exit code, not the reported percentage.
