---
title: "TSPlot inverts the overlap matrix into sWeights"
kind: "instruction"
summary: "TSPlot is implemented in src/xrdroot/roostats/splot.py (commit c2896cc7): 200+300 drawn events give back 199.6/300.4; getVal(nset) does not read event values, so observables are held at each event."
tags: [roostats, splot, tsplot, sweights, api-coverage]
created: "2026-11-29T17:55:18.617Z"
updated: "2026-11-29T17:55:18.617Z"
---
SPlot is `src/xrdroot/roostats/splot.py`: `TSPlot` inverts the species' overlap matrix into one weight per event and per species, exactly as Pivk and Le Diberder's technique does, and the yields come back as the sums of those weights. Committed `c2896cc7`.

```bash
python -c "
import numpy as np, xrdroot.pyroot as R
from xrdroot.roostats.splot import TSPlot
x = R.RooRealVar('x','x',0,10)
sig = R.RooGaussian('sig','sig',x,R.RooRealVar('mu','mu',2),R.RooRealVar('s','s',0.5))
bkg = R.RooGaussian('bkg','bkg',x,R.RooRealVar('mb','mb',6),R.RooRealVar('sb','sb',1))
drawn = np.concatenate([np.random.default_rng(1).normal(2,0.5,200), np.random.default_rng(2).normal(6,1,300)])
d = R.RooDataSet.from_numpy({'x': drawn}, [x])
t = TSPlot('sp','sp',d,[sig,bkg],['sig','bkg'])
print(t.GetYieldFromSWeight('sig'), t.GetYieldFromSWeight('bkg'))   # 199.6  300.4
"
pytest -q tests/test_roostats_splot.py     # 8 passed, 100 % of splot.py
```

```mermaid
flowchart LR
    A["dataset + one density per species"] --> B["shapes[i][j] = f_j(x_i)"]
    B --> C["V = shapesᵀ shapes"]
    C --> D["inverse of V"]
    D --> E["weights = shapes V⁻¹ / row sums"]
    E --> F["yield = sum of a species' weights"]
```

## The number to check it by

A dataset drawn with **200 signal and 300 background** events gives back **199.6** and **300.4**. That is the test that matters: the weights are not a heuristic, they reproduce the composition of the sample.

## What is implemented

| method | |
|---|---|
| `GetSWeight(event, species)` | by name or by the order the species came in |
| `GetSWeights()` | rows of events, columns of species |
| `GetYieldFromSWeight(species)` | the sum of that species' weights |
| `GetYieldError`, `GetSWeightError` | from the weights themselves; a weight is a coefficient of the fit, so its error is 0 |
| `GetNEvents`, `GetNSpecies`, `GetSpecies`, `IsValid`, `GetName`, `GetTitle`, `Print` | |

Two refusals in full sentences: a plot with no dataset or no density says what the constructor needs, and two species of the **same shape** are refused because the overlap matrix is singular — no weight can tell their events apart. `tsplot` is registered in `src/xrdroot/roostats/registry.py` as `"splot": ["TSPlot"]`, so `ROOT.RooStats.TSPlot` is the class.

## Worth knowing when extending it

`pdf.getVal(nset)` does **not** read the event's values out of `nset` — it returns the same number for every event. The densities are evaluated by holding each observable at the event's value and calling `getVal()`, which leaves the observables holding the last event's values, as ROOT's own walk over a dataset does.
