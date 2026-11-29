---
title: "The component sizes, and which parts should be their own projects"
kind: "architecture"
summary: "Sizes and fan-in say `pyroot` (27.8 %, twelve adapters in one name) and `io` (four things in flat modules) are the mis-cut components; cppstd+pycxx, the ROOT file reader, winfo and canvas rank best as separate projects."
tags: [architecture, components, sizes, packaging, split]
created: "2026-11-29T14:22:47.574Z"
updated: "2026-11-29T14:22:47.574Z"
---
Measured today with `python tools/components.py sizes --markdown`: 18 components, 1 069 files, 197 439 code lines. `pyroot` is 27.8 % of it, and three of the eighteen carry 53 % between them — so the tree's weight is not where its boundaries are. Fan-in from `[tool.xrdroot.components].ownership.*.depends` says which components are load-bearing: **core 14, hist 10, cppstd 7, io 7**, roofit 5, geom/roostats 4, everything else 3 or less.

```mermaid
flowchart TB
  subgraph today["today: pyroot swallows every adapter"]
    pyroot["pyroot 54 887 (27.8%)<br/>core 23 981 · trees 6 711 · graphics 5 307<br/>geom 2 537 · rdf 1 990 · histv7 1 658<br/>distrdf 1 567 · linalg 1 503 · ntuple 1 469<br/>roostats 1 268 · spectra 1 047 · rcanvas 773"]
  end
  subgraph proposed["proposed: one adapter component per engine"]
    p0["pyroot<br/>the ROOT namespace + core/"]
    p1["pyroot-trees → io"]
    p2["pyroot-graphics → graphics"]
    p3["pyroot-rdf → rdf"]
    p4["pyroot-linalg → core"]
  end
  today --> proposed
```

## The three problems the sizes show

- **`pyroot` is a monolith of facades.** 297 files and 54 887 code lines, but it is twelve independent per-engine adapters sharing one name: `core/` 23 981, `trees/` 6 711, `graphics/` 5 307, `geom/` 2 537, `rdf/` 1 990, `histv7/` 1 658, `_distrdf/` 1 567, `linalg/` 1 503, `ntuple/` 1 469, `roostats/` 1 268, `spectra/` 1 047, `rcanvas/` 773. Every one of those is an adapter for exactly one engine, so the contract cannot say which engine a `pyroot` file belongs to and every engine change reads as a change to the facade. Each is already the size of a component (`fits` 417, `cppyy` 316).
- **`io` is four things in 32 flat modules**: the file format (`file`, `streamers`, `objects`, `interp`), the tree reader (`tree`, `leaflist`, `kinds`, `known`, `chain`, `friends`, `treedraw`, `scan`), the writer (14 modules, 7 014 lines), and RNTuple plus `transport`/`remote`/`image`/`merging`. `winfo` alone is 7 624 lines — 26 % of `io` — and it is a *generated table* (`tools/harvest_infos.py`), not logic.
- **`core` is a shared base and a primitive library at once.** 6 428 lines, 14 importers, but `plugins`/`errors`/`library`/`display` are cross-cutting infrastructure while `buffer`/`random`/`stats`/`numerics`/`special*` are algorithms. Everything depends on the first group; almost nothing needs all of the second.

## A more optimal internal split

Same distribution, more components, every one between 0.5 k and 7 k lines:

| Proposed | From | Code lines | Depends on |
|---|---|---:|---|
| `pyroot` | `pyroot/__init__`, `pyroot/core/` | ~24 000 | all engines (the aggregator) |
| `pyroot-trees` | `pyroot/trees/` | 6 711 | io |
| `pyroot-graphics` | `pyroot/graphics/` | 5 307 | graphics |
| `pyroot-geom` | `pyroot/geom/` | 2 537 | geom |
| `pyroot-rdf` | `pyroot/rdf/`, `pyroot/_distrdf/` | 3 557 | rdf |
| `pyroot-histv7` | `pyroot/histv7/`, `pyroot/rcanvas/` | 2 431 | hist |
| `pyroot-linalg` | `pyroot/linalg/` | 1 503 | core |
| `pyroot-ntuple` | `pyroot/ntuple/` | 1 469 | io |
| `pyroot-roostats` | `pyroot/roostats/`, `pyroot/spectra/` | 2 315 | roostats, spectrum |
| `io-format` | `file`, `streamers`, `objects`, `interp` | ~2 500 | core |
| `io-tree` | `tree`, `leaflist`, `kinds`, `known`, `chain`, `friends`, `treedraw`, `scan` | ~3 000 | core, hist |
| `io-write` | the fourteen writer modules | 7 014 | core, hist |
| `io-rntuple` | `rntuple` | ~1 000 | core |
| `io-transport` | `transport`, `remote`, `image`, `merging` | ~1 500 | core |
| `winfo` (data) | `winfo` | 7 624 | none |
| `canvas` | `canvas/` | 6 880 | core, hist |
| `plot` | `plot/` | 3 232 | canvas, optional backends |
| `roofit-core` | `roofit/` minus fitting and plot | ~19 000 | core, hist, io |
| `roofit-fit` | `roofit/fitting/` | 2 928 | roofit-core |

`pyroot/core/` (24 k) is the one piece still too big for a single component; it splits by surface the same way — `reflection` 2 233, `jsonbuffer` 1 400, `files` 1 080, `declared` 983, `mathtools` 894, `collections` 869, `funcs` 726, `graphs` 688, `troot` 680, `tkde` 607, `vectors` 560.

## Which parts would work as separate sub-projects

Ordered by how little they need from the rest:

1. **`cppstd` + `pycxx`** — 5 663 + 14 441 lines, and neither imports ROOT: `cppstd` needs numpy, `pycxx` needs `cppstd`, and `python tools/components.py isolate cppstd pycxx` proves it in a fresh process. Product: *a C++ interpreter in Python* — the widest reuse here, since it serves anyone porting C++ to Python, not only ROOT users.
2. **`xrdroot-file`** — the format half of `io` (`file`, `streamers`, `objects`, `interp`, `buffer`, `compression`, `transport`, `remote`): read and write ROOT files with no histograms involved, on `core` alone. About 6 k lines and the part with the largest audience.
3. **`xrdroot-winfo`** — 7 624 lines of generated streamer table with no logic; a data wheel that can be regenerated and released on ROOT's cadence, and the single biggest file-shaped thing in the tree.
4. **`xrdroot-canvas`** — `canvas/` (6 880): a ROOT-compatible rasteriser and font/TLatex layout; stands alone as "draw ROOT primitives to PNG".
5. **`xrdroot-tmva`** — 13 411: learners plus the weight-file format; needs `io` to read trees.
6. **`xrdroot-roofit`** — `roofit` + `roostats` + `histfactory`, 33 181 lines: the statistical stack, the most valuable product and the most coupled (needs `hist` and `io`).
7. **`xrdroot-base`** — `errors`, `plugins`, `library`, `display` from `core`: a few hundred lines every other distribution would depend on. Not a product, a prerequisite.
8. **`xrdroot-cling`** — `pycint` + `cppyy` (6 074): ROOT's dialect of the interpreter; only marketable once `pyroot` has split.

## The order that makes a split possible

- **Flat modules become packages first.** `core` (26), `hist` (20) and `io` (32) are flat module names today; 32 flat files cannot be cut into `io-format`/`io-tree`/`io-write`.
- **Each component's tests move with it.** 93 test files are declared for five components out of roughly 700 in `tests/`; a sub-dist without its own suite and coverage gate has no evidence.
- **The facade imports lazily.** `import xrdroot.pyroot` loads 684 modules in 536 ms against 64 modules/5 ms for `import xrdroot`; a sub-distribution whose import drags all eighteen components in gains nothing.
- **`xrdroot-base` is extracted before anything else leaves.** `cppstd`+`pycxx` need nothing, but `xrdroot-file` and `xrdroot-canvas` would otherwise depend on the whole of `core`, including the plugins registry they do not use.
- **Then the cut, in this order**: `cppstd`+`pycxx` (no ROOT), `winfo` (data), the `io` reader, `canvas`, `tmva`, `roofit`. A multi-dist cutover was already tried once and replaced by internal modularisation (`docs/history/modularisation-plan-2026-10.md`); the difference now is that `tools/components.py` measures and enforces the graph, and `sizes` measures the weight.
