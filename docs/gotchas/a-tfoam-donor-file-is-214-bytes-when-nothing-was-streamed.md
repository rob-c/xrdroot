---
title: "A TFoam donor file is 214 bytes when nothing was streamed"
kind: "gotcha"
summary: "A minimal TFoam macro writes a 214-byte foam.root with no TFoam in it and MakeEvent segfaults ROOT 6.40.04 — check `ls -l` before harvesting, and read TFoam::Streamer for the initialization it needs."
tags: [tfoam, donor, streamer, root-oracle, harvest]
created: "2026-11-29T16:04:40.712Z"
updated: "2026-11-29T16:04:40.712Z"
---
A `TFoam` donor for the streamer layout cannot be made with the obvious macro: `Finalize()` does not compile without its two `Double_t&` out-parameters, `Finalize(mc, err)` with a hundred `MakeEvent()` calls **segfaults ROOT 6.40.04**, and the minimal macro writes a **214-byte** `foam.root` that contains no `TFoam` at all. Before harvesting, prove the donor is kilobytes, not bytes.

```bash
cd ~/.cache/xrdroot-runs/foam-donor
~/.local/root-oracle/bin/root -l -b -q mk.C
ls -l foam.root        # 214 bytes == the TFoam was never streamed; stop and fix the macro
rg -n "Streamer" ~/src/.xrdroot-scratch/rootsrc/math/mathcore/src/TFoam.cxx   # what it actually writes
```

| attempt | result |
|---|---|
| `f.Finalize()` | compile error — signature is `Finalize(Double_t&, Double_t&)` |
| `Finalize(mc, err)` after 100 × `MakeEvent()` | **segfault** inside ROOT (libRint stack, no xrdroot involved) |
| `SetkDim(1)` + `SetRho(new Rho2())` + `Initialize()` + `Write()` | `foam.root` = **214 bytes**, no streamed `TFoam` |

```mermaid
flowchart LR
    A["mk.C"] --> B{"ls -l foam.root"}
    B -->|"214 bytes"| C["nothing streamed: fix initialization order"]
    C --> D["TFoam::Streamer in math/mathcore/src/TFoam.cxx"]
    D --> E["donor in kilobytes"]
    E --> F["tools/harvest_infos.py -> winfo.INFOS"]
    F --> G["tools/io_matrix.py round trip"]
```

## The tooling was never the gap

`tools/harvest_infos.py` and `tools/io_matrix.py` already do harvest and round-trip, and carried the 34 classes that cross `.root` both directions. What is missing is a **valid ROOT-produced `TFoam` object**; without it there is no layout to harvest. The working harness is kept at `~/.cache/xrdroot-runs/foam-donor/mk.C` so the next attempt starts from a file that runs rather than a blank one.
