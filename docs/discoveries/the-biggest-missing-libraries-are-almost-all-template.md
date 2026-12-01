---
title: "The biggest missing libraries are almost all template instantiations"
kind: "discovery"
summary: "Plain-name filter changes the ranking: TMVA 189 missing is 1 real class, ROOTNTuple 156 is 0, ROOTDataFrame 132 is 0; the real work is GUI/3-D (485), RooFitCore+RooFit (143)."
tags: [api-coverage, roadmap, templates, plain-names]
created: "2026-11-30T14:10:12.665Z"
updated: "2026-11-30T14:10:12.665Z"
---
The big libraries are almost entirely **template instantiations**: filtering the dump to names without `"::"` or `"<"` turns TMVA's 189 missing into **1** (`Pattern`), ROOTNTuple's 156 into **0**, ROOTDataFrame's 132 into **0**, and MathCore's 114 into 2 — both of which are now implemented (`TStatistic`, `TRandomEngine`, `b5ab98ca`).

```bash
cd ~/.cache/xrdroot-runs/api && python - <<'PY'
import json
d = json.load(open("api-coverage.json")); out = {}
def walk(o):
    if isinstance(o, dict):
        lib = o.get("library")
        if lib and o.get("status") == "missing": out.setdefault(lib, []).append(o["name"])
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(d)
for lib, names in sorted(out.items(), key=lambda kv: -len(kv[1]))[:12]:
    plain = [n for n in names if "::" not in n and "<" not in n]
    print(f"{lib:16s} {len(names):4d} missing, {len(plain):4d} plain, e.g. {', '.join(sorted(plain)[:3])}")
PY
```

```mermaid
flowchart LR
    A["2779 missing classes"] --> B["template instantiations"]
    A --> C["real classes"]
    B --> D["TMVA 188 of 189, ROOTNTuple 156 of 156, ROOTDataFrame 132 of 132"]
    C --> E["Gui 209, Eve 161, Core 138, RGL 115, RooFitCore 105"]
    C --> F["RooFit 38, Hist 35, TreePlayer 31, MathCore 2"]
```

## Plain names missing, 2026-11-30 snapshot

| library | missing | plain | examples |
|---|---|---|---|
| Gui | 213 | 209 | `FontAttributes_t`, `TBrowserPlugin`, `TDNDData` |
| RooFitCore | 210 | 105 | `RooAbsCache`, `Roo1DTable`, `RooAICRegistry` |
| Core | 207 | 138 | `CpuInfo_t`, `Event_t`, `ExceptionContext_t` |
| Eve | 197 | 161 | `TEveArrow`, `TEve3DProjection` |
| TMVA | 189 | **1** | `Pattern` |
| ROOTNTuple | 156 | **0** | — |
| RGL | 133 | 115 | `TArcBall`, `TGL5DDataSet` |
| ROOTDataFrame | 132 | **0** | — |
| TreePlayer | 122 | 31 | `TFormLeafInfo`, `TTreeIndex` |
| MathCore | 114 | 2 | both implemented already |
| RooFit | 98 | 38 | `RooBernstein`, `RooBukinPdf` |
| Hist | 88 | 35 | `TBinomialEfficiencyFitter`, `TConfidenceLevel` |

## What actually remains

Three groups, by where the work is: **GUI and 3-D** (Gui 209 + Eve 161 + RGL 115 = 485 plain names, every one needing a window), **the RooFit object model** (RooFitCore 105 + RooFit 38), and **the long tail of non-template classes** (Core 138 recorded-struct typedefs, Hist 35, TreePlayer 31). ROOTNTuple, ROOTDataFrame and TMVA are *done* in plain-name terms whatever their totals say.
