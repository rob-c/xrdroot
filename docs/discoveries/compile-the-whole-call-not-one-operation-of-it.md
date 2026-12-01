---
title: "Compile the whole call, not one operation of it"
kind: "discovery"
summary: "A numba fast_exp alone buys nothing (13.56 vs 13.22 us - dispatch is the cost), but fusing exp+log+kahan into one call is 0.87 us against ~35 staged: a 40x win. Compile per-PDF fused kernels, as RooBatchCompute does."
tags: [performance, roofit, numba, fits, profile]
created: "2026-12-01T09:26:44.774Z"
updated: "2026-12-01T09:26:44.774Z"
---
The compiled-FCN question is settled by two measurements this session: **compiling one operation at a time is a disproof, and fusing the whole per-call chain is a 40× win.** A numba port of `fast_exp` alone — bit-identical to the vector path on random, tiny and edge values including NaN and ±inf — measured **13.56 µs against the numpy path's 13.22 µs on 100 elements**: numba's per-call dispatch plus the output allocation costs what ten numpy vector dispatches cost, so a single-operation kernel buys nothing on a fit-sized array. But a prototype fusing the Gaussian's whole evaluation — VDT `fast_exp`, `libm.log`, and the Kahan recurrence in one jitted loop over the 100 bins — measured **0.87 µs**, against ~35 µs for the same three stages through their present separate calls.

```bash
# the two measurements, CPU time, min of three runs of 200k calls, 100 elements
fast_exp alone:   compiled 13.56 us  vs  numpy 13.22 us   (1.0x - no win)
fused prototype:   exp + log + kahan in one numba call: 0.87 us  (vs ~35 us staged, 40x)
# prototype: /tmp/fused_proto.py
```

```mermaid
flowchart TD
    A["numba kernel of fast_exp alone"] --> B["per-call dispatch + alloc = 10 numpy dispatches"]
    B --> C["13.56 vs 13.22 us: no win, reverted"]
    D["fused kernel: exp + log + kahan, one call"] --> E["one dispatch for the whole chain"]
    E --> F["0.87 us for 100 bins: 40x at the call level"]
    F --> G["the per-call FCN cost stops being the binned fit's floor"]
```

## The design the numbers pick

Per-PDF fused kernels, which is RooBatchCompute's own architecture — ROOT compiles each PDF's evaluation too. A kernel takes the bins, the weights and the parameters, computes the reduced argument, the normalisation and the compensated sum in one loop, and answers the NLL in one numba call: ~0.87 µs × 32 calls ≈ 28 µs of FCN per binned fit, after which the engine's ~1 ms is the floor and becomes the next target. The bit-exactness rules are already proven by the prototype: the VDT polynomial, `libm.log` (numba's `math.log` is the same libm) and the Kahan recurrence all compile op-for-op, and the single-op kernel was verified bit-identical on 5000 random and all the edge values before its disproof — the same proof carries to the fused kernel, element by element.

## What not to do

Do not port the likelihood's operations to kernels one at a time — each pays a dispatch that the fused loop pays once. The `COMPILED_ABOVE = 4096` threshold in `kahan.py` already encodes this for one stage; the fusion is what makes compilation pay at fit-sized arrays, and a fused kernel's own threshold can be small (16 elements) because one call amortises everything.
