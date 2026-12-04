---
title: "What is left to pull out of xrdroot, and what each split costs"
kind: "architecture"
summary: "Four clean pull-outs remain — pycppstd (0 outside imports), pycxx (cppstd only), pyspectrum (pyrandom.libm only) and pygeom (3 edges) — plus pymaths, pyfunction and pyrntuple; the rest waits on the file-format split."
tags: [extraction, packaging, components, pycppstd, pycxx, pyspectrum, pygeom]
created: "2026-12-01T16:18:11.944Z"
updated: "2026-12-01T16:18:58.319Z"
---
After `pyrandom`, `pyquaf` and `pyformula` left (and `pyfoam`, `pyminuit`, `pyminuit2`, `pyfumili` before them), four pull-outs remain that need no file-format work, and the cheapest one became cheap *because* of that work: `pyspectrum`'s only outside import is `from ..random import libm`, which is `pyrandom.libm` now. Derive the table yourself rather than trusting it: `python tools/components.py sizes --markdown` for sizes, and per package `rg -o --no-filename -N "from \.\.?\w+ import" src/xrdroot/<pkg> | sort | uniq -c` for the edges that leave it — the second number is the whole cost of the split, since everything else in a wrapper is a re-export.

```mermaid
flowchart LR
  subgraph today["closed boxes today"]
    cppstd["cppstd 8,676 lines - 0 outside imports"]
    pycxx["pycxx 18,134 lines - cppstd only"]
    spectrum["spectrum 4,097 - pyrandom.libm only"]
    geom["geom 1,704 - errors, colors, canvas"]
  end
  subgraph later["after the format splits"]
    io["io: file, tree, writer"] --> merging["merging / pyhadd (16 edges, all io)"]
    io --> rdf["rdf / pyframe (21 edges)"]
    io --> roofit["roofit (31,294)"] --> roostats["roostats (8,684)"] --> histfactory["histfactory (2,828)"]
  end
```

## What is left, with the measured cost

| candidate | lines | outside edges | what it is |
|---|---:|---|---|
| `pycppstd` | 8,676 | **0** | the C++ standard library in Python: containers with value semantics, `istream`/`printf`/`filesystem`/`chrono`/`cmath` |
| `pycxx` | 18,134 | 1 (`cppstd`) | the C++ front end that emits Python; ship it with `pycppstd` as one 26,810-line project |
| `pyspectrum` | 4,097 | 1 (`pyrandom.libm`) | peak search, SNIP background, Gold and high-resolution deconvolution, `Fit`/`Fit2` |
| `pygeom` | 1,704 | 3 (`errors`, `colors`, `canvas`) | CSG solids, GDML, tessellation, OBJ/VRML |
| `pymaths` | 1,056 | 2 (`stats`, `efficiency`) | `stats.py` + `function/rootmath.py` + `mathsmore.py` — the tails, GSL's elliptic/zeta, `ROOT::Math`'s free functions |
| `pyfunction` | 4,351 | 5 | `TF1` and the density zoo, on top of `pymaths` and `pyrandom` |
| `pyrntuple` | 1,467 | 4 (`writer`, `winfo`, `tree`, `compression`) | the RNTuple format, a reader/writer with a specification to test against |

Two details, because both look like more edges than they are and were checked by hand:

- `pycxx`'s `from ..errors`/`from ..streams` are its own — `xrdroot.pycxx.errors` and `xrdroot.pycxx.runtime.streams`, not `xrdroot.errors`. `rg -n "from \.\." src/xrdroot/pycxx` shows them all; the only target outside the package is `cppstd`, which the component contract already declares.
- `spectrum`'s fourteen parent imports are all `libm`: `rg -o --no-filename -N "from \.\.\w+" src/xrdroot/spectrum | sort -u` prints one line, `from ..random`. So the split there is `from pyrandom import libm` in four files.

Not yet: `merging` (1,982 lines, 16 edges, every one of them io — it is `hadd`, a feature of the format split), `rdf` (7,013, 21 edges), `roofit`/`roostats`/`histfactory` (they depend on each other and on `writer`/`winfo`/`streamers`), `tmva` (16,223, io- and hist-coupled), and `canvas`/`plot` — except `canvas/latex.py` with `canvas/fonts.py`, ROOT's TGX metrics and `TLatex` layout, which is the sharp subset and has no hist dependency.

## The four plumbing points, and the six seams

In `pyproject.toml`, all four or the gates fail: `[tool.hatch.build.targets.wheel] packages` (so `pip install -e ".[dev,zstd]"` makes `import pkg` work), `[tool.pytest.ini_options] pythonpath` (so a bare `pytest` needs no install), `[tool.mypy] mypy_path` (plus a `py.typed` in the package), and `[tool.xrdroot.components.ownership.<component>].hard` (or `tools/components.py check` says `external-undeclared`). Add `[tool.ruff] src` for the linter.

The seams a dialect needs, one line each in the host: `errors.use_refusal(kind)` for an installable refusal type; **the same** error class, not a subclass (`FormulaError` is `pyformula`'s object); `functions.register({...})` for extra call names; `functions.LOOKUP` for names resolved at run time; `jagged.convert_with(kind, make)` for optional-library conversions; and a `Protocol` for whatever the caller holds whole.

## Five things that bite on the next one

1. A wrapper must re-export **every** name the old module had, privates included — `ranlux.M`, `poisson.LGAMMA`, `jagged._bounds`. Tests reach in; a missing name is an `AttributeError` at import.
2. `mypy --strict` wants each re-export as `from x import y as y` or in `__all__`; the bare form raises "not explicitly exported" once per name — 156 of them at once.
3. Coverage counts wrappers: import them from the package `__init__`, or delete the ones nothing uses. A wrapper nobody imports is a 0 % file and `fail_under = 100` fails.
4. A shared primitive forces a dependency between projects — `Jagged` had to live in `pyformula`, so `core` now depends on it. Choose the owner deliberately at the start.
5. Tests that monkeypatch an implementation global (`trandom.uuid_bytes`, `TRandom1.engines`) must be retargeted to the module that owns it now, or they pass for the wrong reason.
