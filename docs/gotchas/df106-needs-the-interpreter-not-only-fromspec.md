---
title: "df106 needs the interpreter, not only FromSpec"
kind: "gotcha"
summary: "df106's two UNSUPPORTED tutorials need RDF.Experimental.FromSpec *and* gInterpreter->Declare of C++ RVec helpers, so the best honest outcome is FAIL, not PASS — read past the missing call before implementing it."
tags: [rdf, df106, fromspec, ginterpreter, unsupported]
created: "2026-11-29T02:23:54.861Z"
updated: "2026-11-29T02:23:54.861Z"
---
The last two `UNSUPPORTED` RDataFrame tutorials (`df106_HiggsToFourLeptons.C/.py`) will **not** become PASS when `RDF.Experimental.FromSpec` is implemented: past the spec they call `gInterpreter->Declare(...)` to JIT-C++ `GoodElectronsAndMuons`/`ComputeInvariantMass` over `ROOT::RVecF` and filter with those names. So the honest target for them is `UNSUPPORTED → FAIL` (or a scope decision), and implementing the spec parser alone buys a status change, not a passing tutorial.

```bash
sed -n '43,95p' ~/src/.xrdroot-scratch/rootsrc/tutorials/analysis/dataframe/df106_HiggsToFourLeptons.C
#   using ROOT::RVecF;  bool GoodElectronsAndMuons(const ROOT::RVecI &type, const RVecF &pt, ...)
#   gInterpreter->Declare( ... )
python -m tools.tutorials run ... --only analysis/dataframe/df106_HiggsToFourLeptons.C
```

```mermaid
flowchart LR
    A["df106"] --> B["FromSpec(json)"]
    B --> C["gInterpreter->Declare(C++ helpers)"]
    C --> D["Filter/Define by JIT'd name"]
    A -.-> E["unless the spec and the JIT both work, the best status is FAIL"]
```

## What the spec parser would need

The JSON is `{"samples": {name: {"trees": [...], "files": [...], "metadata": {...}}}}`. ROOT turns that into a **sample-aware** frame: a `sample` column distinguishing the samples, metadata columns per sample, and one tree name per sample. xrdroot has `RDatasetSpec`/`RSample`/`RMetaData` objects and a per-file `DefinePerSample` idea, but no parser — so `FromSpec` is the parser plus honest sample columns, not a one-line shim. Writing it without the sample columns would misreport a multi-sample analysis, which is worse than refusing.

## The rule this leaves behind

Before implementing an API for a tutorial, read the lines *after* the missing call: `df106` needed two things, and only the first was in the refusal message. A status metric can be satisfied by half a fix; a user cannot.
