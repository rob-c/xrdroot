---
title: "The six components that stand in front of 90 % of analyses"
kind: "architecture"
summary: "Startup is now ~0.6 s (772 modules) and pointer persistence crosses, so the ranked gaps are: startup leftovers, persistence breadth, RooFit/RooStats persistence, plot fidelity, then the maths tail."
tags: [roadmap, architecture, physics, persistence, performance]
created: "2026-11-28T16:08:13.413Z"
updated: "2026-11-28T18:20:12.521Z"
---
Six components stand between xrdroot and the first 90 % of physics analyses. This session moved two of them measurably: **import cost is down ~430 ms** (three eager tables deferred, 777→772 modules) and **pointer-bearing persistence now crosses** (`TFoam PASS PASS` in `tools/io_matrix`). The reader was never the problem: df101 runs 3.6 s on a local file with under 1 s of physics, and df102 runs 59 s over a 2.2 GB NanoAOD (2.4× faster with `EnableImplicitMT`).

```bash
env -u PYTHONDONTWRITEBYTECODE python -X importtime -c "import xrdroot.pyroot" | rg -c "^import time:.*[|]"   # 772
python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes TFoam,TLegend --out DIR                # persistence
python -m tools.tutorials unsupported RUN/results.json                                                          # 87 refusal causes
```

```mermaid
flowchart TB
    A["an analysis"] --> B["1. import (772 modules, ~0.6 s hot)"]
    A --> C["2. read trees / RDataFrame at scale - measured fast"]
    A --> D["3. write and re-read every object"]
    A --> E["4. RooFit / RooStats workspaces and results"]
    A --> F["5. plots fit to publish"]
    A --> G["6. the maths tail"]
```

## The six, with the current number attached

| # | component | measured state | what remains |
|---|---|---|---|
| 1 | **startup** | 772 modules, ~0.6 s with bytecode cache; was ~1.0 s of summed work | `pycxx` (~80 ms, via `core/declared.py`) and `drawable` (36 ms) - same local-import shape |
| 2 | **reading at scale** | 200 k rows 0.01 s; RDF 100 k rows 0.3 s; df102 59 s / 2.2 GB / 31 M muons | throughput only |
| 3 | **object persistence** | 34 of ~35 measured classes cross both ways; pointer arrays and artificial elements landed | ~2 800 classes with no `winfo` layout; classes needing their own `Streamer()` mirrored |
| 4 | **RooFit / RooStats persistence** | untouched | `RooWorkspace::writeToFile`, ascii I/O, `RooLagrangianMorphFunc`, `RooSimWSTool`, writing `HypoTestInverterResult` - 9+ tutorials |
| 5 | **plot fidelity** | 130 DIFFs, the largest bucket | line widths, font metrics, `TLatex` placement in `canvas/` |
| 6 | **maths tail** | `TF1Convolution`, `TLinearFitter`/`gMinuit` done; `fitLinear2.C` passes against ROOT | `TMinuit::Contour`/`mnexcm`, GenVector rotations, Anderson-Darling, FOAM's cell grid |

## Why this order

1 and 3 are what a user meets first and each is cheap per unit of trust. 2 is already good enough that optimising it would be premature. 4 is the largest single subsystem behind real analyses. 5 decides whether anyone keeps the output. 6 unblocks one or two tutorials per name, so it comes last.
