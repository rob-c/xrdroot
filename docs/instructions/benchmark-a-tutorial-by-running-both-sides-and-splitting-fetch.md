---
title: "Benchmark a tutorial by running both sides, and split fetch from compute"
kind: "instruction"
summary: "The tutorials harness already benchmarks both sides via --oracle-prefix; split wall time into fetch and compute first — df101 is 254 s remote vs 3.6 s local, and df102 is 59 s MT vs 144 s."
tags: [tutorials, benchmark, oracle, profiling, performance]
created: "2026-11-29T02:52:08.190Z"
updated: "2026-11-29T02:52:08.190Z"
---
Benchmarking a tutorial means running **both** sides on this host, and the harness already does it: `--oracle-prefix ~/.local/root-oracle` runs the tutorial under ROOT and under xrdroot, compares stdout/files/images, and keeps each side's output under `RUN_DIR`. What the numbers show is that wall time usually belongs to something other than the code under test — remote XRootD streaming and the ROOT oracle's own run, not xrdroot.

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 10 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out RUN_DIR [--only path/to/tutorial]
python ~/.cache/xrdroot-runs/why.py RUN_DIR/results.json     # non-PASS grouped by cause
```

```mermaid
flowchart LR
    A["RUN_DIR"] --> B["xrdroot stdout / files"]
    A --> C["oracle stdout / files"]
    B --> D["compare.py: verdict"]
    C --> D
    A --> E["runtime per side"]
    E --> F["is the wall time ours or the network's?"]
```

## What the benchmarks actually said

| case | wall | where the time went |
|---|---|---|
| `df101`, four remote XRootD files (as the harness runs it) | 254 s | **network** |
| `df101`, one local 21 MB file | **3.6 s** | 1.4 s import, <1 s physics |
| `df102`, 2.24 GB local NanoAOD, `EnableImplicitMT` | **59 s** | 31 M muons filtered to 24 M pairs |
| `df102`, MT off | 144 s | threading earns 2.4× |
| RooStats tutorials (`rs101`, `rs401d`, `rf704`) | 100–213 s | the likelihood/toy loop — the real target |

## The three profiling lessons that survived

Wall-clock on a loaded box varies ±15 %, so a single run proves nothing — judge import changes by **module count** and everything else by repeated runs or `cProfile` self-times, never by cumulative time. A tutorial's timing must be split into *fetch* and *compute* before optimising, because fetching dominates whenever `root://` URLs are involved. And the reader is not a bottleneck: 200 k rows in 0.01 s, 100 branches in 0.025 s, a Python `Define` called once per column.
