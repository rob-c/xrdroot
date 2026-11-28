---
title: "A workspace class is a fixture job, not a code edit"
kind: "gotcha"
summary: "Adding a RooFit class to the workspace writer means regenerating tests/data/roofit-write-workspace-6.40.root with a ROOT macro and re-running tools/roofit_write_schema.py; patching the donor with UPDATE yields a file xrdroot cannot read."
tags: [roofit, workspace, persistence, layouts, donor]
created: "2026-11-28T19:09:45.821Z"
updated: "2026-11-28T19:09:45.821Z"
---
A RooFit workspace that xrdroot writes is read correctly by ROOT — pdfs, a `RooAddPdf`, a `RooDataSet` and its events — but **adding a class to the workspace writer is a fixture job, not a code edit**: `src/xrdroot/roofit/io/layouts.py` is generated from `tests/data/roofit-write-workspace-6.40.root` by `tools/roofit_write_schema.py`, and a test asserts the two match byte for byte.

```bash
# the round trip that works today
python -c "import xrdroot.pyroot as R; w=R.RooWorkspace('w','rich'); w.factory('Gaussian::sig(x[-5,5],mu[0],sigma[1,0.1,5])'); w.writeToFile('/tmp/ws.root')"
~/.local/root-oracle/bin/root -l -b -q -e 'TFile f("/tmp/ws.root"); ((RooWorkspace*)f.Get("w"))->Print();'

# how a class gets in
python tools/roofit_write_schema.py DONOR.root src/xrdroot/roofit/io/layouts.py
python -m pytest -q tests/test_roofit_write_schema.py     # asserts layouts == donor, byte for byte
```

```mermaid
flowchart LR
    A["new workspace class"] --> B["donor must contain one"]
    B --> C["tools/roofit_write_schema.py regenerates layouts.py"]
    C --> D["writer methods in io/wnodes.py"]
    D --> E["reader makers in io/models.py"]
    E --> F["tests/test_roofit_write_schema.py must stay green"]
```

## The trap that cost this attempt

Adding `RooExponential` to the committed donor with `TFile(..., "UPDATE")` produced a file **ROOT reads happily and xrdroot rejects**: `FormatError: A persisted workspace proxy identifier has no declared target` inside `roofit/io/links.py`, because an updated file's proxy UIDs no longer line up with the `_proxyList` registry the same way a freshly written one does. The donor must be **generated from scratch by a ROOT macro**, not patched in place — which also means the macro has to reproduce the existing content exactly, since other tests read its values (snapshot `initial = (mean=5,sigma=1[C])`, `RooRecursiveFraction` chain, `modelData`).

## What is already true, and worth not re-deriving

`RooWorkspace::writeToFile` works for `RooRealVar`, `RooGaussian`, `RooChebychev`, `RooAddPdf`, `RooRecursiveFraction`, `RooPolynomial`, `RooConstVar`, `RooCategory` and `RooDataSet`; ROOT prints a written workspace back with every object intact, and `bkg(x=1)` evaluates to `exp(-1)`. `RooDataSet.from_numpy` does **not** exist in xrdroot (PyROOT's does) and is the next cheap gap.
