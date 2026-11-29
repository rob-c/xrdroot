---
title: "Filter api-coverage to plain names before planning work"
kind: "instruction"
summary: "Filter the coverage dump to names without \"::\" or \"<\" before planning: MathCore's 114 missing are 2 classes plus 112 templates, and TEntryList was already implemented."
tags: [api-coverage, roadmap, templates, tree, mathscore]
created: "2026-11-29T23:44:34.334Z"
updated: "2026-11-29T23:44:34.334Z"
---
Never promise a class from ROOT's manual: read the coverage dump, and filter to plain names before planning any work, because **MathCore's 114 missing classes are 2 classes and 112 C++ template instantiations**. Two names I had put on a to-do list — `TEntryList`, `TEventList` — turned out to be already implemented or absent from the dump entirely, and `TEntryList` lives at `src/xrdroot/pyroot/trees/entrylist.py`.

```bash
cd ~/.cache/xrdroot-runs/api && python - <<'PY'
import json
d = json.load(open("api-coverage.json")); want = {"Tree", "MathCore", "TreePlayer"}; out = {}
def walk(o):
    if isinstance(o, dict):
        if o.get("library") in want and o.get("status") == "missing":
            out.setdefault(o["library"], []).append(o["name"])
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(d)
for lib, names in out.items():
    pub = [n for n in sorted(names) if "::" not in n and "<" not in n]
    print(lib, len(pub), "plain of", len(names), ":", ", ".join(pub))
PY
grep -c "" src/xrdroot/pyroot/trees/entrylist.py   # 298 — already there
```

```mermaid
flowchart LR
    A["MathCore 114 missing"] --> B["112 template instantiations: TRandomGen<...>, TKDTree<int,float>"]
    A --> C["2 plain: TRandomEngine, TStatistic"]
    D["Tree 61 missing"] --> E["41 plain: TLeaf*, TTreeCache, TTreeCloner, SQL baskets"]
    F["TreePlayer 122 missing"] --> G["31 plain: TFormLeafInfo* x12, TTreePlayer, TTreeIndex"]
```

## What the plain names come to

| library | plain | missing | honest content |
|---|---|---|---|
| MathCore | 2 | 114 | `TRandomEngine` (empty abstract base), `TStatistic` (mean/variance accumulator) |
| Tree | 41 | 61 | the leaf classes `TLeafB/C/D/F/G/I/L/O/S`, the caches, `TTreeCloner`, the SQL baskets, `TSelectorList`/`TSelectorScalar`, `TTreeRow`/`TTreeResult` |
| TreePlayer | 31 | 122 | twelve `TFormLeafInfo*`, `TTreePlayer`, `TTreeFormulaManager`, `TTreeIndex`/`TChainIndex`, `TTreePerfStats`, `TSelectorDraw` |

So MathCore's whole plain-name list is one small class with a dozen accessors plus an empty base — a single afternoon closes that library, which a 114-row table had made look like a quarter.

## The trap in the count

`api-coverage.json` mixes classes ROOT's dictionary instantiates from templates with classes a macro can name. Summing `missing` per library ranks a library by its template breadth, not by missing behaviour, and it will send you to write `TFormLeafInfoMultiVarDimDirect` when what a tutorial needs is `TStatistic`.
