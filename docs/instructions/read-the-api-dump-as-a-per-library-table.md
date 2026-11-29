---
title: "Read the API dump as a per-library table"
kind: "instruction"
summary: "Script the API dump into a per-library table: 1047 present, 260 refused, 2779 missing, concentrated in Gui 213, RooFitCore 210, Core 207, Eve 197, TMVA 189 — and size is not tutorial demand."
tags: [api-coverage, roadmap, roofit, gui, measurement]
created: "2026-11-29T23:38:58.713Z"
updated: "2026-11-29T23:38:58.713Z"
---
The API dump can be read as a per-library table in ten lines: 99 libraries, **1047 classes present, 260 refused, 2779 missing**, and the missing count is concentrated in GUI/3-D and the RooFit object model rather than spread thinly. Read it with the script below rather than counting rows by eye.

```bash
cd ~/.cache/xrdroot-runs/api && python - <<'PY'
import json
d = json.load(open("api-coverage.json")); rows = []
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, dict) and "classes" in v:
                rows.append((k, v["classes"].get("present", 0), v["classes"].get("refused", 0),
                             v["classes"].get("missing", 0)))
            walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(d)
seen = set(); out = []
for name, pres, ref, miss in rows:
    if name not in seen: seen.add(name); out.append((miss, name, pres, ref))
print(sum(p for _,_,p,_ in out), sum(r for _,_,_,r in out), sum(m for m,_,_,_ in out))
for m, name, p, r in sorted(out, reverse=True)[:18]:
    print(f"{m:5d} missing ({p} present, {r} refused)  {name}")
PY
```

```mermaid
flowchart LR
    A["2779 missing classes"] --> B["GUI + 3-D: Gui 213, Eve 197, RGL 133"]
    A --> C["RooFit object model: RooFitCore 210, RooFit 98"]
    A --> D["frameworks: TMVA 189, ROOTNTuple 156, ROOTDataFrame 132, TreePlayer 122"]
    A --> E["maths and IO: MathCore 114, Hist 88, Minuit2 73, Geom 69, RIO 64, Tree 61"]
```

## The table this run produced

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
| RIO | 64 | 9 | 6 |
| Tree | 61 | 12 | 0 |
| ROOTTMVASofie | 55 | 0 | 0 |

## Size is not demand

`TPaletteAxis` was named by **11** tutorial files and is now implemented; `THistPainter`, `TGraphPainter` and `TGraph2DPainter` — 356 methods between them — are named by **0** files in the tutorial tree, roottest and root-oracle/test. The classes with real tutorial demand sit in **RooFitCore/RooFit**: `rf513`'s factory and `RooSimWSTool`, `rf401`'s `RooDataSet` from a `TTree`, `rf402`'s `add`, `RooWorkspace::writeToFile`, ascii I/O.
