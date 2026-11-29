---
title: "Three RDF APIs clear four of six UNSUPPORTED"
kind: "discovery"
summary: "RDF.SaveGraph, RDF.FromPandas and Experimental.AddProgressBar take the dataframe tutorials from 6 UNSUPPORTED to 2 (both PASS-to-DIFF flips), leaving only Experimental.FromSpec."
tags: [rdf, unsupported, savegraph, frompandas, tutorials]
created: "2026-11-29T01:14:49.316Z"
updated: "2026-11-29T01:14:49.316Z"
---
Four of the six `UNSUPPORTED` RDataFrame tutorials are cleared by three small APIs: `RDF.SaveGraph`, `RDF.FromPandas` and `RDF.Experimental.AddProgressBar`. Measured before and after: `--only analysis/dataframe` gave 6 UNSUPPORTED, and the individual runs now give `df035_RDFFromPandas.py` **PASS**, `df102_NanoAODDimuonAnalysis.C` **PASS**, and the two `df034_SaveGraph` tutorials **DIFF** (they run, but ROOT's DOT text is not ours byte for byte).

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 1 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out DIR \
  --only analysis/dataframe/df035_RDFFromPandas.py
```

```mermaid
flowchart LR
    A["RDF.SaveGraph"] --> B["DOT text + optional file"]
    A --> C["df034: UNSUPPORTED -> DIFF"]
    D["RDF.FromPandas"] --> E["one DataFrame -> FromNumpy columns"]
    E --> F["df035: UNSUPPORTED -> PASS"]
    G["Experimental.AddProgressBar"] --> H["batch no-op"]
    H --> I["df102: UNSUPPORTED -> PASS"]
```

## What each needed

`FromPandas` is `_from_numpy` over `frame[col].to_numpy()` for one DataFrame; several named samples are refused in a sentence rather than half-supported. `AddProgressBar` draws on a terminal during a loop, and a batch run has none, so it is accepted and does nothing. `SaveGraph` builds DOT from the plan's filters and actions — a valid graph of the same computation, not ROOT's exact text, which is why the two `df034` tutorials land on DIFF.

## What is left

`df106_HiggsToFourLeptons` (.C and .py) still refuses on `RDF.Experimental.FromSpec`, so the `rdf` component is at 2, not 0. The `geom` and `pycxx` components have not been measured yet in this session.
