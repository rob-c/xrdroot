---
title: "A full-suite run segfaults in torch unless KMP_DUPLICATE_LIB_OK is set"
kind: "gotcha"
summary: "A full run dies with Segmentation fault near the end (torch's libomp against numpy's); set KMP_DUPLICATE_LIB_OK=TRUE OMP_NUM_THREADS=1 and delete .coverage, or xdist reports dozens of phantom failures and 0% coverage."
tags: [pytest, torch, openmp, segfault, coverage, gate]
created: "2026-12-01T13:15:27.312Z"
updated: "2026-12-01T13:15:27.312Z"
---
A full `pytest` run on this macOS arm64 machine dies with `Segmentation fault: 11` around 89-99 % — in `tests/test_tmva_learn_networks.py::test_a_deep_network_is_trained_and_answers_as_its_weight_file_does`, or in any xdist worker near the end of the run — while the same file passes when run alone. It is PyTorch's `libomp` meeting the OpenMP runtime that numpy/Accelerate has already loaded, not a failing test, and it is avoided by `KMP_DUPLICATE_LIB_OK=TRUE OMP_NUM_THREADS=1` in front of the run: with both set, the suite completes (15,532 passed, no crash) where three runs without them crashed.

## What it looks like

```text
tests/test_tmva_learn_networks.py::test_a_deep_network_is_trained_... Fatal Python error: Segmentation fault
[gw1] node down: Not properly terminated
```

`xdist` reports the worker as down and the tests it had queued as FAILED, so one crash becomes dozens of apparent test failures — and `--cov` then reports a total well under 100 because the workers died before writing their data. The crash point moves between runs (98th-99th percentile with `-n 4`, the 89th with no xdist at all), which is the tell that it is resource state and not a test.

## The command

```bash
KMP_DUPLICATE_LIB_OK=TRUE OMP_NUM_THREADS=1 \
  .venv/bin/python -m pytest -q -p no:cacheprovider -n 4 --cov=xrdroot
```

## Two consequences for the coverage gate

- A run killed by this crash leaves `.coverage` unusable: the next run reports `Couldn't use data file '.coverage': no such table: arc (SQLITE_ERROR)` and a total of 0. `rm -f .coverage .coverage.*` before re-running, every time.
- Equalising the OpenMP thread count changes nothing about the tests' assertions; the numbers a test compares are computed in Python and NumPy, not in a thread pool.
