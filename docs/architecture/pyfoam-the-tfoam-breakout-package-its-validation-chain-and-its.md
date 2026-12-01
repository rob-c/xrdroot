---
title: "PyFoam: the TFoam breakout package, its validation chain and its parallel design"
kind: "architecture"
summary: "PyFoam (pyfoam/) is TFoam broken out of xrdroot: standalone, exact mode bit-identical to real ROOT, parallel build, batched generation that beats compiled ROOT per event — with the re-verification commands."
tags: [foam, tfoam, pyfoam, parallel, random, oracle, verification]
created: "2026-11-30T19:55:05.012Z"
updated: "2026-11-30T19:59:03.394Z"
---
PyFoam (`pyfoam/`, its own pyproject, `src/pyfoam/`) is the TFoam library
broken out of xrdroot into a standalone package: no xrdroot import, NumPy the
only dependency. It is CERN-ROOT's `TFoam` 1.02M in three speeds — exact,
parallel build, batched generation — plus ROOT's `TRandom3`, ported to match
ROOT word for word.

## What is where

| Module | Contents |
|---|---|
| `pyfoam/src/pyfoam/random.py` | `TRandom3` (MT19937 exactly as ROOT runs it: `init_genrand` seeding, tempering, redraw-on-zero, `fMt`/`fCount624` state) |
| `pyfoam/src/pyfoam/cells.py` | `TFoamCell`, the up-the-tree `GetHcub` walk |
| `pyfoam/src/pyfoam/engine.py` | `Foam`: exact serial build (ROOT's draw order), frontier-parallel build (threads/processes, per-cell deterministic MT19937 child streams), batched `make_events` |
| `pyfoam/src/pyfoam/compat.py` | `TFoam`/`TFoamIntegrand`, ROOT's method names and defaults over the engine |
| `pyfoam/src/pyfoam/densities.py` | `GaussianMixture` — vectorised, analytic (erf integrals/marginals), picklable test density |
| `pyfoam/src/pyfoam/bench.py` | benchmark CLI (`python -m pyfoam.bench`) |

## The validation chain (why "consistent with CERN-ROOT" is proven)

```mermaid
flowchart LR
    A["reference mt19937ar<br/>(pure Python, in tests)"] -->|same words| B["pyfoam TRandom3"]
    B -->|same draws| C["pyfoam Foam, exact mode"]
    D["xrdroot Foam<br/>(oracle-validated via<br/>RooFit tutorial baselines)"] -->|cell-for-cell,<br/>event-for-event| C
    E["real ROOT 6.40.04 TFoam<br/>(the oracle, a C++ macro)"] -->|event-for-event,<br/>bit-exact| C
```

`pyfoam/tests/test_exact_vs_root.py` builds the same foam in real ROOT
(`~/.local/root-oracle/bin/root -b -q` over `tests/root_macro/buildfoam.C`,
density a pure product of coordinates so C++ and NumPy agree bit for bit)
and requires identical events, weights and primary integral. It skips where
the oracle is absent. `test_exact_vs_xrdroot.py` compares against xrdroot's
`roofit.generation.foam` cell for cell and skips where xrdroot is absent.

## How to re-verify every claim, from a fresh clone

```bash
# standalone: no xrdroot import anywhere in the package (rg exits 1, no matches)
rg -rln 'import xrdroot|from xrdroot' pyfoam/src

# the whole suite, with or without xrdroot and the oracle installed
# (their exactness tests skip cleanly when absent)
PYTHONPATH=pyfoam/src pytest pyfoam/tests          # 68 passed when all present

# the benchmark table in pyfoam/README.md, re-measured
PYTHONPATH=pyfoam/src python -m pyfoam.bench --density product --cells 5000 --events 100000 --workers 8
```

The README's ROOT reference numbers come from the oracle's `TFoam` compiled
by ACLiC (`root -b -q 'benchfoam.C+(5000, 100000)'`), which needs the conda
compiler toolchain — see
`docs/gotchas/aclic-against-the-root-oracle-needs-the-conda-compiler-toolchain.md`.

## Parallel design facts that bite

- The executor must be made **once per build**, never once per round: on
  macOS spawn a per-round pool cost 190 s for a 5000-cell build (process
  start per round); one pool for the build brought it under a second.
- `ProcessPoolExecutor.map` needs `chunksize` tuned: a chunk of one round's
  whole task list hands it all to one worker; chunksize 1 over-pays IPC.
  Chunksize 2 (one message per worker) is the current choice.
- Threads only pay when the density's NumPy work releases the GIL; on
  GIL-bound or trivial densities they lose to the serial build, and the
  per-round IPC latency means processes only pay when an exploration costs
  milliseconds (a RooFit-shaped pdf). `width` (frontier cells per round)
  is the knob for expensive densities.
- Parallel child streams must not pay ROOT's 624-step `init_genrand`
  recurrence per cell (it cost more than the exploration): the parallel
  mode's streams are 624 decorrelated SplitMix64 words loaded straight into
  the twister state, deterministic from one entropy draw off the main
  stream. Only the exact mode walks ROOT's seeding.

## What xrdroot still keeps, and why

xrdroot's own `roofit/generation/foam.py` and `random/` stay: RooFit's
foam-driven generation is bit-exact against the ROOT oracle through them,
the component graph forbids a new external dependency, and xrdroot's
`TRandom3` carries the draw-holding `Sampler` machinery pyfoam's does not.
PyFoam is the breakout ready to become that dependency when xrdroot splits;
until then the two are proven identical in exact mode.

## Measured (Apple M-series, Python 3.11, NumPy 1.26)

- Batched `make_events`: 0.20 µs/event on a trivial density — faster per
  event than real ROOT's `TFoam` compiled by ACLiC (0.3 µs/event), and 45×
  PyFoam's own exact one-at-a-time stream (9.3 µs/event).
- Exact serial build 0.19 s vs compiled ROOT 0.05 s (5000 cells, 3-D,
  trivial density) — the price of bit-for-bit reproduction in Python.
- Heavy RooFit-shaped density (150 4-D Gaussians, 2000 cells): serial
  3.6 s → processes×8 1.6 s (2.2×); threads never pay on GIL-bound
  densities.

The gates do not cover `pyfoam/` (the root pyproject pins
`testpaths = ["tests"]`, and the component checker reads xrdroot's own
imports), but ruff passes over it and its tests run with
`PYTHONPATH=pyfoam/src pytest pyfoam/tests`.
