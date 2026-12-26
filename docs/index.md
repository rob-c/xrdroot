---
title: "index"
kind: "architecture"
summary: "CERN ROOT's file format and analysis toolkit in pure Python on NumPy, backed by eighteen standalone engines."
tags: [architecture, docs]
created: "2026-11-23T14:08:15.000Z"
updated: "2026-12-26T00:30:00.000Z"
---
# xrdroot

**xrdroot** rebuilds CERN ROOT's file format and analysis stack in pure Python
on NumPy, over any URL [xrdclient](https://github.com/rob-c/xrdclient) can open
— with no ROOT installation and no C++ compiler anywhere in the way.

```python
import xrdroot

with xrdroot.open_root("root://eos.example.org//store/events.root") as f:
    tree = f["Events"]
    for batch in tree.iterate(["pt", "eta"], step=10_000):
        analyse(batch)
```

Nothing is downloaded: a tree is read a basket at a time over the wire, decoded
into NumPy and handed on to pandas, Awkward, Arrow, Polars, `hist`, PyTorch or
TensorFlow when asked.

## What has been built

xrdroot wraps **eighteen standalone pure-Python engines** (`pyrootfile`, `pyrdf`,
`pyhist`, `pyfitslite`, `pyrandom`, `pymaths`, `pyformula`, `pyfoam`, `pyminuit`,
`pyfit`, `pyroofit`, `pytmva`, `pycanvas`, `pymultiplot`, `pydatabrowse`,
`pygeom`, `pyspectrum`, `pycxx`) behind both a Pythonic API and a
ROOT-compatible `xrdroot.pyroot` / `xrdroot.pycint` layer:

- **Files & I/O**: `TTree`, RNTuple, Pythonised `RFile`, `TXMLFile` /
  `TBufferXML` / `TBufferJSON`, schema-evolution rules and version-aware
  whole-object reading, whole-object `hadd` merging, and CLI tools (`ls`, `cp`,
  `diff`, `hadd`, `run`, `root`, `view`).
- **Histograms, fits & statistics**: `TH1`–`TH3`, profiles, `THnSparse`,
  `TH2Poly`, `TKDTreeBinning`, full `TEfficiency` interval calculations (all six
  frequentist & Bayesian formulas plus shortest Beta interval), Minuit &
  Minuit2, Fumili, RooFit (with HS3 workspaces), RooStats, and HistFactory.
- **Analysis, learning & geometry**: lazy `RDataFrame`, TMVA, `TSpectrum`,
  `TFoam`, `TUnfold`, UNU.RAN, and `TGeo` geometry with `TGeoUnit`/`TGeant4Unit`,
  GDML I/O, navigation, and `TGeoChecker` surface-sampling overlap checking.
- **C++ macro & program execution**: `pycxx` / `pycint` translates C++ macros
  and programs (including GoogleTest suites) to Python, with `TClassEdit`
  type-name parsing, `TClass` compiler-declared special members,
  `ROOT::Experimental::RResult`/`RError`, and ROOT error-handler routing.
- **Graphics & workbench**: ROOT's canvas and TLatex rendered with ROOT's
  29-face font kit and FreeType `Press` rasteriser, matplotlib/plotly/bokeh
  backends, and the `xrdroot view` Qt workbench.

As of the 23 December 2026 baselines, **1,952 / 2,820** ROOT 6.40 ctest suite
tests (69%) and **803 / 1,145** tutorials (99% of comparable tutorials) pass,
backed by **23,964 CI tests at 100% line and branch coverage** across Linux and
macOS — with over 110 further commits landed on `main` since those baselines.

## Next major work

1. **Ratchet committed baselines** after the recent 110+ commit wave.
2. **Schema evolution & `TTree` / `TTreeFormula` / `TTreeProxy` edge cases**
   (`roottest/root/io` and `roottest/root/tree*`).
3. **PyROOT `cppyy` bindings & `roottest/root/meta`** (`autoloading`,
   `alignment`, `dictSelection`, `genreflex`, `pythonizations`).
4. **RNTuple & RDataFrame internals** (`gtest/tree/ntuple` evolution shapes,
   bulk reading, casts, emulated classes, checksums; `gtest/tree/dataframe`).
5. **Compiled C++ suite coverage** (`pycxx`/`pycint` lifting remaining refusals
   in `other/math/*`, `other/tmva/*`, and `test/*`).
6. **RooFit / TMVA / Hist gtests, timeouts & remaining 3-D/RCanvas image polish**
   (wireframe `surf` shading for `rs401d`, RCanvas `df105`, and eliminating the
   remaining `TIMEOUT` tests).

See [ROOT files](root.md) for the complete API surface — including what is
refused — [Components](components/index.md) for the 18-component import
contract, and [Maintainability metrics](maintainability.md) for how complexity
and coverage are enforced.

!!! note "House spelling: *maths*, never *math*"

    This project spells it **maths** — and *behaviour*, *colour*, *centre*,
    *initialise* — in its prose, its docstrings, its commit messages and every new
    public name: `xrdroot.maths`, `MathsCore`, `MathsMore`. ROOT's spelling
    (`ROOT::Math`, `libMathCore`) is quoted as it is, and the American names
    `xrdroot.math`, `xrdroot.mathcore` and `xrdroot.mathmore` exist only as shims
    that re-export the same objects. The rule, with the table of what to write and
    what never to write: [Spell it maths, never
    math](rules/spell-it-maths-never-math-and-everything-else-british.md).

## The stack

| Package | What it is |
| --- | --- |
| [`xrdclient`](https://github.com/rob-c/xrdclient) | the XRootD protocol, files, copies, authentication |
| `xrdroot` | this package: ROOT's files, analysis stack, and C++ translator |
| [`xrdml`](https://github.com/rob-c/xrdml) | trees to tensors, a URL to a training loop |
| [`xrddatasets`](https://github.com/rob-c/xrddatasets) | open data converted to ROOT, and the site that serves it |
