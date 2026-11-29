---
title: "TSPlot's whole surface, without importing pyroot"
kind: "instruction"
summary: "TSPlot now has its whole ROOT surface (control plots, bins, tree) on an engine-side Bins, with ClassName/InheritsFrom instead of subclassing pyroot's TObject."
tags: [roostats, splot, tsplot, components, api-coverage]
created: "2026-11-29T17:55:18.617Z"
updated: "2026-11-29T18:10:33.993Z"
---
`TSPlot` now answers ROOT's whole SPlot surface: the weights, the per-species control plots, their bin counts, a refill, the declared species and events, and the tree name and selection — with the engine keeping its own `Bins` stand-in for `TH1F` and its own `ClassName`/`InheritsFrom` rather than subclassing pyroot's `TObject`.

```bash
python -c "
import numpy as np, xrdroot.pyroot as R
from xrdroot.roostats.splot import TSPlot
x = R.RooRealVar('x','x',0,10)
sig = R.RooGaussian('sig','sig',x,R.RooRealVar('mu','mu',2),R.RooRealVar('s','s',0.5))
bkg = R.RooGaussian('bkg','bkg',x,R.RooRealVar('mb','mb',6),R.RooRealVar('sb','sb',1))
xs = np.concatenate([np.random.default_rng(1).normal(2,.5,100), np.random.default_rng(2).normal(6,1,150)])
t = TSPlot('sp','sp', R.RooDataSet.from_numpy({'x': xs}, [x]), [sig,bkg], ['sig','bkg'])
print(t.GetYieldFromSWeight('sig'), t.GetSweights if 0 else t.GetSWeightsHists()[0].GetEntries())
"
pytest -q tests/test_roostats_splot.py --cov=xrdroot.roostats.splot    # 16 passed, 100 %
```

```mermaid
flowchart LR
    A["weights"] --> B["GetSWeightsHists (per species)"]
    A --> C["GetXvarHists / GetYvarHists"]
    A --> D["GetYpdfHists (densities)"]
    B --> E["SetNX / SetNY / RefillHist"]
```

## Two traps this landed on

| trap | consequence |
|---|---|
| the engine must not import pyroot (`tools/components.py check`) | subclassing `TObject` for `Class()`/`IsA()` gave **1 undeclared import**; `TSPlot` carries `ClassName` and `InheritsFrom` itself and the count is back to 0 |
| a text edit that matched the wrong class | `ClassName`/`InheritsFrom` were inserted into `Bins` as well, leaving them uncovered and blocking the 100 % gate; check `rg -n "def ClassName"` says one place |

Naming: ROOT's header spells them `GetNevents`/`GetNspecies`; both spellings answer, so a macro writing `GetNEvents` still works.
