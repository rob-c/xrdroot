---
title: "The api-coverage dump goes stale after every class landed"
kind: "gotcha"
summary: "api-coverage.json still lists MathCore 114 missing though TStatistic/TRandomEngine landed in b5ab98ca — regenerate with `python -m tools.tutorials api-coverage` before quoting, and count plain names only."
tags: [api-coverage, roadmap, stale, mathscore]
created: "2026-11-30T07:14:46.798Z"
updated: "2026-11-30T07:14:46.798Z"
---
The dump is a stale snapshot of the coverage run, not of `main`: it still reports MathCore 114 missing although `TStatistic` and `TRandomEngine` — its only two plain names — landed in `b5ab98ca`. Regenerate the dump before quoting numbers, and always read the plain-name count rather than the total.

```bash
python -m tools.tutorials api-coverage            # rewrites /tmp/harness/api/api-coverage.{md,json}
cp /tmp/harness/api/api-coverage.json ~/.cache/xrdroot-runs/api/
```

```mermaid
flowchart LR
    A["api-coverage.json"] --> B["totals: 1047 present / 260 refused / 2779 missing"]
    B --> C["plain names only (no :: or <)"]
    B --> D["template instantiations — cannot exist in Python"]
    C --> E["the work: MathCore 2 (done), Tree 41, TreePlayer 31"]
    D --> F["decoration if implemented"]
```

## What the 2026-11-30 snapshot shows

| library | missing | present | refused |
|---|---|---|---|
| Gui | 213 | 0 | 0 |
| RooFitCore | 210 | 77 | 0 |
| Core | 207 | 98 | 0 |
| Eve | 197 | 0 | 0 |
| TMVA | 189 | 18 | 0 |
| ROOTNTuple | 156 | 15 | 24 |
| RGL | 133 | 0 | 0 |
| ROOTDataFrame | 132 | 14 | 0 |
| TreePlayer | 122 | 5 | 7 |
| MathCore | 114 | 37 | 0 |
| RooFit | 98 | 27 | 0 |
| Hist | 88 | 61 | 0 |
| Minuit2 | 73 | 33 | 0 |
| Geom | 69 | 45 | 0 |

Totals: 99 libraries, 1047 present, 260 refused, 2779 missing. Three clusters carry it: GUI/3-D (Gui + Eve + RGL = 543), the RooFit object model (RooFitCore + RooFit = 308), and frameworks above working engines (TMVA 189, ROOTNTuple 156, ROOTDataFrame 132, TreePlayer 122).

## After the plain-name filter

MathCore's 114 are 2 classes, now implemented. Tree's 61 are 41 plain (leaves, caches, SQL baskets, selector lists); TreePlayer's 122 are 31 plain (twelve `TFormLeafInfo*`, `TTreePlayer`, `TTreeFormulaManager`, `TTreeIndex`). The rest are `ROOT::Internal::*` and `ROOT::Detail::*` templates.
