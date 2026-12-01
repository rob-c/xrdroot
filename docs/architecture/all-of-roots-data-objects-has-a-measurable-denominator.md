---
title: "1155 of ROOT's 4086 classes answer: the remaining chunks, and which have branches"
kind: "architecture"
summary: "4086 classes: 1155 present, 873 refused, 2704 missing on main (2058 with the maths/tree branch); Core, Gui, maths and trees already have unmerged branches, RooFitCore/TMVA/RIO/Geom do not."
tags: [api-coverage, roadmap, gui, roofit, tmva, rntuple]
created: "2026-11-27T00:38:29.599Z"
updated: "2026-11-30T14:20:49.365Z"
---
ROOT 6.40.04's API dump holds **4086 classes**. On `origin/main` (0ec39cae) xrdroot answers **1155 present, 873 refused in a sentence, 2704 missing**; with branch `feat/tree-maths-tail` (900ac5e0) the same dump reads **2058 missing**, because that branch takes nine maths and tree libraries to zero.

```mermaid
flowchart LR
    A["4086 classes"] --> B["1155 present"]
    A --> C["873 refused"]
    A --> D["2704 missing on main"]
    D --> E["650 closed by the unmerged<br/>maths/tree branch"]
    D --> F["Core 205 + Gui 213<br/>on the unmerged audit branch"]
```

## Where the missing ones are, on main

| chunk | present / refused / missing | the largest single gaps |
|---|---|---|
| GUI and 3-D | 71 / 183 / 782 | `Gui` 213, `Eve` 197, `RGL` 133, `Ged` 35, `ROOTBrowsable` 23, `WebGui6` 17 |
| RooFit / RooStats / HistFactory | 190 / 14 / 337 | `RooFitCore` 209 (its caching layer), `RooFit` 98 |
| TMVA and ML | 21 / 0 / 262 | `TMVA` 189, `ROOTTMVASofie` 55, `MLP` 4 |
| Core and reflection | 121 / 1 / 248 | `Core` 205, `Thread` 22, `Recorder` 11 |
| IO, network, storage | 30 / 6 / 161 | `RIO` 63 (`RRawFile*`, `TBufferMerger`), `Net` 35 (`ROOT::Deprecated::TGrid*`, FTP) |
| Geometry | 49 / 0 / 99 | `Geom` 69 (`TGeoBoolNode`, `TGeoBatemanSol`, GDML), `Gdml` 7 |
| Histograms and painting | 112 / 0 / 98 | `Hist` 86 (mostly `RMergeableValue<TH1D>` instantiations), `Graf` 10 |
| Trees, RDF, RNTuple | 92 / 487 / 11 | on the branch; on main 470 (RNTuple 155, RDF 132, TreePlayer 122, Tree 61) |
| Maths | 344 / 182 / 27 | on the branch; on main 180 (MathCore 111, Minuit2 34, MathMore 35) |

## Three chunks are implemented on unmerged branches

`Core`'s 205 are done on `docs/audit-2026-11-29` (93 files under `pyroot/core/`, measured 280 present / 25 refused / 0 missing); `Gui`'s 213 on the same branch (10 files under `pyroot/gui/`, 57 classes); the maths and tree 650 on `feat/tree-maths-tail`. Nothing implements `RooFitCore` 209, `TMVA` 189, `Sofie` 55, `RIO` 63, `Geom` 69 or `Net` 35.

## The test-side standing, which is a different number

`tools/rootsuite/baseline.json`: 1630 PASS of 2820 (664 FAIL, 122 DIFF, 389 UNSUPPORTED, 11 SKIP, 4 TIMEOUT). `tools/tutorials/baseline.json`: 564 PASS of 1189 (87 DIFF, 63 FAIL, 326 SKIP, 134 UNSUPPORTED, 15 ORACLE-FAIL). An `Eve` class moves neither, which is why the class count is a denominator and the baselines are the queue.
