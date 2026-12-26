---
title: "map and sizes"
kind: "architecture"
summary: "The eighteen components as a dependency map, with each one's files, lines and share of the code, generated from [tool.xrdroot.components] by `python tools/components.py sizes --markdown`."
tags: [architecture, components, sizes, docs]
created: "2026-11-29T00:00:00.000Z"
updated: "2026-12-26T00:30:00.000Z"
---
# Component map and sizes

The eighteen components, their allowed dependencies, and how much code sits behind each box.
Everything here is derived from `[tool.xrdroot.components]` in `pyproject.toml`, so it can be
regenerated rather than retyped:

```bash
python tools/components.py sizes --markdown   # the table below
python tools/components.py graph --dot        # the declared DAG, as Graphviz
python tools/components.py check              # the live module and import counts
```

## The map

Arrows point from a component to the components it may import. The thirteen **engines** sit in
the middle of the picture and never look up; `pyroot` is the facade over all of them, and the
translator stack (`pycxx`, `pycint`, `cppyy`) and `app` sit above that.

```mermaid
flowchart BT
  cppstd["cppstd<br/>C++ stdlib, value semantics"]
  core["core<br/>errors, buffer, numerics, random, special"]
  pycxx["pycxx<br/>C++ translator"]
  hist["hist<br/>hists, graphs, formulas, fit"]
  spectrum["spectrum"]
  fits["fits"]
  geom["geom"]
  io["io<br/>files, trees, streamers, RNTuple"]
  graphics["graphics<br/>canvas, plot"]
  rdf["rdf"]
  roofit["roofit"]
  roostats["roostats"]
  histfactory["histfactory"]
  tmva["tmva"]
  pyroot["pyroot<br/>ROOT names + session"]
  pycint["pycint<br/>ROOT dialect, .x/.L"]
  cppyy["cppyy"]
  app["app<br/>package facade, CLI"]

  cppstd --> core
  cppstd --> pycxx
  core --> hist
  core --> spectrum
  core --> fits
  core --> geom
  cppstd --> geom
  hist --> io
  hist --> roofit
  hist --> roostats
  hist --> histfactory
  hist --> tmva
  geom --> graphics
  io --> rdf
  io --> roofit
  io --> histfactory
  io --> tmva
  roofit --> roostats
  roofit --> histfactory
  roostats --> histfactory
  spectrum --> pyroot
  fits --> pyroot
  hist --> pyroot
  io --> pyroot
  rdf --> pyroot
  graphics --> pyroot
  pycxx --> pyroot
  pyroot --> pycint
  pyroot --> cppyy
  pycint --> cppyy
  pycint --> app
  cppyy --> app
```

Two dependency edges are shorthand in the contract: `pyroot` declares `@engines` (all thirteen
names above) and `pycint`/`app` declare `@facade` (`@engines` plus `pyroot`), so the facade's
arrows are one line each in `pyproject.toml` rather than thirteen. The edges above are the
declared ones, not all of them: `core` is also a dependency of `roofit`, `io` and `tmva`, and
the graph has 30-odd edges in total - `graph --dot` prints every one.

## The sizes

| Component | Modules | Files | Lines | Code | Share | Tests | Test lines |
|---|---:|---:|---:|---:|---:|---:|---:|
| pyroot | 2 | 577 | 194436 | 150715 | ▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉ 65.2% | 0 | 0 |
| io | 40 | 57 | 27370 | 21753 | ▉▉▉▉▉ 9.4% | 5 | 864 |
| pycint | 2 | 50 | 12955 | 10075 | ▉▉ 4.4% | 0 | 0 |
| pycxx | 1 | 77 | 9466 | 8849 | ▉▉ 3.8% | 16 | 3364 |
| hist | 29 | 88 | 9045 | 7233 | ▉▉ 3.1% | 57 | 10130 |
| graphics | 3 | 154 | 8399 | 6686 | ▉ 2.9% | 0 | 0 |
| core | 34 | 62 | 7631 | 6089 | ▉ 2.6% | 5 | 459 |
| app | 3 | 33 | 5639 | 4526 | ▉ 2.0% | 0 | 0 |
| cppstd | 1 | 29 | 3542 | 3212 | ▉ 1.4% | 14 | 1903 |
| geom | 2 | 33 | 3454 | 2782 | ▉ 1.2% | 0 | 0 |
| roofit | 1 | 165 | 3250 | 2459 | ▉ 1.1% | 0 | 0 |
| spectrum | 1 | 32 | 2671 | 2447 | ▉ 1.1% | 0 | 0 |
| tmva | 1 | 83 | 2011 | 1509 | ▉ 0.7% | 0 | 0 |
| rdf | 1 | 27 | 1223 | 1050 | ▉ 0.5% | 0 | 0 |
| cppyy | 1 | 6 | 1395 | 1033 | ▉ 0.4% | 0 | 0 |
| roostats | 1 | 37 | 659 | 481 | ▉ 0.2% | 0 | 0 |
| histfactory | 1 | 16 | 283 | 206 | ▉ 0.1% | 0 | 0 |
| fits | 1 | 3 | 64 | 49 | ▉ 0.0% | 0 | 0 |
| **total** | 125 | 1529 | 293493 | 231154 | 100% | 97 | 16720 |

**What the numbers say.** After extracting all eighteen standalone engines into
their own repositories (`pyrandom`, `pygeom`, `pyfoam`, `pyformula`, `pymaths`,
`pycxx`, `pyspectrum`, `pyminuit`, `pyrdf`, `pyrootfile`, `pyhist`, `pyfit`,
`pymultiplot`, `pycanvas`, `pytmva`, `pyroofit`, `pydatabrowse`, `pyfitslite`),
the engine components in this repository are thin ROOT-facing wrappers — so
`pyroot` now accounts for 65.2% (150,715 code lines) of the code kept here,
followed by `io` (21,753) and `pycint` (10,075). The engines' own ~204k+ lines
of implementation live in their standalone repositories and are installed as
tagged dependencies.

Columns: **Modules** is the number of owned names in `ownership.<component>.modules` (files and
package directories); **Files** counts the `.py` files behind them; **Lines** is physical lines
and **Code** lines exclude blanks and whole-line comments; **Tests** and **Test lines** count
only the declared isolation scopes under `[tool.xrdroot.components.tests]`, which is why most
components show zero - their tests live in `tests/` and are not attributed per component.
