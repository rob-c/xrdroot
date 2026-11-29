---
title: "io's isolated scope can never report zero, because 169 of its writer arms are reached from above"
kind: "discovery"
summary: "io scope leaves 169 writer.py statements unexercised, all reached only from pyroot and covered there: part 1 leaves 3, part 2 leaves 0 with writer.py and wtree.py 'skipped due to complete coverage'."
tags: [io, writer, coverage, components, isolation]
created: "2026-11-29T00:49:58.983Z"
updated: "2026-11-29T00:49:58.983Z"
---
The `io` component is **fully covered** by the project's own suite, and its isolated test scope can still never report zero. Measured at `ce238989`: the io scope (`[tool.xrdroot.components.tests.io]`, 2 911 tests) leaves **169 statements of `writer.py`** unexercised and nothing else in the component; the same tree's whole suite leaves **3** after part 1 and **0** after part 2, with both `writer.py` and `wtree.py` reported *"skipped due to complete coverage"*.

## Why the isolated number cannot reach zero

`io` sits below `pyroot`, `tmva` and `rf` in the component graph, so an io-scope test may not import them. The arms that remain are the writer's paths a **pyroot-level** call reaches - writing a tree whose column is a declared class, a `TTree.Branch` of a collection, the `TFile.Write` checkpoint - and their tests live in `tests/test_pyroot_trees_*.py` and `tests/test_hist_write.py`.

```text
                 ┌───────────────────────────────┐
  pyroot, tmva ──┤ tests that import them        │  these reach writer's 169
                 └───────────────┬───────────────┘
                                 │ may import
                 ┌───────────────▼───────────────┐
  io scope ──────┤ src/xrdroot/writer.py         │  169 statements unreachable
                 │ (below: core, hist, cppstd)   │
                 └───────────────────────────────┘
```

| run | `writer.py` | what it means |
|---|---|---|
| io scope only (2 911 tests) | 169 unexercised | arms reached only from above io |
| whole suite part 1 (14 898 tests) | 3 (`2405-2407`) | the rest is covered |
| part 2, `--cov-append` (44 tests) | **0** | "2 files skipped due to complete coverage" |

## The three commands that prove it

```bash
cd <worktree> && export PYTHONPATH=$PWD/src
.venv/bin/python -m pytest -q -p no:cacheprovider -n 4 --cov=xrdroot.writer --cov=xrdroot.wtree \
  --ignore=tests/test_tmva_learn_networks.py --ignore=tests/test_pyroot_references.py
.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_tmva_learn_networks.py tests/test_pyroot_references.py --cov=xrdroot.writer --cov-append
.venv/bin/python -m coverage report --include='src/xrdroot/writer.py,src/xrdroot/wtree.py'
```

The third prints `TOTAL 2085 0 584 0 100%` and `2 files skipped due to complete coverage`. **Quote the io scope's figure and this one together.** A future split of `io` into its own project inherits the floor: the writer's pyroot-facing arms then belong to whichever project owns the wrapper. This is the `io` instance of `docs/discoveries/an-isolated-component-run-has-a-structural-coverage-floor-at-the.md`, with the numbers.
