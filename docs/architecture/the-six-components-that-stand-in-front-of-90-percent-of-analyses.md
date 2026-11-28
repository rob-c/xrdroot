---
title: "The six components that stand in front of 90 % of analyses"
kind: "architecture"
summary: "Ranked by what users meet first and what this session measured: startup (777 modules), reading at scale (already fast), object persistence (pointer arrays landed), RooFit/RooStats persistence, plot fidelity, then the maths tail."
tags: [roadmap, architecture, physics, persistence, performance]
created: "2026-11-28T16:08:13.413Z"
updated: "2026-11-28T18:00:30.621Z"
---
Six components stand between xrdroot and the first 90 % of physics analyses, and this session's measurements reorder them: **the reader is not one of the bottlenecks, startup is**. Evidence: df101 runs in 3.6 s on a local 21 MB file, of which 1.4 s is importing `xrdroot` and under 1 s is the whole analysis plus a 430-call Minuit fit; df102 runs 59 s over a 2.2 GB NanoAOD (2.4× faster with `EnableImplicitMT`) filtering 31 M muons.

```bash
python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes A,B --out DIR   # persistence scoreboard
python -m tools.tutorials unsupported RUN/results.json                                   # 88 refusals, 87 causes
python -X importtime -c "import xrdroot.pyroot" | rg -c "^import time:.*[|]"             # 777 modules
```

```mermaid
flowchart TB
    A["an analysis, in order"] --> B["1. import xrdroot (2 s, 777 modules)"]
    B --> C["2. read trees / RDataFrame at scale (fast: random I/O and columns)"]
    C --> D["3. write and re-read every object (persistence scoreboard)"]
    D --> E["4. RooFit / RooStats workspaces and results"]
    E --> F["5. plots fit to publish (130 DIFFs)"]
    F --> G["6. the maths tail: one tutorial per name"]
```

## The six, with what is measured

| # | component | state | what remains |
|---|---|---|---|
| 1 | **startup** | 777 modules, ~2 s before any physics | defer `xrdroot.tmva` out of `core/mathtools` (proven: −119 modules, needs the `fit/__init__` API kept as is) |
| 2 | **reading at scale** | 200 k rows 0.01 s; 100 branches 0.025 s; RDF 100 k rows 0.3 s; df102 59 s for 2.2 GB | throughput only - no stall found |
| 3 | **object persistence** | 34 of ~35 measured classes cross `tools/io_matrix` both ways; pointer arrays landed this session (`TFoam PASS PASS`) | ~2 800 classes with no `winfo` layout, and classes whose own `Streamer()` must be mirrored |
| 4 | **RooFit / RooStats persistence** | not started | `RooWorkspace::writeToFile`, ascii I/O, `RooLagrangianMorphFunc`, `RooSimWSTool`, writing a `HypoTestInverterResult` - 9+ tutorials |
| 5 | **plot fidelity** | 130 DIFFs, the largest bucket | line widths, font metrics, `TLatex` placement in `canvas/` |
| 6 | **maths tail** | `TF1Convolution`, `TLinearFitter`, `gMinuit` landed | `TMinuit::Contour`/`mnexcm`, GenVector rotations, Anderson-Darling, `TFoam::Write`'s grid |

## Why this order, after the measurements

Items 1 and 3 are what a user meets first — a two-second pause and "does it write my object back" — and each is cheap per unit of trust gained. Item 2 is already good enough that optimising it is premature. Items 4 and 5 are single subsystems with known name lists, and item 6 is the long tail that only matters once the first five are solid.
