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
| pyroot | 2 | 314 | 78374 | 59631 | ▉▉▉▉▉▉▉▉▉▉▉▉▉▉▉ 29.4% | 0 | 0 |
| io | 32 | 48 | 29754 | 25030 | ▉▉▉▉▉▉ 12.4% | 5 | 797 |
| roofit | 1 | 178 | 31224 | 25022 | ▉▉▉▉▉▉ 12.3% | 0 | 0 |
| pycxx | 1 | 70 | 18103 | 14527 | ▉▉▉▉ 7.2% | 15 | 3104 |
| hist | 27 | 75 | 16913 | 13452 | ▉▉▉ 6.6% | 55 | 9451 |
| tmva | 1 | 83 | 16223 | 13411 | ▉▉▉ 6.6% | 0 | 0 |
| graphics | 3 | 70 | 13303 | 10324 | ▉▉▉ 5.1% | 0 | 0 |
| roostats | 1 | 37 | 8691 | 7007 | ▉▉ 3.5% | 0 | 0 |
| cppstd | 1 | 27 | 8676 | 6362 | ▉▉ 3.1% | 13 | 1496 |
| pycint | 2 | 40 | 7477 | 5759 | ▉ 2.8% | 0 | 0 |
| rdf | 1 | 23 | 7013 | 5417 | ▉ 2.7% | 0 | 0 |
| core | 28 | 45 | 6407 | 5140 | ▉ 2.5% | 5 | 449 |
| app | 3 | 28 | 5090 | 4095 | ▉ 2.0% | 0 | 0 |
| spectrum | 1 | 32 | 4097 | 3166 | ▉ 1.6% | 0 | 0 |
| histfactory | 1 | 15 | 2828 | 2263 | ▉ 1.1% | 0 | 0 |
| geom | 1 | 12 | 1700 | 1302 | ▉ 0.6% | 0 | 0 |
| fits | 1 | 5 | 558 | 417 | ▉ 0.2% | 0 | 0 |
| cppyy | 1 | 4 | 457 | 316 | ▉ 0.2% | 0 | 0 |
| **total** | 108 | 1106 | 256888 | 202641 | 100% | 93 | 15297 |

**What the numbers say.** The thirteen engines come to 132,840 code lines and the four
facade and application components to 69,801. `pyroot` is the largest single component at
59,631 lines - it is the ROOT namespace, where one adapter per ROOT class
lives - and `roofit` is next at 25,022. `core` is only
5,140 lines (2.5%) but every engine depends
on it, and `cppstd` (6,362) is what `pycxx` translates *to*, so its size
measures the C++ surface rather than ROOT's.

Three engines are no longer counted here at all: `pyrandom`, `pyquaf` and
`pyformula` are separate projects at the top of the checkout, and what remains in
`core` and `hist` for them is a wrapper per module. Their lines are in their own
repositories from here on, which is the point of the split.

Columns: **Modules** is the number of owned names in `ownership.<component>.modules` (files and
package directories); **Files** counts the `.py` files behind them; **Lines** is physical lines
and **Code** lines exclude blanks and whole-line comments; **Tests** and **Test lines** count
only the declared isolation scopes under `[tool.xrdroot.components.tests]`, which is why most
components show zero - their tests live in `tests/` and are not attributed per component.
