---
title: "A new core class must be listed in its module's __all__"
kind: "gotcha"
summary: "A class in pyroot/core/*.py is invisible to xrdroot.pyroot unless its name is in that module's __all__ (core._gather uses importlib over SUBMODULES), and pytest without PYTHONPATH=$PWD/src imports the main checkout instead of the worktree."
tags: [pyroot, exports, all, pytest, worktree]
created: "2026-11-30T01:50:29.442Z"
updated: "2026-11-30T01:50:29.442Z"
---
A class added to a `pyroot/core/*.py` submodule becomes `xrdroot.pyroot.NAME` only when it is listed in **that module's `__all__`** — `pyroot/core/__init__.py` gathers names by `importlib` over its `SUBMODULES` tuple, so a class defined in `randoms.py` but absent from its `__all__` is invisible and raises `AttributeError: ROOT has X; xrdroot.pyroot does not yet` from `pyroot/__init__.py:181`. And run the tests with `PYTHONPATH=$PWD/src` or pytest silently imports the **main checkout** through the editable install, so a worktree change reports as missing.

```bash
# add the class, then its name, in the same file
python - <<'PY'
import pathlib
p = pathlib.Path("src/xrdroot/pyroot/core/randoms.py"); t = p.read_text()
t = t.replace("__all__ = [", '__all__ = [\n    "TRandomEngine",\n    "TStatistic",', 1)
p.write_text(t + open("/tmp/classes.py").read())
PY
ruff check --fix src/xrdroot/pyroot/core/randoms.py       # RUF022 sorts __all__
PYTHONPATH=$PWD/src python -c "import xrdroot.pyroot as R; print(R.TStatistic)"
PYTHONPATH=$PWD/src pytest -q tests/test_pyroot_statistic.py
```

```mermaid
flowchart TD
    A["class in pyroot/core/randoms.py"] --> B{"name in that module's __all__?"}
    B -->|no| C["core._gather skips it"]
    B -->|yes| D["importlib over SUBMODULES imports it into xrdroot.pyroot.core"]
    C --> E["pyroot/__init__.py:181 AttributeError: 'ROOT has X; xrdroot.pyroot does not yet'"]
    D --> F["xrdroot.pyroot.TStatistic works"]
    G["pytest without PYTHONPATH"] --> H["imports /Users/rcurrie/src/xrdroot (editable install), not the worktree"]
```

## Both traps, and what each looked like

| symptom | cause | fix |
|---|---|---|
| `AttributeError: ROOT has TStatistic; xrdroot.pyroot does not yet` after the class was defined and imported by hand | the name was missing from `randoms.py`'s `__all__`, so `core._gather` never saw it | add it to `__all__`; ruff's `--fix` sorts the list |
| the same error with the change provably in the worktree | `pytest` ran without `PYTHONPATH=$PWD/src` and imported the main checkout named in the traceback, `/Users/rcurrie/src/xrdroot/src/xrdroot/pyroot/__init__.py:181` | prefix every run with `export PYTHONPATH=$PWD/src` |

## Landed with this finding

`TStatistic` (weighted `Fill`/`GetMean`/`GetRMS`/`GetStandardDeviation`/`GetMeanErr`/`Merge`/`Print`) and `TRandomEngine` in `src/xrdroot/pyroot/core/randoms.py`, with `tests/test_pyroot_statistic.py` — 26 passed together with the existing randoms tests, mypy and ruff clean. Left uncommitted in the worktree `~/.cache/xrdroot-runs/wt-mf` because the coverage gate could not finish on a saturated host (2650 s stall, 204 load-induced timeouts).
