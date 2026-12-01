---
title: "Which xrdroot packages can be pulled out as standalone projects, and the import edges each needs cut"
kind: "architecture"
summary: "Rank the extractable packages by outside-package import edges: random, numerics, cppstd and pycxx are zero, spectrum one, formula two or three, geom three; rdf (17 neighbours), roostats and histfactory are blocked by io."
tags: [extraction, packaging, components, pyfoam, split]
created: "2026-12-01T11:51:50.810Z"
updated: "2026-12-01T11:51:50.810Z"
---
A package can leave xrdroot when everything it imports from other xrdroot packages is small enough to vendor or shim; measure that by counting the `from ..x import` neighbours outside the package directory, not by reading the component contract alone, because the contract's `depends` list is coarser than the real edges (`hist`, for instance, owns twenty-six top-level modules). Counted with `rg -o --no-filename -N "from \.\.\w+ import" src/xrdroot/<pkg> | sort | uniq -c`, the order is: `random` 0, `numerics` 0, `cppstd` 0, `pycxx` 0 beyond `cppstd` (which leaves with it), `spectrum` 1 (`random`), `formula` 2 (`errors`, `jagged`), `geom` 3 (`errors`, `colors`, `canvas`), `stats` with `function/rootmath.py` 2 (`stats`, `efficiency`), `function` 4 (`errors`, `random`, `stats`, `efficiency`), `fitsio` four statements all of them `errors`, and `rdf` **17 distinct neighbours in 38 statements** (`tree` nine times, then `file` 3, `hist` 3, `rntuple` 2, and one each of `chain`, `graph`, `jagged`, `library`, `limits`, `profile`, `remote`, `stdio`, `wbranch`, `writer`, `wtree`, `wupdate`), which is why RDataFrame cannot leave before the tree reader does.

`cppstd` looks like it has one edge to `pyroot` and has none: the `xrdroot.pyroot` hits in `src/xrdroot/cppstd/containers.py` (lines 3 and 30, a doctest and a docstring) and `cells.py` (line 8) are prose, and `containers.py:2281` is an `AttributeError` message. A grep for `xrdroot\.` will count docstrings as imports; confirm each hit with `rg -n` before calling it an edge.

## The order that works

Cheapest first, because each step leaves the host's own tests untouched:

| package | lines | edges to cut | extracted as |
|---|---:|---:|---|
| `xrdroot.random` | 2,072 | 0 | `pytrandom` — ROOT's exact `TRandom3`/Ranlux/Tausworthe streams |
| `xrdroot.numerics` | 882 | 0 | `pyquad` — Gauss–Kronrod, QAGS with error estimate, QELG, Brent |
| `xrdroot.formula` | 3,883 | 2 | `pyformula` — a `TFormula` string compiled to a column evaluator |
| `xrdroot.spectrum` | 4,097 | 1 | `pyspectrum` — peak search, SNIP background, Gold deconvolution |
| `xrdroot.cppstd` | 8,676 | 0 | `pycppstd` — the C++ standard library in Python |
| `xrdroot.pycxx` | 18,103 | 0 (cppstd only) | `pycxx` — the C++ front end; ship with `pycppstd` |
| `xrdroot.geom` | 1,700 | 3 | `pygeom` — CSG solids, GDML, OBJ/VRML export |
| `xrdroot.function` | 4,314 | 4 | `pyfunction` — TF1 and ROOT's densities, on top of pytrandom |
| `stats` + `function/rootmath.py` + `mathsmore.py` | 1,056 | 2 | `pymaths` — `ROOT::Math`'s distributions, GSL's elliptic integrals and zeta, the chi-square and Kolmogorov tails |
| `xrdroot.merging` | 1,982 | io | `pyhadd` — belongs to the io project, not beside pyfoam |

`xrdroot.maths` itself is 37 lines of gather, not an implementation: `mathscore.py` (20) and `mathsmore.py` (187) are shims over `xrdroot/function/rootmath.py` (408, the free functions `ROOT::Math` declares) and the GSL functions `mathsmore.py` computes from their definitions; the tails and `lgamma`/incomplete-gamma work is `xrdroot/stats.py` (461). Extract those three files, not the gather.

`xrdroot.fit` should not become new code: it is the `TF1::Fit` orchestration shell, and its job after pyminuit2/pyfumili/iminuit2 leave is to be the one project that depends on all three, with hists and graphs passed in as plain arrays.

```mermaid
flowchart LR
  random["random (0 edges)"] --> pytrandom
  numerics["numerics (0)"] --> pyquad
  spectrum["spectrum (1)"] --> pyspectrum
  formula["formula (2)"] --> pyformula
  cppstd["cppstd (0)"] --> pycppstd
  pycxx["pycxx (0 beyond cppstd)"] --> pycxxout["pycxx"]
  maths["stats + rootmath (2)"] --> pymaths
  geom["geom (3)"] --> pygeom
  io["io: tree + file + writer"] -->|blocked| rdf["rdf -> pyframe"]
  io -->|blocked| roofit["roofit -> pyroofit"]
  roofit -->|blocked| roostats["roostats -> pystats"]
```

## What must stay

`pyroot` (the facade; 71,720 lines of one adapter per ROOT class), `pycint`, `cppyy` and `app`/`cli` all sit above an engine and have nothing to import without it. `io` and `rntuple` *are* the product. `fitsio` (558 lines) exists only because a suite test hands xrdroot a FITS file; `astropy` already owns that space. `tmva` takes an upward edge into `pyroot` for its ROC graphs and TMVA is on ROOT's own way out.

## The recipe each extraction follows

`pyfoam/` is the worked example: own directory at the repo root, own `pyproject.toml` on setuptools, `numpy` as the only hard dependency, its own `tests/`, a NumPy-backed core plus the ROOT names as a facade (`Foam` and `TFoam` in the same `__init__`), and both oracle tests — `test_exact_vs_root.py` against ROOT 6.40.04 where installed and `test_exact_vs_xrdroot.py` against the in-tree implementation everywhere else. xrdroot then keeps importing the extracted tree through a shim so `xrdroot.random.TRandom3` and `pytrandom.TRandom3` stay the same object and no test in the suite can tell the split happened.
