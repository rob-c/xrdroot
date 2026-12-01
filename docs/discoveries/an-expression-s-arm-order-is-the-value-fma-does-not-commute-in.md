---
title: "An expression's arm order is the value: FMA does not commute in Minuit2 ports"
kind: "discovery"
summary: "Minuit2's expression templates evaluate arms back to front, and a fusion is decided per site by probe, never by reading the algebra or the asm alone."
tags: [minuit2, bit-exact, fma, pyminuit2, oracle]
created: "2026-12-01T01:47:52.908Z"
updated: "2026-12-01T01:47:52.908Z"
---
The Minuit2 bit-exactness work (rounds 194–195, `src/pyminuit2/`) taught a lesson
that generalises to any port of compiled numerics: reproducing a binary's values
means reproducing its *evaluation order*, and the order is not the algebra.

MnMatrix.h's expression templates run `ABSum::operator=` as `= B; += A` — the
second arm first — and where an arm is scaled (`Outer(vg)/gvg`, `dx/delgam −
vg/gvg`) the kernel that evaluates it decides the rounding: `Mndaxpy` fuses its
product into the add, `Mndscal` rounds the product alone, and a fused
multiply-add does not commute. The Davidon update applies the negated `vg`
outer product before the `dx` one; reversing it changes four of six matrix
elements at the first update. Equally decisive and equally invisible in the
algebra: the line search's probes and the builder's state points are the PLAIN
`x + slam*step` (the `Mndaxpy` calls there carry a unit coefficient whose
product is exact), while the two-point denom in the same function is fused — so
"the binary uses FMA" is false as a blanket statement and true per site.

```text
C++ expression              kernels it lowers to          rounding
--------------------------  ----------------------------  -----------------------
vUpd =                       mndspr(-1/gvg, vg) FIRST    each share one fmadd,
   Outer(dx)/delgam          mndspr( 1/delgam, dx) then  order = the value
 w = dx/delgam - vg/gvg      Mndscal(vg, 1/gvg) first,   plain product,
                             Mndaxpy(dx, 1/delgam) then  fused in
 p = s0.Vec() + slam*step     Mndscal(step, slam),        PLAIN x + slam*step,
                             add with alpha == 1          no contraction
 denom = flast-f0-gdel*slam   (one expression)            fused (fmsub)
```

## How to settle a fusion question

1. Drive the oracle's own binary (`~/.local/root-oracle`) on controlled inputs
   — cling `Declare` at global scope, objects passed as arguments, `%.17g`
   output — and try the candidate orders until the answer is bit for bit.
   Brute-force over the 2–3 candidate orders beats decoding register-level asm.
2. Read the disassembly only to *explain* the result (`objdump -d
   ~/.local/root-oracle/lib/libMinuit2.so`), not to guess it: `fmadd` vs `mul`
   `add` per site.
3. Control flow decides as much as arithmetic: the narrowing loop is `while
   niter < maxiter` counting from the initial probe; the machine epsilon is the
   exact `2.220446049250313e-16`, not the `2.22e-16` literal; the Eps2
   tolerance floor is real and the machine-accuracy check lives *inside*
   `edm > edmval`.

## Where the round's probes live

`~/.cache/xrdroot-runs/ralph-round-202611302334/probe/` — `oracle_davidon.py`
(drives `DavidonErrorUpdator::Update` directly), `oracle_curved.py` /
`oracle_gauss.py` (whole fits traced through a `TracedFCN` adapter),
`diags_check.py` (the warning-emission probe for the remaining W0-302 work).
The committed write-up is
`docs/discoveries/minuit2s-expression-templates-evaluate-their-arms-back-to-front.md`.
