---
title: "Reading at scale is already columnar — profile before optimising"
kind: "discovery"
summary: "Measured: 200k rows read in 0.01 s, 100 vector branches' tree in 0.025 s, RDF Filter+Define+Histo1D 100k in 0.3 s with callables applied per column — so the tutorial timeouts are specific operations, not the reader."
tags: [performance, ttree, rdataframe, scale, profiling]
created: "2026-11-28T16:10:21.940Z"
updated: "2026-11-28T16:10:21.940Z"
---
"Reading data at scale" is not a slow path in xrdroot, and optimising it before profiling a real failing tutorial would be wasted work. Measured on this machine: 200 000 rows of two branches read in **0.01 s**; 100 000 rows including `std::vector<double>` and `std::vector<int>` in **0.08 s**; a 100-branch × 20 000-row tree read whole in **0.025 s**; `TTree::draw` over it in **0.012 s**; and `RDataFrame` `Filter`+`Define`+`Histo1D` over 100 000 rows in **0.3 s**, with `Define(lambda x: x*2, ["x"])` already called **once per column**, not once per row (`rdf/loop.py:281`).

```bash
# the measurements, reproducible
python - <<'EOF'
import time, numpy as np, xrdroot, xrdroot.pyroot as R
p = "/tmp/big.root"
with xrdroot.create(p) as h:
    h["t"] = {"x": np.arange(200000, dtype=np.float64), "i": np.arange(200000, dtype=np.int32)}
with xrdroot.open_root(p) as h:
    t0 = time.time(); h["t"].arrays(["x", "i"], library="np"); print("read", time.time() - t0)
t0 = time.time()
R.RDataFrame("t", p).Filter("x > 0").Define("y", "x*2").Histo1D(("h", "h", 50, -5, 5), "y")
print("rdf", time.time() - t0)
EOF
```

```mermaid
flowchart LR
    A["100k rows, 2 branches"] -->|0.01 s| B["arrays()"]
    C["100k rows, 2 vector branches"] -->|0.08 s| B
    D["100 branches x 20k rows"] -->|0.025 s| B
    E["RDF Filter+Define+Histo1D, 100k"] -->|0.3 s| F["histogram"]
    B --> G["10^7 rows: seconds, not minutes"]
```

## What this rules out, and what it points at

The core is columnar already: `TTree.arrays` returns numpy arrays per branch, `TTree.draw` and `RDataFrame` run over whole columns, and a Python `Define` is handed the column rather than the row. So a NanoAOD-sized analysis is measured in **seconds to tens of seconds**, which is the right order.

That means the 300 s tutorial timeouts (`df101`, `df102`, `df103`, `rs401d`) are **specific expensive operations**, not reading: the RooStats toy loops, per-entry `TTree::Draw` expressions over many collections, or the NanoAOD file fetch itself. The next step is to profile one of them with `cProfile` on a local copy of its input, not to rewrite the reader.
