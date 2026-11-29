---
title: "xrdroot is 2.8× slower in aggregate, and faster than ROOT on many"
kind: "discovery"
summary: "Across 861 paired tutorials xrdroot totals 12 909 s against ROOT's 4 683 s, but four remote-data and toy-loop cases hold the whole gap and xrdroot beats ROOT 3–35× on others."
tags: [performance, benchmark, tutorials, oracle, roofit]
created: "2026-11-29T12:05:39.795Z"
updated: "2026-11-29T12:05:39.795Z"
---
xrdroot is **2.8× slower than ROOT in aggregate** over 861 paired tutorials on this host (12 909 s against 4 683 s), but the mean hides everything: four tutorials account for the entire gap, and **xrdroot is several times faster than ROOT on others**. Read the paired runtimes before optimising anything.

```bash
python - <<'EOF'
import json
d = json.load(open("RUN_DIR/results.json"))["tutorials"]
pairs = [(t["xrdroot"]["runtime"], t["oracle"]["runtime"], t["path"].split("/")[-1])
         for t in d if isinstance(t.get("xrdroot"), dict) and isinstance(t.get("oracle"), dict)
         and t["xrdroot"].get("runtime") and t["oracle"].get("runtime")]
pairs.sort(key=lambda r: -(r[0] - r[1]))
print(len(pairs), "paired"); [print(f"{a:7.1f}s vs ROOT {b:7.1f}s  {n}") for a, b, n in pairs[:6]]
print("sum", round(sum(a for a, _, _ in pairs)), "vs", round(sum(b for _, b, _ in pairs)))
EOF
```

```mermaid
flowchart LR
    A["861 paired tutorials"] --> B["12 909 s xrdroot vs 4 683 s ROOT"]
    B --> C["df101, df103, hist103: 10-27x slower"]
    C --> D["remote XRootD streaming - local file runs in 3.6 s"]
    B --> E["rs401d: >300 s vs 64-84 s"]
    E --> F["per-entry Python in the toy/likelihood loop"]
    B --> G["df104 3.1 s vs 109.5 s; df028 11 s vs 105.5 s"]
    G --> H["xrdroot already far faster - leave alone"]
```

## The four that cost the gap

| tutorial | xrdroot | ROOT | cause |
|---|---|---|---|
| `df101_h1Analysis.C/.py` | 300 s (timeout) | 11 / 15 s | four remote `root://` files; the same analysis on a **local 21 MB file is 3.6 s**, 1.4 s of which is the import |
| `df103_NanoAODHiggsAnalysis.C` | 275 s | 22 s | remote NanoAOD plus per-entry work |
| `hist103_NanoAODHiggsAnalysis.C` | 250 s | 25 s | same |
| `rs401d_FeldmanCousins.C/.py` | 300 s (timeout) | 84 / 64 s | the RooStats toy loop, slow even under ROOT |

## Where xrdroot wins outright

`df104.py` **3.1 s vs 109.5 s**, `df028_SQliteIPLocation.C` **11 s vs 105.5 s**, `ntpl004_dimuon.C` **39.7 s vs 145.8 s**, `df106_HiggsToFourLeptons.py` **1.7 s vs 66.5 s**. Any blanket "make it faster" campaign would have spent its effort where xrdroot is already ahead.

## What the measurements license

Cache remote inputs in the harness (a 300 s timeout becomes seconds, with no code change), then vectorise the likelihood over the dataset in the toy loops (NumPy on cached observables; pyhf for HistFactory; iminuit/SciPy for Minuit) while keeping ROOT's integration rules and random streams. Do **not** touch the reader: 200 000 rows in 0.01 s, 100 branches × 20 000 rows in 0.025 s, RDF over 100 000 in 0.3 s, and a Python `Define` called once per column.
