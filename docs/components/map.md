---
title: "map and sizes"
kind: "architecture"
summary: "The eighteen components as a dependency map, with each one's files, lines and share of the code, generated from [tool.xrdroot.components] by `python tools/components.py sizes --markdown`."
tags: [architecture, components, sizes, docs]
created: "2026-11-29T00:00:00.000Z"
updated: "2026-11-29T00:00:00.000Z"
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
| pyroot | 2 | 295 | 71720 | 54676 | ▉▉▉▉▉▉▉▉▉▉▉▉▉▉ 27.6% | 0 | 0 |
| roofit | 1 | 175 | 30149 | 24141 | ▉▉▉▉▉▉ 12.2% | 0 | 0 |
| io | 32 | 48 | 22677 | 18129 | ▉▉▉▉▉ 9.1% | 4 | 637 |
| pycxx | 1 | 70 | 19382 | 15618 | ▉▉▉▉ 7.9% | 14 | 3086 |
| hist | 20 | 65 | 18189 | 14248 | ▉▉▉▉ 7.2% | 2 | 172 |
| tmva | 1 | 83 | 16219 | 13408 | ▉▉▉ 6.8% | 0 | 0 |
| graphics | 2 | 66 | 13016 | 10112 | ▉▉▉ 5.1% | 0 | 0 |
| core | 31 | 49 | 11971 | 9814 | ▉▉ 4.9% | 5 | 440 |
| cppstd | 1 | 31 | 11155 | 8312 | ▉▉ 4.2% | 19 | 2960 |
| roostats | 1 | 36 | 8319 | 6738 | ▉▉ 3.4% | 0 | 0 |
| pycint | 2 | 40 | 8148 | 6257 | ▉▉ 3.2% | 0 | 0 |
| rdf | 1 | 23 | 7013 | 5418 | ▉ 2.7% | 0 | 0 |
| app | 3 | 28 | 5052 | 4066 | ▉ 2.0% | 0 | 0 |
| spectrum | 1 | 32 | 4097 | 3166 | ▉ 1.6% | 0 | 0 |
| histfactory | 1 | 15 | 2828 | 2263 | ▉ 1.1% | 0 | 0 |
| geom | 1 | 12 | 1700 | 1302 | ▉ 0.7% | 0 | 0 |
| fits | 1 | 5 | 558 | 417 | ▉ 0.2% | 0 | 0 |
| cppyy | 1 | 4 | 457 | 316 | ▉ 0.2% | 0 | 0 |
| **total** | 103 | 1077 | 252650 | 198401 | 100% | 44 | 7295 |

**What the numbers say.** The thirteen engines come to 117,468 code lines and the four
facade and application components to 65,315. `pyroot` is the largest single component at
54,676 lines - it is the ROOT namespace, where one adapter per ROOT class
lives - and `roofit` is next at 24,141. `core` is only
9,814 lines (5.4%) but every engine depends
on it, and `cppstd` (8,312) is what `pycxx` translates *to*, so its size
measures the C++ surface rather than ROOT's.

Columns: **Modules** is the number of owned names in `ownership.<component>.modules` (files and
package directories); **Files** counts the `.py` files behind them; **Lines** is physical lines
and **Code** lines exclude blanks and whole-line comments; **Tests** and **Test lines** count
only the declared isolation scopes under `[tool.xrdroot.components.tests]`, which is why most
components show zero - their tests live in `tests/` and are not attributed per component.
