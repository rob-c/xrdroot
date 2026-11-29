---
title: "SaveGraph walks _inner._node's parent chain, not the graph root"
kind: "instruction"
summary: "RDF.SaveGraph must walk RDataFrame._inner._node's parent chain (not _graph.root); FromPandas is _from_numpy over columns and AddProgressBar is a batch no-op."
tags: [rdf, savegraph, frompandas, progressbar, selector-chain]
created: "2026-11-29T02:00:07.687Z"
updated: "2026-11-29T02:00:07.687Z"
---
`RDF.SaveGraph` needs the frame's **selector chain**, and the attribute that holds it is not obvious: an `RDataFrame` wraps the engine in `_inner`, whose `_node` is a selector naming its `parent` — walk that backwards and reverse for the filters and definitions in the order they were asked for. `_graph.root` looks promising and is a dead end (a bare `Root` with only `parent`).

```bash
python -c "import xrdroot.pyroot as R, numpy as np
f = R.RDF.FromNumpy({'x': np.array([1.0, 2.0])}).Filter('x > 0', 'positive')
print(R.RDF.SaveGraph(f))"
# digraph { ... \"node0\" [label=\"positive\"]; ... }
rg -n "class Selector|class Filter" src/xrdroot/rdf/graph.py      # parent, name, condition
```

```mermaid
flowchart LR
    A["RDataFrame._inner"] --> B["_node: a Selector"]
    B --> C["walk .parent, collecting .name"]
    C --> D["reverse the chain"]
    D --> E["DOT nodes in request order"]
```

## The three APIs, and what each really needed

| API | the load-bearing detail |
|---|---|
| `SaveGraph` | the chain lives on `_inner._node` via `.parent`, not on the graph's `root`; a filter given no name is not in ROOT's report, so unnamed steps are skipped |
| `FromPandas` | it is `_from_numpy` over `frame[col].to_numpy()`; a dict of *several* named frames is refused in a sentence rather than half-supported |
| `Experimental.AddProgressBar` | draws on a terminal during a loop; a batch run has none, so it is accepted and does nothing |

## Why this was worth measuring first

`--only analysis/dataframe` said **6 UNSUPPORTED**; three small APIs took it to **2** (`df035` and `df102` now PASS, both `df034` DIFF on the graph text). The remaining pair wants `RDF.Experimental.FromSpec`, which is a spec parser rather than a name. The same run also showed `geom` at **3** (two implementable, one `TControlBar` = GUI) — numbers before code, every time.
