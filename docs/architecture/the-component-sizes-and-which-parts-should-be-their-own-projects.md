---
title: "map and sizes"
kind: "architecture"
summary: "The 18 components by size and fan-in, the internal re-split that follows, and a measured plan for each part that should be its own product: crossings to close, packaging, tests, acceptance, and milestones."
tags: [architecture, components, sizes, packaging, split, plan]
created: "2026-11-29T00:00:00.000Z"
updated: "2026-11-29T00:00:00.000Z"
---

A plan for cutting this tree into products, built on numbers rather than intuition. Everything
below is measured on the current `main` with `python tools/components.py sizes --markdown`,
`python -c "import sys, xrdroot.x; print(len(sys.modules))"`, and a scan of the contract's own
import graph for each candidate's *crossings* - the `xrdroot.*` modules a candidate would still
need after the cut.

## Where the weight is

18 components, 1 069 files, **197 439 code lines**. `pyroot` is 27.8 % of it, and three of the
eighteen carry 53 % between them - so the tree's weight is not where its boundaries are.

| | lines | share | | | lines | share |
|---|---:|---:|---|---|---:|---:|
| pyroot | 54 887 | 27.8 % | | rdf | 5 417 | 2.7 % |
| io | 24 940 | 12.6 % | | app | 4 095 | 2.1 % |
| roofit | 24 180 | 12.2 % | | spectrum | 3 166 | 1.6 % |
| pycxx | 14 441 | 7.3 % | | histfactory | 2 263 | 1.1 % |
| hist | 13 905 | 7.0 % | | geom | 1 302 | 0.7 % |
| tmva | 13 411 | 6.8 % | | fits | 417 | 0.2 % |
| graphics | 10 112 | 5.1 % | | cppyy | 316 | 0.2 % |
| roostats · core · pycint · cppstd | 6 738 · 6 428 · 5 758 · 5 663 | 3.4-2.9 % | | **total** | **197 439** | 100 % |

Fan-in from `[tool.xrdroot.components].ownership.*.depends` says which components are
load-bearing: **core 14, hist 10, cppstd 7, io 7**, roofit 5, geom/roostats 4, everything else 3
or less.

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

- **`pyroot` is a monolith of facades.** 297 files and 54 887 code lines, but it is twelve
  independent per-engine adapters sharing one name: `core/` 23 981, `trees/` 6 711, `graphics/`
  5 307, `geom/` 2 537, `rdf/` 1 990, `histv7/` 1 658, `_distrdf/` 1 567, `linalg/` 1 503,
  `ntuple/` 1 469, `roostats/` 1 268, `spectra/` 1 047, `rcanvas/` 773. Every one of those is an
  adapter for exactly one engine, so the contract cannot say which engine a `pyroot` file belongs
  to and every engine change reads as a change to the facade. Each is already the size of a
  component (`fits` 417, `cppyy` 316).
- **`io` is four things in 32 flat modules**: the file format (`file`, `streamers`, `objects`,
  `interp`), the tree reader (`tree`, `leaflist`, `kinds`, `known`, `chain`, `friends`,
  `treedraw`, `scan`), the writer (14 modules, 7 014 lines), and RNTuple plus
  `transport`/`remote`/`image`/`merging`. `winfo` alone is 7 624 lines - 26 % of `io` - and it is
  a *generated table* (`tools/harvest_infos.py`), not logic.
- **`core` is a shared base and a primitive library at once.** 6 428 lines, 14 importers, but
  `plugins`/`errors`/`library`/`display` are cross-cutting infrastructure while
  `buffer`/`random`/`stats`/`numerics`/`special*` are algorithms. Everything depends on the first
  group; almost nothing needs all of the second.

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
| `io-format` | `file`, `streamers`, `objects`, `interp` | ~4 048 with the helpers below | core |
| `io-tree` | `tree`, `leaflist`, `kinds`, `known`, `chain`, `friends`, `treedraw`, `scan` | ~3 000 | core, hist |
| `io-write` | the fourteen writer modules | 7 014 | core, hist |
| `io-rntuple` | `rntuple` | ~1 000 | core |
| `io-transport` | `transport`, `remote`, `image`, `merging` | ~1 500 | core |
| `winfo` (data) | `winfo` | 7 624 | none |
| `canvas` | `canvas/` | 6 880 | core, hist |
| `plot` | `plot/` | 3 232 | canvas, optional backends |
| `roofit-core` | `roofit/` minus fitting and plot | ~19 000 | core, hist, io |
| `roofit-fit` | `roofit/fitting/` | 2 928 | roofit-core |

`pyroot/core/` (24 k) is the one piece still too big for a single component; it splits by surface
the same way - `reflection` 2 233, `jsonbuffer` 1 400, `files` 1 080, `declared` 983,
`mathtools` 894, `collections` 869, `funcs` 726, `graphs` 688, `troot` 680, `tkde` 607,
`vectors` 560.

## Which parts would work as separate sub-projects

Ordered by how little they need from the rest:

1. **`cppstd` + `pycxx`** - 5 663 + 14 441 lines, and neither imports ROOT. Product: *a C++
   interpreter in Python*; the widest reuse here, since it serves anyone porting C++ to Python.
2. **`xrdroot-file`** - the format half of `io` on `core` alone: read and write ROOT files with no
   histograms involved.
3. **`xrdroot-winfo`** - 7 624 lines of generated streamer table with no logic; a data wheel on
   ROOT's release cadence and the single biggest file-shaped thing in the tree.
4. **`xrdroot-canvas`** - `canvas/` (6 880): a ROOT-compatible rasteriser and font/TLatex layout;
   stands alone as "draw ROOT primitives to PNG".
5. **`xrdroot-tmva`** - 13 411: learners plus the weight-file format; needs `io` for trees.
6. **`xrdroot-roofit`** - `roofit` + `roostats` + `histfactory`, 33 181 lines: the most valuable
   product and the most coupled.
7. **`xrdroot-base`** - `errors` + `plugins`: a few hundred lines every other distribution would
   depend on. Not a product, a prerequisite.
8. **`xrdroot-cling`** - `pycint` + `cppyy` (6 074): ROOT's dialect of the interpreter; only
   marketable once `pyroot` has split.

What each one crosses today, which is the work a cut really needs:

| Candidate | Modules in | Code lines | Crosses to |
|---|---:|---:|---|
| `cppstd` + `pycxx` | 97 | 20 104 | **nothing** |
| reader half of `io` | 8 | 4 048 | 12 top-level modules: `hist`, `function`, `graph`, `efficiency`, `profile`, `entries`, `image`, `rntuple`, `rootarrays`, `cxx`, `errors`, `plugins` |
| `canvas` | 42 | 6 880 | 14: `plot`, `hist`, `geom`, `function`, `limits`, `errors`, `efficiency`, `graph`, `scatterplot`, `stacks` |
| `tmva` | 83 | 13 411 | 14: `hist` (7 modules), `random` (7), `writer` (4), `file` (3), `plugins`, `formula`, `wtree`, `wupdate` |
| `roofit` + `roostats` + `histfactory` | 226+36+15 | 33 181 | `hist`, `io`, `core`, `cppstd` |
| `errors` + `plugins` | 2 | 419 | none as imports; the scan sees only registration *names* |

## The five rules a product must pass

1. **It is useful without ROOT.** `cppstd`+`pycxx` pass; `winfo` passes (a table); `xrdroot-file`
   passes once histograms are injected rather than imported.
2. **It crosses no boundary it does not declare.** `cppstd`+`pycxx` cross to **zero** modules
   outside themselves; `xrdroot-file` crosses to 12 and `canvas` to 14 - both must be closed
   before a cut.
3. **Its import is cheap.** `import xrdroot` is 64 modules/52 ms, `xrdroot.cppstd` 65/55,
   `xrdroot.roofit` 65/77 (lazy), but `xrdroot.pycxx` is **308 modules/577 ms** and
   `xrdroot.pyroot` **818/1 304 ms**. A product whose import drags the tree in is not a product.
4. **It has its own suite and gate.** 743 test files exist; the contract declares **93** (cppstd
   13, pycxx 15, core 5, io 5, hist 55). A cut needs its tests *and* a coverage gate that can run
   alone.
5. **It has one name and one version.** `xrdroot.file` is a flat module inside a package that
   holds 31 others; a product is `rootfile/` with its own `__version__`.

## Project 1 - cxxinpy: the C++ interpreter (`cppstd` + `pycxx`)

**Ship**: 20 104 code lines, 97 files, `cppstd/` (27 files, 5 663) and `pycxx/` (70 files,
14 441). Runtime dependencies: numpy. **Crossings: none** - the only candidate that is already a
product.

```bash
python tools/components.py isolate cppstd pycxx     # fresh process, everything else blocked
```

**Public API**: `cppstd.{containers,objects,strings,streams,random,chrono,regex,variant,optional,stdutil,cells,cmath,printf,stdlib,…}`
for the value semantics, and `pycxx.{translate,run}` plus `pycxx.runtime.*` for executing a
translation; the GoogleTest runtime comes with it. `pycxx/dialect.py`'s `Dialect` interface is the
extension point a consumer fills - ROOT's dialect (`pycint/dialect.py`) is one implementation and
stays behind.

**Steps**
1. `git mv src/xrdroot/cppstd src/cxxinpy/cppstd`, the same for `pycxx`; rewrite
   `xrdroot.cppstd.*`/`xrdroot.pycxx.*` imports (mechanical:
   `rg -l 'xrdroot\.(cppstd|pycxx)' | xargs sed -i '' -e 's/xrdroot\.cppstd/cxxinpy.cppstd/g' -e 's/xrdroot\.pycxx/cxxinpy.pycxx/g'`),
   then `pytest -q -k 'cint or cppstd or pycxx'` is the check.
2. Its own `pyproject.toml` (`deps = ["numpy>=1.22"]`, no extras, `requires-python = ">=3.10"`).
3. Move `tests/cppstd/` (13 files, 4 `.cpp` cases) and `tests/pycxx/` (15 files) into it; add the
   coverage gate (`--cov=cxxinpy`, 100 %).
4. Keep a *thin* `xrdroot/cppstd` shim re-exporting `cxxinpy.cppstd` for one release, so a
   translation written against the old path keeps working; delete it the release after.
5. CI: one workflow, 3.10-3.13 on Linux plus 3.12 macOS, `pytest -q -n 4 --cov`.

**Acceptance**: `pip install cxxinpy` into a clean venv, then
`python -c "import cxxinpy.pycxx as p; print(p.translate('int f(){return 1;}'))"` with no
`xrdroot` installed. **Import budget**: under 620 ms today (308 modules); target under 300 ms by
deferring `pycxx.runtime.gtest` and the parser tables.

**Risk**: that 577 ms import is the one number arguing against calling the product fast - measure
after step 1, before publishing.

## Project 2 - rootfile: the ROOT file format (`io`, histogram-free half)

**Ship** (intended): `file`, `streamers`, `objects`, `interp`, `buffer`, `compression`, `winfo`,
`kinds`, `known`, `rdobjects` - about 5.5 k lines with `winfo` optional as `rootwinfo`.

**Crossings today: 12**, and they are the work. Two are structural, not incidental:

- `objects.py`/`interp.py` **construct histograms and graphs** as they read them. Fix: resolve
  them through `plugins`, which already exists - `streamer_for("TH1D")` asks the registry, which
  `xrdroot` fills with `hist`'s class. A reader with no `hist` installed then answers a plain
  `{members: ...}` dict, which is what a "read the file" user wants anyway.
- `image.py` (PNG/TImage) and `rntuple` belong to other products: `image` is the canvas product's
  decoder, `rntuple` is its own columnar format. Both leave the reader's set.

**Steps**
1. Add `plugins` points `histogram/from-members` and `graph/from-members`; make
   `objects.py`/`interp.py` call `plugins.lookup` with a dict fallback when no provider is
   registered - the same shape as the existing `display`/`plot` points.
2. Split `io` into `io-format` (the reader above), `io-writer` (`writer`, `wbranch`, `wclasses`,
   `wdeclared`, `wdobjects`, `rdobjects`, `wcolumns`, `wmeasure`, `wobjects`, `wpacking`,
   `wtree`, `wupdate`, 7 014), `io-tree` (`tree`, `leaflist`, `chain`, `friends`, `treedraw`,
   `scan`, `kinds`, `known`), `io-rntuple`, `io-transport` (`transport`, `remote`), `io-merge`.
3. Verify with `python tools/components.py sizes` that the reader set crosses only `errors` and
   `plugins`, then `isolate`.
4. Move its tests with it: `rg -l 'xrdroot\.(file|streamers|interp|buffer|compression)' tests`
   says which.
5. Publish as `rootfile` exposing `rootfile.open(url) -> File` and `rootfile.Tree`; keep
   `xrdroot.open_root` as a re-export for one release.

**Acceptance**: `pip install rootfile` (numpy plus an HTTP client) reads a `hsimple.root` and
returns plain dicts for `TH1D` payloads when `xrdroot` is absent, real `TH1D` objects when it is
present.

**Risk**: histogram construction is a third of `objects.py`'s branches; the plugin seam must not
change what `xrdroot` sees when the provider *is* registered - pin that with the existing
round-trip tests before touching it.

## Project 3 - rootwinfo: the generated streamer table (`winfo`, 7 624 lines)

**Ship**: one module, 7 624 code lines, no imports, no logic, regenerated by
`tools/harvest_infos.py`.

**Steps**
1. Move `winfo.py` into a dist `rootwinfo` exposing `rootwinfo.STREAMERS`; the reader imports it
   lazily inside the function that needs it.
2. Version it `ROOT_<major>_<minor>`, regenerate on a schedule in CI, and pin the ROOT tag in
   `tools/harvest_infos.py`.
3. `xrdroot` depends on `rootwinfo>=6.40,<6.41`.

**Acceptance**: `import rootwinfo` is one module under 30 ms; `pip install rootwinfo==6.40.4`.

**Risk**: none technical. It is the easiest cut and pays off first, because a ROOT release
changes only this file.

## Project 4 - rootcanvas: the rasteriser (`canvas`, 6 880 lines)

**Ship**: 42 files. **Crossings today: 14**, one of them a design flaw: `canvas/data.py` imports
`plot.model` and `plot.backends.withmatplotlib` (`from ..plot import picture`), so the renderer
depends on the *plotting* package that is supposed to sit above it.

**Steps**
1. Invert that dependency: move `plot/model.py` (193 lines: `Contour`, `Dots`, `Frame`, `Mesh`,
   `Picture`, `Area`, `Band`) down into `core` as `core/picture.py`; both `canvas` and `plot`
   import it. `canvas` then crosses only `hist`, `geom`, `errors`, `limits`, `function`.
2. Cut `canvas` out as `rootcanvas`, on `hist` (or on `xrdroot-base` plus `picture` if histograms
   are passed as arrays).
3. Take the `tests/test_canvas_*` suite (about 20 files, already comparing pixels with ROOT) - the
   strongest existing suite in the tree.

**Acceptance**: `pip install rootcanvas matplotlib` turns a `TH1D`-shaped dict into a PNG
byte-identical to ROOT's, and the pixel tests keep that promise.

**Risk**: fonts and TLatex metrics are data files; they must ship inside the wheel (`include` in
the build config), not be read from `src/`.

## Project 5 - roottmva: the learners (`tmva`, 13 411 lines)

**Ship**: 83 files (`methods/` 3 565, `dl.py`, `bdt`, `genetic`, `boosting`, the weight-file
reader). **Crossings: 14**, dominated by `hist` (7 modules), `random` (7), `writer` (4), `file`
(3) - it needs the file format for weights and `hist` for datasets.

**Steps**
1. Depend on `rootfile` + `hist` rather than on `io`: the weight reader is a small XML/text
   reader, not the streamer machinery.
2. Cut as `roottmva`; `torch`/`xgboost`/`sklearn` become *its* extras (today `xrdroot`'s `tmva`
   and `pymva` extras).
3. Tests: `tests/test_tmva_*` (38 files).

**Acceptance**: `pip install roottmva` trains and evaluates a BDT from a `rootfile.Tree`; the TMVA
gtest programs keep passing through `xrdroot`.

**Risk**: `methods/` mixes C++-transcribed arithmetic with NumPy fast paths; keep both behind one
class, as today.

## Project 6 - roofit: the statistical stack (`roofit` + `roostats` + `histfactory`, 33 181 lines)

**Ship**: 226 + 36 + 15 files. **Crossings**: `hist`, `io`, `core`, `cppstd` - the most coupled
product and the most valuable.

**Steps**
1. First split *internally* (no dist): `roofit-core` (pdfs 4 899, data 1 207, generation 1 629,
   arg/variables/configfile ~1.7 k), `roofit-fit` (`fitting/` 2 928, `cubature`/`integration`/
   `kronrodrules` ~1.5 k), `roofit-plot` (`plot/` 1 910).
2. Make `roofit` depend on `rootfile` + `hist`, not on the whole `io`.
3. Publish `roofit`, re-exporting `roofit-fit`'s fitter; keep `roostats`/`histfactory` inside it
   until either exceeds ~10 k lines.
4. Tests: `tests/test_roofit_*` (111 files) - the second largest suite.

**Acceptance**: `pip install roofit`, build a `RooGaussian`, `fitTo`, and get the numbers the
oracle run gives; the RooFit tutorials keep passing in the tutorials harness.

**Risk**: `roofit/io` (2 282) is workspace persistence - it belongs with the product, not its plot
extras; keep it importable so a fit-only install needs no plotting dependency.

## Project 7 - xrdroot-base: the shared floor (`errors` + `plugins`, 419 lines)

**Ship**: two modules, 419 code lines, numpy-free. **Crossings**: none as imports; the scan lists
`canvas:Canvas`, `pycint.execute:process_line` and `plot:plot`, which are registration *names*.

**Steps**
1. Move `errors.py` (keeping its `XRootDError` compatibility) and `plugins.py` into
   `xrdroot-base`, keeping the module paths through a re-export for one release.
2. `library.py` and `display.py` stay in `core`: they name optional packages and drawing hooks.
3. Every product depends on `xrdroot-base`; nothing else may.

**Acceptance**: `pip install xrdroot-base` and
`from xrdroot_base import UnsupportedFeatureError, lookup` work with no numpy installed.

## How the repository tracks it

Add a table beside the component contract, so a distribution is declared, not implied:

```toml
[tool.xrdroot.distributions]
cxxinpy    = { components = ["cppstd", "pycxx"],                  deps = ["numpy"] }
rootwinfo  = { data = true }
rootfile   = { components = ["core", "io-format"],                deps = ["numpy", "xrdclient"] }
rootcanvas = { components = ["hist", "canvas"],                   deps = ["numpy", "matplotlib"] }
roottmva   = { components = ["hist", "tmva"],                     deps = ["numpy", "rootfile"] }
roofit     = { components = ["hist", "roofit-core", "roofit-fit"], deps = ["numpy", "rootfile"] }
xrdroot    = { meta = true }                                      # depends on all of them
```

`tools/components.py` grows two checks: `dist check` (every module belongs to exactly one
distribution, and a distribution's modules import only its own or its `deps`' ones) and
`isolate --dist NAME` (a fresh process with the other distributions blocked). The wheel smoke test
that already exists - sdist and wheel installed into a clean venv, a ROOT file written and read
back - becomes the meta-package's acceptance gate.

## Sequencing and effort

| Milestone | Work | Effort | Unblocks |
|---|---|---|---|
| M0 | `dist check`, the `distributions` table, per-dist coverage policy | 1-2 days | everything |
| M1 | `xrdroot-base` (errors, plugins) + `errors.py`'s reference strings cleaned | 1 day | all products |
| M2 | `cppstd`+`pycxx` cut with the re-export shim, own CI workflow, import budget | 3-5 days | the C++ interpreter |
| M3 | `rootwinfo` split + regeneration workflow + version scheme | 2 days | cheap release cadence |
| M4 | `plugins` histogram/graph seams; `io` becomes five components; `rootfile` published | 1-2 weeks | the file-format product |
| M5 | `plot.model` moved below `canvas`; `canvas` published with its pixel suite | 1 week | the renderer |
| M6 | `roofit`'s internal split, then `roottmva` and `roofit` as dists | 2-3 weeks | the analysis products |
| M7 | `pyroot`'s internal split into per-engine adapters (19 components) | 2 weeks | the facade's ownership |

## Non-goals and open decisions

- **Never split `pyroot`'s identity.** However many components its adapters become, one `ROOT`
  namespace, one `gROOT`, one `TFile` - a macro must not care which distribution a class came
  from.
- **Do not fork the numerics.** `cppstd/random`, `core/random` and `core/special*` carry ROOT's
  exact streams and coefficients; a product re-exports them, never reimplements them.
- **Decisions needed from the owner**: (a) does `xrdroot` stay the meta-package name, or become
  the file library with the meta-package renamed (`xrdroot-all`)? (b) publish the C++ interpreter
  as `cxxinpy` or under a neutral `pycxx`? (c) is `roofit` sold as one product with
  `roostats`/`histfactory` inside, or three?
