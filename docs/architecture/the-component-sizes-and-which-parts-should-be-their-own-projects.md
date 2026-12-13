---
title: "map and sizes"
kind: "architecture"
summary: "The 18 components by size and fan-in, the internal re-split that follows, and a measured, per-project plan to turn parts of the tree into products: crossings to close, interfaces, packaging, CI, deprecation, risk, milestones."
tags: [architecture, components, sizes, packaging, split, plan]
created: "2026-11-29T00:00:00.000Z"
updated: "2026-11-29T00:00:00.000Z"
---

A plan for cutting this tree into products, built on numbers rather than intuition. Everything
below is measured on the current `main`; each table says the command that reproduces it.

```bash
.venv/bin/python tools/components.py sizes --markdown        # the inventory and the shares
.venv/bin/python tools/components.py check                   # modules, imports, undeclared
.venv/bin/python tools/components.py isolate cppstd pycxx    # a fresh process, the rest blocked
.venv/bin/python -c "import sys, xrdroot.pycxx; print(len(sys.modules))"   # the import budget
```

## 1. The inventory

18 components, 1 069 files, **197 439 code lines**. `pyroot` is 27.8 % of it and three of the
eighteen carry 53 % between them - the weight is not where the boundaries are.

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

Fan-in, from `[tool.xrdroot.components].ownership.*.depends`: **core 14, hist 10, cppstd 7,
io 7**, roofit 5, geom/roostats 4, everything else 3 or less. A component with fan-in 1 can move
without touching anyone; fan-in 14 cannot.

| Measured | Value | How to reproduce |
|---|---:|---|
| modules / imports / undeclared | 1 070 / 12 793 / 0 | `tools/components.py check` |
| `import xrdroot` | 64 modules, 52 ms | `python -c "import sys, xrdroot; print(len(sys.modules))"` |
| `import xrdroot.cppstd` | 65 modules, 55 ms | same, with `xrdroot.cppstd` |
| `import xrdroot.pycxx` | **308 modules, 577 ms** | same, with `xrdroot.pycxx` |
| `import xrdroot.roofit` | 65 modules, 77 ms (lazy) | same, with `xrdroot.roofit` |
| `import xrdroot.pyroot` | **818 modules, 1 304 ms** | same, with `xrdroot.pyroot` |
| test files / declared in the contract | 743 / 93 | `fd -e py '^test_.*' tests \| wc -l`; `[tool.xrdroot.components.tests]` |
| provider points | 46 extensions over 41 points | `[tool.xrdroot.components.extensions]` |
| registrations | 3 callbacks | `[tool.xrdroot.components.registrations]` |

## 2. The three problems the sizes show

- **`pyroot` is a monolith of facades.** 297 files, 54 887 lines, but twelve independent
  per-engine adapters sharing one name: `core/` 23 981, `trees/` 6 711, `graphics/` 5 307,
  `geom/` 2 537, `rdf/` 1 990, `histv7/` 1 658, `_distrdf/` 1 567, `linalg/` 1 503, `ntuple/`
  1 469, `roostats/` 1 268, `spectra/` 1 047, `rcanvas/` 773. Each is an adapter for exactly one
  engine, so the contract cannot say which engine a `pyroot` file belongs to, and every engine
  change reads as a facade change. Each is already component-sized (`fits` 417, `cppyy` 316).
- **`io` is four things in 32 flat modules**: the file format (`file`, `streamers`, `objects`,
  `interp`), the tree reader (`tree`, `leaflist`, `kinds`, `known`, `chain`, `friends`,
  `treedraw`, `scan`), the writer (12 modules, 7 014), and RNTuple plus
  `transport`/`remote`/`image`/`merging`. `winfo` alone is 7 624 lines - 26 % of `io` - and it is
  a generated table (`tools/harvest_infos.py`), not logic.
- **`core` is a shared floor and an algorithm library at once.** 6 428 lines, 14 importers, but
  `plugins`/`errors`/`library`/`display` are infrastructure while
  `buffer`/`random`/`stats`/`numerics`/`special*` are algorithms.

## 3. The internal re-split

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
| `io-format` | `file`, `streamers`, `objects`, `interp`, `kinds`, `known` | 3 302 | core |
| `io-tree` | `tree`, `leaflist`, `chain`, `friends`, `treedraw`, `scan` | ~2 500 | core, hist |
| `io-write` | the twelve writer modules | 7 014 | core, hist |
| `io-rntuple` | `rntuple` | ~1 000 | core |
| `io-transport` | `transport`, `remote`, `image`, `merging` | ~1 500 | core |
| `winfo` (data) | `winfo` | 7 624 | none |
| `canvas` | `canvas/` | 6 880 | core, hist |
| `plot` | `plot/` | 3 232 | canvas, optional backends |
| `roofit-core` | `roofit/` minus fitting and plot | ~19 000 | core, hist, io |
| `roofit-fit` | `roofit/fitting/` | 2 928 | roofit-core |

`pyroot/core/` (24 k) splits by surface: `reflection` 2 233, `jsonbuffer` 1 400, `files` 1 080,
`declared` 983, `mathstools` 894, `collections` 869, `funcs` 726, `graphs` 688, `troot` 680,
`tkde` 607, `vectors` 560.

## 4. The distribution set

```mermaid
flowchart BT
  base["xrdroot-base<br/>errors, plugins · 419 lines"]
  cppstd["cppstd 5 663"]
  pycxx["pycxx 14 441"]
  core["core 6 428"]
  hist["hist 13 905"]
  io["io-format + io-tree + io-write<br/>24 940 across five components"]
  products["rootfile · rootcanvas · roottmva · roofit"]
  facade["pyroot 54 887 · pycint 5 758<br/>cppyy 316 · app 4 095"]
  winfo["rootwinfo 7 624<br/>data, no imports"]

  base --> core --> hist --> io --> products --> facade
  cppstd --> pycxx
  winfo -.->|"lazy, inside the reader"| io
  base --> cppstd
```

| Product | Components | Code lines | Runtime deps | Crossings today |
|---|---|---:|---|---|
| `cxxinpy` | cppstd, pycxx | 20 104 | numpy | **none** |
| `rootfile` | core (reader part), io-format, io-tree, winfo (optional) | ~5.5 k + winfo | numpy, an HTTP client | 12 top-level modules |
| `rootwinfo` | winfo | 7 624 | none | none |
| `rootcanvas` | hist, canvas | 20 785 | numpy, matplotlib | 14 (after the `plot.model` move: 6) |
| `roottmva` | hist, tmva | 27 316 | numpy | 14 |
| `roofit` | hist, roofit-core, roofit-fit, roostats, histfactory | 46 000 | numpy | 4 components |
| `xrdroot-base` | errors, plugins | 419 | none | none (names only) |
| `xrdroot` | every component | 197 439 | all of the above | - |

## 5. The interfaces a cut has to respect

A product may reach upward only through a declared provider point. The registry is
`xrdroot.plugins` (`lookup`, `require`, `lookup_loaded`), and 46 extensions over 41 points already
exist; the ones that *cross* a product boundary are the contracts to pin:

| Point | What crosses | Who provides today | Fallback if absent |
|---|---|---|---|
| `canvas.dress` | a histogram or graph asks its style from the canvas | `pyroot/graphics` (3 callbacks) | the primitive keeps its own attributes |
| `canvas.classes`, `canvas.streamer`, `canvas.streamer.custom` | the canvas' streamer and class table | `pyroot/graphics` | `TypeError` naming the point |
| `interpreter.run_source`, `interpreter.process_line` | a macro asks the interpreter to run a file or a line | `pycint` (3 + 2 callbacks) | refused in a sentence: no interpreter installed |
| `session.preloaded` | what the prompt preloads | `app` | empty |
| `display.plot`, `display.html` | drawing a figure in a notebook | `plot`, `plot.notebook` | escaped `repr` |
| `io.workspace`, `io.layouts`, `workspace.maker` | a RooWorkspace is read or written | `histfactory`, `roofit/io` | the file is refused as unsupported |
| `formula.user_function` | a `TF1` calls a Python function | `pyroot` | the formula refuses the name |
| `roofit.binding_name`, `roofit.contour_graph`, `roofit.current_directory`, `roofit.drawn_record` | RooFit finds ROOT names and objects | `pyroot/roofit` | plain Python objects |
| `root.class` | a file names a class only ROOT has | `pyroot` | a plain dict |

Three **registrations** are the other kind of seam: a lower component is handed a callback once,
at import, and never discovers anything. They are the ones a product must keep working when the
provider is installed and degrade without it:

```text
xrdroot.pyroot.stl:_resolve_root_type        -> cppstd.containers.set_type_resolver
xrdroot.pyroot.vectorassign:_rvec_capacity   -> cppstd.vectorassign.register_capacity
xrdroot.pycint.runtime.adapters:_rvec        -> cppstd.cmath.set_vector_result
```

`xrdroot-base`'s whole API is the two modules: `UnsupportedFeatureError`, `FormatError`,
`XRootDError` (its compatibility base) from `errors`, and `lookup`, `require`, `lookup_loaded`,
`register` from `plugins`. It must import **numpy-free** and name no other component.

`rootfile`'s reader protocol is four names: `open(url) -> File`, `File.keys()`,
`File.tree(name) -> Tree`, `Tree.iterate(branches, step)`; a histogram payload comes back as a
dict when no `histogram/from-members` provider is registered, and as the provider's object when
one is.

## 6. Project 1 - cxxinpy: the C++ interpreter (`cppstd` + `pycxx`)

**Ship**: 97 files, 20 104 lines, and it *crosses nothing* - the only candidate that is already a
product.

| `cppstd/` | lines | `pycxx/` | lines |
|---|---:|---|---:|
| containers.py | 1 540 | runtime/ | 1 921 |
| stdlib.py | 569 | emit_expr.py | 1 076 |
| objects.py | 499 | emit_stmt.py | 922 |
| cells.py | 301 | emit_calls.py | 810 |
| cmath.py · streams.py · strings.py | 251 · 248 · 223 | parse_decl.py · instantiate.py · parse_expr.py | 721 · 610 · 579 |
| threads.py · cformat.py · chrono.py | 203 · 202 · 161 | parse_stmt.py · program.py · emit_classes.py | 547 · 477 · 472 |
| the remaining 15 modules | 1 069 | the remaining 32 modules | 4 699 |

**Public API**: `pycxx` already declares its 17 names - `translate`, `translate_file`,
`translation`, `Translation`, `run_source`, `run_program`, `run_line`, `Dialect`, …; `cppstd` has
no `__all__` today, so the cut writes one from what `pycxx` and `pycint` actually import (the
contract's import scan answers that list exactly). `Dialect` (`pycxx/dialect.py`) is the extension
point; ROOT's dialect stays behind in `pycint`.

**Packaging**

```toml
[project]
name = "cxxinpy"
requires-python = ">=3.10"
dependencies = ["numpy>=1.22"]

[tool.hatch.build.targets.wheel]
packages = ["src/cxxinpy"]
```

`py.typed` in both packages; version single-sourced from `cxxinpy/__init__.py`; no extras - a
user who wants GoogleTest gets it in the runtime already.

**Steps**
1. `git mv src/xrdroot/cppstd src/cxxinpy/cppstd`, `git mv src/xrdroot/pycxx src/cxxinpy/pycxx`.
2. Rewrite the imports:
   `rg -l 'xrdroot\.(cppstd|pycxx)' src tests tools | xargs sed -i '' -e 's/xrdroot\.cppstd/cxxinpy.cppstd/g' -e 's/xrdroot\.pycxx/cxxinpy.pycxx/g'`.
   Then `pytest -q -k 'cint or cppstd or pycxx'` and `tools/components.py check` (the contract's
   `ownership.cppstd` and `ownership.pycxx` entries become `cxxinpy.*`).
3. `git mv tests/cppstd tests/pycxx` into the product (13 + 15 files, 4 `.cpp` cases);
   `tests/cppstd/cases` stay as the clang-diff fixtures (`tools/cppdiff.py` reads them).
4. Add a two-release shim `src/xrdroot/cppstd/__init__.py` that does
   `from cxxinpy.cppstd import *` and warns once, so `import xrdroot.cppstd.containers` keeps
   working; the same for `pycxx`.
5. Publish, then measure: `python -c "import sys, cxxinpy.pycxx; print(len(sys.modules))"` -
   budget 620 ms today, target 300 ms by deferring `pycxx.runtime.gtest` and the parser tables
   (`pycxx/preprocessor.py` 404 and `parse_decl.py` 721 are the weight).

**CI**: one workflow `cxxinpy.yml`, `on.push.paths: ["src/cxxinpy/**", "tests/cppstd/**",
"tests/pycxx/**"]`, matrix `3.10-3.13` on ubuntu plus `3.12` on macOS, running
`pytest -q -n 4 --cov=cxxinpy --cov-fail-under=100`, then `pip wheel . && pip install dist/*.whl`
in a clean venv and `python -c "import cxxinpy.pycxx"`.

**Acceptance**: `pip install cxxinpy` in a venv without `xrdroot`, then
`python -c "import cxxinpy.pycxx as p; print(p.translate('int f(){return 1;}'))"` prints a
translation; the existing 28 test files pass with 100 % coverage.

**Risk**: the 577 ms import. Mitigation: measure before publishing, defer the parser; the number
is in the doc so the promise is falsifiable.

## 7. Project 2 - rootfile: the ROOT file format

**Ship** (intended): `file` 451, `streamers` 249, `objects` 550, `interp` 1 873, `buffer` 472,
`compression` 407, `kinds` 89, `known` 90, `rdobjects` 265 = **4 446 lines**, plus `winfo`
7 624 shipped as the optional `rootwinfo` (which `xrdroot` installs).

**Crossings today: 12** - `hist`, `function`, `graph`, `efficiency`, `profile`, `entries`,
`image`, `rntuple`, `rootarrays`, `cxx`, `errors`, `plugins`. Two are structural:

- `objects.py`/`interp.py` **construct histograms and graphs** as they read them. Fix: resolve
  them through a `plugins` point (`histogram/from-members`, `graph/from-members`), with a plain
  `{members: ...}` dict when no provider is registered.
- `image.py` (PNG/TImage decoding) and `rntuple` are other products: `image` belongs to
  `rootcanvas`, `rntuple` is its own format and gets its own component.

**Steps**
1. Add the two provider points; make `objects.py`/`interp.py` call `plugins.lookup` and fall back
   to a dict. `tools/components.py check` then shows the reader crossing only `errors` and
   `plugins`.
2. Split `io`: the reader above as `io-format`; `io-tree` (`tree` 716, `leaflist`, `chain`,
   `friends`, `treedraw` 528, `scan`); `io-write` (`writer` 2 074, `wtree` 1 334, `wdobjects` 800,
   `wdeclared` 798, `wbranch` 755, `wupdate` 373, `wcolumns` 181, `wclasses` 165, `wpacking` 145,
   `wobjects` 76, `wmeasure` 48 - 7 014); `io-rntuple`; `io-transport`; `io-merge`.
3. Verify: `python tools/components.py sizes` for the reader's crossings, then
   `python tools/components.py isolate core io-format`.
4. Move the reader's tests: `rg -l 'xrdroot\.(file|streamers|interp|buffer|compression)' tests`
   lists them; the writer keeps its own (see §12 for the per-milestone split).
5. Publish `rootfile`; keep `xrdroot.open_root` re-exporting it for two releases.

**Packaging**: `dependencies = ["numpy>=1.22", "xrdclient @ git+…"]` (the transport is the only
heavy one; `s3://` and `https://` come through it), extras `lz4`, `zstd` exactly as today, and no
matplotlib.

**Acceptance**: `pip install rootfile` reads a `hsimple.root` and prints `TH1D` payloads as dicts;
with `xrdroot` installed the same call returns real `TH1D` objects, unchanged from today's
behaviour; `tests/test_reference_readers_engine.py` and the crafted-file tests pass.

**Risk**: histogram construction is a third of `objects.py`'s branches. Mitigation: pin the
provider-registered path with the round-trip tests *before* adding the fallback, so the seam is
provably invisible.

## 8. Project 3 - rootwinfo: the streamer table

**Ship**: `winfo.py`, 7 624 lines, one module, no imports, no logic; generated by
`tools/harvest_infos.py` from ROOT's `$ROOTSYS/lib/*.pcm`/`rootcling` output.

**Steps**
1. `git mv src/xrdroot/winfo.py src/rootwinfo/__init__.py`, exposing `STREAMERS` and
   `ROOT_VERSION = "6.40.4"`; the reader imports it lazily inside the function that needs it.
2. `version = "6.40.4"` (ROOT's own), regenerated by a scheduled workflow that runs
   `tools/harvest_infos.py --root <tag>` and opens a PR when the table changes.
3. `xrdroot` and `rootfile` depend on `rootwinfo>=6.40,<6.41`.

**Acceptance**: `import rootwinfo` is one module under 30 ms; `pip install rootwinfo==6.40.4`
reproduces the current table byte for byte (`sha256sum` of the generated file vs the wheel's).

**Risk**: none technical - and it pays off first, because a ROOT release changes only this file.

## 9. Project 4 - rootcanvas: the rasteriser

**Ship**: `canvas/`, 42 files, 6 880 lines - `axis` 607, `latexmarks` 431, `frame` 349,
`paves` 344, `shapes` 296, `raster` 279, `latex` 274, `model` 260, `latexscan` 238, `fonts` 209,
`datapaint` 209, `legend` 188, `legoplot` 186, `lego` 172, `paint` 161, and 27 more.

**Crossings today: 14**, one of them a design flaw: `canvas/data.py` imports `plot.model` and
`plot.backends.withmatplotlib`, so the renderer depends on the plotting package above it.

**Steps**
1. Move `plot/model.py` (193 lines: `Contour`, `Dots`, `Frame`, `Mesh`, `Picture`, `Area`, `Band`)
   down into `core` as `core/picture.py`; both `canvas` and `plot` import it. `canvas` then
   crosses `hist`, `geom`, `errors`, `limits`, `function`.
2. Publish `rootcanvas`; the 24 `tests/test_canvas_*` files move with it - they already compare
   pixels against ROOT's PNGs, the strongest suite in the tree.
3. Font and TLatex metric data ship inside the wheel (`[tool.hatch.build.targets.wheel.force-include]`),
   never read from `src/`.

**Acceptance**: `pip install rootcanvas matplotlib` renders a `TH1D`-shaped dict to a PNG
byte-identical to ROOT's; the pixel tests keep that promise; `import rootcanvas` under 200 ms.

**Risk**: the `plot.model` move touches both packages at once - do it in this repository first
(same dist), land it, then cut.

## 10. Project 5 - roottmva: the learners

**Ship**: `tmva/`, 83 files, 13 411 lines (`methods/` 3 565). **Crossings: 14** - `hist` (7
modules), `random` (7), `writer` (4), `file` (3), `plugins`, `formula`, `wtree`, `wupdate`.

**Steps**
1. Depend on `rootfile` + `hist` instead of `io`: the weight reader is a small text/XML reader,
   not the streamer machinery.
2. Publish with the current extras as its own: `torch`, `xgboost`, `sklearn` (today `xrdroot`'s
   `tmva` and `pymva`).
3. `tests/test_tmva_*` (41 files) move with it.

**Acceptance**: `pip install roottmva` trains and evaluates a BDT from a `rootfile.Tree`; the TMVA
gtest programs keep passing through `xrdroot`.

**Risk**: `methods/` mixes C++-transcribed arithmetic with NumPy fast paths; keep both behind one
class, as today, and pin the transcriptions with the existing gtest numbers.

## 11. Project 6 - roofit: the statistical stack

**Ship**: `roofit` 226 files, `roostats` 36, `histfactory` 15 - 33 181 lines. **Crossings**: `hist`,
`io`, `core`, `cppstd`.

**Steps**
1. Split internally first: `roofit-core` (pdfs 4 899, data 1 207, generation 1 629, arg/variables/
   configfile ~1.7 k), `roofit-fit` (`fitting/` 2 928, `cubature`/`integration`/`kronrodrules`
   ~1.5 k), `roofit-plot` (`plot/` 1 910).
2. Depend on `rootfile` + `hist`, not on all of `io`.
3. Publish `roofit`, re-exporting the fitter; `roostats` and `histfactory` stay inside until
   either exceeds ~10 k lines.
4. `tests/test_roofit_*` (121 files) move with it - the oracle-differential tests stay in this
   repository, where the ROOT oracle lives, and run against the installed product.

**Acceptance**: `pip install roofit`, build a `RooGaussian`, `fitTo`, and get the numbers the
oracle run gives; the RooFit tutorials pass in the tutorials harness.

**Risk**: `roofit/io` (2 282) is workspace persistence - keep it importable without the plot
extras, and keep the `io.workspace` provider point so `histfactory` can still write a workspace.

## 12. Project 7 - xrdroot-base: the floor

**Ship**: `errors` + `plugins`, 419 lines, numpy-free, naming no other component. The scan sees
`canvas:Canvas`, `pycint.execute:process_line` and `plot:plot` - registration *names*, not
imports.

**Steps**
1. `git mv src/xrdroot/{errors,plugins}.py src/xrdroot_base/`; `xrdroot/errors.py` becomes a
   one-line re-export.
2. `library.py` and `display.py` stay in `core` (they name optional packages and drawing hooks).
3. Every product depends on `xrdroot-base`; nothing else may.

**Acceptance**: `pip install xrdroot-base` and
`from xrdroot_base import UnsupportedFeatureError, lookup` in a numpy-free venv.

## 13. Packaging mechanics shared by every product

- **Version**: `__version__` in the package, read by `hatch` (`[tool.hatch.version] path = …`),
  and `xrdroot`'s meta-package pins each product with `~=` so a wheel matrix stays consistent.
- **One meta-package**: `xrdroot` keeps its name and depends on the products; installing it must
  give exactly today's import surface, which the existing wheel smoke test (sdist + wheel into a
  clean venv, write and read a ROOT file) already proves.
- **Data files**: `winfo`, the canvas fonts and the TLatex metrics ship inside wheels; nothing
  reads `src/` at runtime.
- **Typing**: `py.typed` in every product, `mypy --strict` per product, as today.
- **Docs**: `docs/` stays here; `mkdocs --strict` builds the site, and each product's README is a
  short page pointing at it.
- **Same gates, per product**: `ruff`, `mypy --strict`, `tools/maintainability.py check`,
  100 % coverage, and (for this repository) `tools/components.py check`.

## 14. CI topology

```text
.github/workflows/
  ci.yml          reusable: lint, mypy, maintainability, pytest -n 4 --cov, mkdocs --strict
  cxxinpy.yml     on.push.paths: src/cxxinpy/**, tests/{cppstd,pycxx}/**
  rootfile.yml    paths: src/rootfile/**, src/xrdroot/{file,streamers,interp,…}.py
  xrdroot.yml     the meta-package: the whole suite, all four Python versions, ubuntu + macOS
```

Path filters matter: without them a docs commit rebuilds every wheel. The wheel smoke test
generalises to `pip install ./dist/*.whl && python -c "<the product's acceptance line>"` per job,
and the meta-package's job is today's job unchanged.

## 15. Migration and deprecation

| Moved | Shown as | Shims for | Remove at |
|---|---|---|---|
| `xrdroot.cppstd`, `xrdroot.pycxx` | `cxxinpy.cppstd`, `cxxinpy.pycxx` | two releases, `DeprecationWarning` once | M4 |
| `xrdroot.winfo` | `rootwinfo.STREAMERS` | two releases | M4 |
| reader modules | `rootfile.*` | `xrdroot.open_root` re-export | M6 |
| `xrdroot.canvas` | `rootcanvas.*` | `xrdroot.pyroot.graphics` unchanged | M7 |
| `xrdroot.errors`, `xrdroot.plugins` | `xrdroot_base.*` | two releases | M3 |

The rule for every shim: it imports the product, never copies code, and the deprecated path is
tested until it goes, so removing it is a one-line change with a failing test to remind us.

## 16. Risk register

| Risk | How it would show | Mitigation |
|---|---|---|
| two copies of `cppstd` installed (one in `xrdroot`, one in `cxxinpy`) | `Cell is not Cell`; a translated `shared_ptr` raises `TypeError` | shims import, never vendor; a test asserts `xrdroot.cppstd.containers.Cell is cxxinpy.cppstd.containers.Cell` |
| plugin registry split brain (two `plugins` modules) | `lookup` returns `None` for a registered point | one `xrdroot-base`, pinned by `xrdroot`'s meta-dependency; a test imports both paths and compares identity |
| ROOT-exactness drift (a product re-implements a stream or coefficient) | the oracle tests fail by a few ulps | products re-export `cppstd/random` and `core/special*`; the differential tests are the gate |
| import cost regression | `len(sys.modules)` above the budget | the budget table in §1 is checked in CI |
| a cut changes what `xrdroot` sees | existing tests go red, not new ones | every seam lands in this repository first (same dist), a release before the wheel is cut |
| docs fragmentation | `mkdocs --strict` red | docs stay in one site, products point at it |

## 17. Milestones, with the definition of done

| Milestone | Work | DoD |
|---|---|---|
| M0 | `[tool.xrdroot.distributions]`, `tools/components.py dist check`, `isolate --dist` | a distribution table exists, every module belongs to exactly one, and `check` fails on an undeclared edge |
| M1 | `xrdroot-base` (errors, plugins) | `pip install` of the base in a numpy-free venv imports `lookup` and `UnsupportedFeatureError` |
| M2 | `cxxinpy` cut, shim, own CI | `pip install cxxinpy` translates a line with no `xrdroot`; import under 620 ms, target 300 |
| M3 | `rootwinfo` split + scheduled regeneration | `pip install rootwinfo==6.40.4`; the table is byte-identical |
| M4 | `plugins` histogram/graph seams; `io` split; `rootfile` | reader crosses only `errors`/`plugins`; a histogram-free install reads a file |
| M5 | `plot.model` below `canvas`; `rootcanvas` | pixel tests pass from the installed wheel |
| M6 | `roofit` internal split, `roottmva`, `roofit` | each installs alone and its tutorial numbers match the oracle |
| M7 | `pyroot`'s per-engine split | 19 components, each ≤ 7 k lines, one `ROOT` namespace unchanged |

```mermaid
flowchart LR
  m0["M0 distributions table<br/>1-2 days"] --> m1["M1 xrdroot-base<br/>1 day"]
  m1 --> m2["M2 cxxinpy<br/>3-5 days"]
  m1 --> m3["M3 rootwinfo<br/>2 days"]
  m3 --> m4["M4 rootfile<br/>1-2 weeks"]
  m4 --> m5["M5 rootcanvas<br/>1 week"]
  m5 --> m6["M6 roottmva + roofit<br/>2-3 weeks"]
  m6 --> m7["M7 pyroot per-engine<br/>2 weeks"]
```

## 18. Decisions the owner still has to make

- **Name of the meta-package.** Recommendation: keep `xrdroot` as the meta-package (today's
  install behaviour), and call the file library `rootfile`; a rename would break every existing
  `pip install xrdroot` line in a tutorial.
- **Name of the interpreter product.** Recommendation: `cxxinpy` as the *dist* name and `pycxx`
  as its *module* name, because the module name is what a translation imports and `pycxx` reads
  as "Python + C++" to anyone who meets it in a traceback.
- **One roofit or three.** Recommendation: one dist (`roofit`) with `roostats`/`histfactory` as
  its packages, because 121 of the 743 test files and every RooStats tutorial need all three
  together; split them only if a third party asks for `histfactory` alone.
