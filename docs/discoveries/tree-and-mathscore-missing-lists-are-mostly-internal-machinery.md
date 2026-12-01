---
title: "Tree and MathCore missing lists are mostly internal machinery"
kind: "discovery"
summary: "Tree 61 / MathCore 114 / TreePlayer 122 \"missing\" is mostly ROOT::Internal/Detail templates; the user-facing leftovers are TEntryList, TEventList, TFriendElement, FitResult, Brent solvers."
tags: [api-coverage, tree, mathscore, templates, roadmap]
created: "2026-11-29T23:40:27.310Z"
updated: "2026-11-29T23:40:27.310Z"
---
The Tree, MathCore and TreePlayer "missing" lists are mostly **C++ internal and template machinery** — `ROOT::Internal::TArrayProxy<...>`, `ROOT::Detail::TBranchProxy`, `ROOT::Fit::BasicFCN<...>`, `TLeaf::GetValueHelper<long double>` — not API a macro calls, so a count of 61 + 114 + 122 overstates what is implementable by a wide margin. Filter by status before working the list.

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
    internal = [n for n in names if "::Internal::" in n or "::Detail::" in n or "<" in n]
    print(lib, len(names), "missing,", len(internal), "internal/template")
    print("  user-facing:", [n for n in sorted(names) if n not in internal][:12])
PY
```

```mermaid
flowchart LR
    A["Tree 61 / MathCore 114 / TreePlayer 122"] --> B["ROOT::Internal::*, ROOT::Detail::*, template instantiations"]
    A --> C["user-facing leftovers"]
    C --> D["TEntryList, TEventList, TFriendElement, TChainElement"]
    C --> E["ROOT::Fit::FitResult, ROOT::Math::BrentMinimizer1D, BrentRootFinder, DistSampler"]
```

## What is worth implementing, by kind

| class | why it is user-facing |
|---|---|
| `TEntryList`, `TEntryListBlock`, `TEntryListArray`, `TEntryListFromFile` | a macro builds a selection once and reuses it across trees |
| `TEventList` | `TTree::SetEventList` names it |
| `TFriendElement`, `TChainElement` | what `AddFriend` and a chain's element list return |
| `ROOT::Fit::FitResult` | the result of a `ROOT::Fit::Fitter` run |
| `ROOT::Math::BrentMinimiser1D`, `BrentRootFinder` | named by `MathCore` tutorials |
| `ROOT::Math::DistSampler` | sampling from a distribution object |

The rest — `TBufferSQL`, `TBasketSQL`, `TArrayProxy`, `TBranchProxy`, `TFormLeafInfo*` — are the C++ sides of readers and SQL baskets that xrdroot implements differently; naming them would be decoration, and several are template instantiations that cannot exist in Python at all.

## The plain names, measured (not estimated)

Filtering `"::" not in name and "<" not in name` over the same dump:

| library | plain names missing | of how many missing | what they are |
|---|---|---|---|
| **MathCore** | **2** | 114 | `TRandomEngine` (an abstract base no macro instantiates), `TStatistic` (a mean/variance accumulator) |
| **Tree** | 41 | 61 | `TLeafB`/`TLeafC`/`TLeafD`/`TLeafI`/`TLeafS`/`TLeafO`/… leaf classes, `TTreeCache`/`TTreeCacheUnzip`, `TTreeCloner`, SQL baskets (`TBasketSQL`, `TBufferSQL`, `TTreeSQL`), `TSelectorList`/`TSelectorScalar`, `TTreeRow`/`TTreeResult` |
| **TreePlayer** | 31 | 122 | twelve `TFormLeafInfo*` classes, `TTreePlayer`, `TTreeFormulaManager`, `TTreeIndex`/`TChainIndex`, `TTreePerfStats`, `TSelectorDraw`, `TMPWorkerTree*` |

`TEntryList` is **already implemented** (`src/xrdroot/pyroot/trees/entrylist.py`, 298 lines) — the earlier list of "worth implementing" names was written from ROOT's manual, not from this dump, and two of them were already present. Measure before promising.

So MathCore is *two classes* short, not 114; its 112 templates (`TRandomGen<…>`, `TKDTree<int,float>`) cannot exist in Python.
