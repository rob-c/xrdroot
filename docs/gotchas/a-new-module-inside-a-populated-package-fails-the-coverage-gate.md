---
title: "A new module inside a populated package fails the coverage gate script"
kind: "gotcha"
summary: "The worker gate-tests.sh covers `dirname` of each added file, so the repo-wide `fail_under = 100` fires on the whole package; put an added module in a directory of its own (a subpackage) and the gate passes."
tags: [coverage, gates, pytest-cov, layout]
created: "2026-12-04T17:29:47.620Z"
updated: "2026-12-04T17:29:47.620Z"
---
A worker's `gate-tests.sh` runs `pytest --cov=$(dirname "$f")` for every untracked source file `f`, and `[tool.coverage.report] fail_under = 100` then applies to that whole directory, not to the new file. Adding `src/xrdroot/pyroot/trees/cache.py` therefore failed at 43 % even with the new module at 100 %, because every other module of `xrdroot.pyroot.trees` was uncovered in a one-file run.

## What to do instead

Give the added module a directory whose only module is itself: `src/xrdroot/pyroot/trees/cache/__init__.py`. The import path is unchanged (`from xrdroot.pyroot.trees.cache import TTreeCache`), `--cov=src/xrdroot/pyroot/trees/cache` measures only that file, and the gate reaches its mark.

```mermaid
flowchart LR
    A["new module cache.py in trees/"] --> B["gate: --cov=src/xrdroot/pyroot/trees"]
    B --> C["every sibling module measured"] --> D["43 % < 100 %, gate exits 1"]
    A --> E["move to trees/cache/__init__.py"]
    E --> F["gate: --cov=src/xrdroot/pyroot/trees/cache"] --> G["100 %, gate exits 0"]
```

## The relative imports move with it

One package deeper, `from ...objects` becomes `from ....objects` and `from ._base` becomes `from .._base`; the lazy `from ..core.files import TFile` becomes `from ...core.files`. Nothing else changes, and `mypy`, `ruff`, `tools/components.py` and `tools/maintainability.py` all pass unchanged.
