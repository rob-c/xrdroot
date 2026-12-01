---
title: "rf401, rf402 and rf513 are three different features"
kind: "instruction"
summary: "Correction: rf401 is RooDataSet-from-TTree, rf402 is RooDataSet::add, and only rf513 is RooSimWSTool + factory parsing; the sources live in the oracle's tutorials/roofit/roofit/."
tags: [roofit, rf513, rf401, rf402, simwstool, roodataset]
created: "2026-11-29T15:41:48.869Z"
updated: "2026-11-29T15:49:37.027Z"
---
Correcting an earlier note in this file: `rf401`, `rf402` and `rf513` are **three different features**, and only `rf513` needs `RooSimWSTool`. Measured by grepping the tutorial sources as ROOT itself ships them.

```bash
D=/Users/rcurrie/.local/root-oracle/tutorials/roofit/roofit   # the oracle HAS them; the rootsrc checkout does not
for f in rf401_importttreethx rf402_datahandling rf513_wsfactory_tools; do
    grep -oE "R[A-Za-z]+\.[A-Za-z]+\(|SimWSTool|SplitParam|factory\(" $D/$f.py | sort | uniq -c | sort -rn
done
```

| tutorial | real name | what it exercises |
|---|---|---|
| `rf401` | `rf401_importttreethx` | `RooDataSet` built **from a `TTree`** (5 ctors over TTree/RooDataSet/RooDataHist/RooCategory) |
| `rf402` | `rf402_datahandling` | `RooDataSet::add` semantics (`TFile` + `RooDataSet` + `RooDataHist` + one `.add`) |
| `rf513` | `rf513_wsfactory_tools` | **`RooSimWSTool`** (6 uses) + `RooWorkspace::factory(...)` (5) + `SplitParam` (3) |

```mermaid
flowchart LR
    A["rf401"] --> B["RooDataSet from TTree"]
    C["rf402"] --> D["RooDataSet.add"]
    E["rf513"] --> F["RooWorkspace.factory expression parser"]
    F --> G["RooSimWSTool + SplitParam"]
```

## Where to find the sources

The oracle's installation carries the whole tutorial tree at `~/.local/root-oracle/tutorials/`, nested one level deeper than ROOT's own sources (`tutorials/roofit/roofit/rf401_*.py`). The rootsrc sparse checkout here has no `tutorials/roofit` entries at all — which is why an earlier attempt reported the files missing, and why the fix is to look in the oracle first. `python -m tools.tutorials run --tutorials ~/.local/root-oracle/tutorials --only rf401` discovers **0** tests, so that nested layout does not match the harness's discovery; pass a checkout laid out as ROOT's CMake expects, or run the `.py` with the xrdroot namespace on the path.

## Order of work

1. **rf513 is the expensive one and the only `RooSimWSTool` case**: it needs the workspace **factory expression parser** first, because every model it splits is created by `factory("...")`.
2. **rf401** needs `RooDataSet` construction from a `TTree` with cuts and weights.
3. **rf402** needs `RooDataSet::add` — appending rows over shared observables.
