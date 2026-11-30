---
title: "Bit-exact oracle pins mean reproducing the binary's fused multiply-adds"
kind: "instruction"
summary: "To pin oracle numbers past a tolerance, reproduce the oracle binary's arithmetic: its multiply-then-adds are fused (FMA) and the accumulation order is a running scalar. Find the sites by probe-diff and disassembly."
tags: [oracle, fma, bit-exact, numerics, arm64, minuit, fraction-fitter]
created: "2026-11-30T22:55:59.017Z"
updated: "2026-11-30T22:55:59.017Z"
---
An oracle comparison that pins numbers to more than a tolerance must reproduce the arithmetic the oracle binary evaluates, and on arm64 that arithmetic includes the compiler's floating-point contraction: clang emits `fmadd` for every multiply-then-add in the C++ sources, which rounds once where Python's separate `*` and `+` round twice. A likelihood surface whose bins are solved by a Newton iteration has kinks where one last place moves the answer a fraction's width, so a differently-rounded function is a different function. The method: dump the fixture's arrays once, evaluate ROOT's own `EvaluateFCN` at probe points (a cling-compiled copy of the C++ can dump per-bin partial sums), and iterate the Python candidate until every probe agrees bit for bit - the fused sites are found by trying `libm.fma` at each multiply-then-add and reading the disassembly (`objdump` shows one `fmadd` per contracted site: five in `ComputeFCN`, two in `FindPrediction`).

```mermaid
flowchart LR
    A["dump the fixture to arrays"] --> B["oracle EvaluateFCN at 203 probes"]
    B --> C["Python candidate: running scalar, libm log"]
    C --> D{"all probes bit-identical?"}
    D -- no --> E["disassemble the oracle library, add fma at that site"]
    E --> C
    D -- yes --> F["the FCN is the oracle's, on any machine"]
```

## Why fma and not re-derivation

The fused multiply-add is correctly rounded by IEEE 754, so emulating each site with the C library's `fma` reproduces the oracle binary's value exactly on every platform - the pins stay valid on CI's Linux and on NumPy 2. The fragility to acknowledge: the sites are this build's codegen, so a rebuilt oracle could fuse differently; the pins are pinned to the measured binary either way.

## Where the method stops

Bit-exactness of the FCN alone does not reproduce a stalled descent: the builder chain (`MnLineSearch`, the parabola factory, `DavidonErrorUpdator`, the EDM estimator) has its own contraction sites, found the same way - diff the two FCN-call traces, disassemble the class the first divergence lives in, fuse, repeat. The three-point parabola also turned out to use a different formula from the algebraically-equal one in the port (the centroid-shifted form), which moves the vertex at 1e-13 relative - far above rounding.
