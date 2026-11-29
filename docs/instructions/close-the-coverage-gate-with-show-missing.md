---
title: "Close the coverage gate with `--show-missing`, in two parts"
kind: "instruction"
summary: "Use `coverage report --show-missing` to list untested lines in new code, then run the gate as part A (-n 3, torch/references ignored) plus part B with --cov-append to reach 100%."
tags: [coverage, gate, pytest, mypy, maintainability]
created: "2026-11-28T13:56:38.899Z"
updated: "2026-11-28T13:56:38.899Z"
---
Closing the coverage gate on new code is a loop of three commands, and the one that matters is `coverage report --show-missing`: it names the exact lines and partial branches still untested, so the tests are written against a list instead of a guess. The same pass found two maintainability violations and a mypy error that only appear once the whole tree is gated.

```bash
# 1. what is not covered, in the files you touched
coverage report --show-missing | rg -v "100%"
# 2. the gate itself: part A, then part B appended (references and torch cannot run under xdist)
rm -f .coverage
pytest -q -p no:cacheprovider -n 3 --cov=xrdroot \
  --ignore=tests/test_tmva_learn_networks.py --ignore=tests/test_pyroot_references.py
pytest -q -p no:cacheprovider tests/test_tmva_learn_networks.py tests/test_pyroot_references.py \
  --cov=xrdroot --cov-append
# 3. the rest, which the gate's coverage does not check
ruff check src tests tools && mypy && python tools/maintainability.py check && python tools/components.py check
```

```mermaid
flowchart LR
    A["part A: -n 3, torch and references ignored"] --> T["TOTAL 99% - expected"]
    T --> B["part B: --cov-append of the two ignored files"]
    B --> C["TOTAL 100%"]
    C --> D["ruff, mypy, maintainability, components"]
```

## What each failure in that loop actually means

| symptom | the real cause |
|---|---|
| TOTAL 99 % with `references.py` missing 127 lines | you forgot part B; that file is only covered by `test_pyroot_references.py` |
| one failing test named `test_project_has_no_functions_over_maintainability_limits` | a function you added is over CCN 10, cognitive 15 or npath 200 — split it (extracting `_simplex_step` and `_first` did it) |
| `error: Missing type arguments for generic type "list"` | annotate `list[np.ndarray]`, and keep the line under 100 chars or E501 fires |
| the whole gate "timing out" at 2900 s | machine load, not the suite: the same gate ran in 146 s on a quiet box |

## A trap worth its own line

A method named `_step` inside a class that already sets `self._step = np.full(...)` is unreachable — the attribute wins, and the failure reads `TypeError: 'numpy.ndarray' object is not callable` at the call site, not at the definition. Name methods differently from the attributes they would shadow.
