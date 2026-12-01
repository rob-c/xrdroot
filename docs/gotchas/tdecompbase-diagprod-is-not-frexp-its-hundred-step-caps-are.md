---
title: "TDecompBase::DiagProd is not frexp: its hundred-step caps are part of the answer"
kind: "gotcha"
summary: "Keep ROOT's DiagProd loop and its two hundred-step caps instead of re-deriving the product with frexp/ldexp; the caps decide the denormal and overflow rows."
tags: [root, linalg, numerics, oracle, porting]
created: "2026-11-29T17:56:25.395Z"
updated: "2026-11-29T17:56:25.395Z"
---
ROOT's `TDecompBase::DiagProd(diag, tol, d1, d2)` returns a diagonal's product as `d1 * 2**d2`, and `d1` is **not** `frexp`'s mantissa: the running product is kept in `[1/16, 1)` by multiplying or dividing by sixteen, and the number of such steps is capped at a hundred each way across the whole walk. Both caps change the answer, so read ROOT's source and keep its loop whole rather than re-deriving the same product with `frexp`/`ldexp`.

## What the caps do

`math/matrix/src/TDecompBase.cxx` at v6-40-04 is the text to copy:

```text
t1 = 1; t2 = 0; niter2 = niter3 = 0
for i in 0 .. n-1, while t1 != 0:
    if |diag(i)| > tol:
        t1 *= diag(i)
        while |t1| >= 1:      t1 *= 0.0625; t2 += 4; if ++niter2 > 100: break
        while |t1| < 0.0625:  t1 *= 16;     t2 -= 4; if ++niter3 > 100: break
    else:
        t1 = t2 = 0
```

The counters are **not** reset per element, which is the part a re-derivation gets wrong.

## The three rows that only the caps explain

Measured on the 6.40.04 oracle (`~/.local/root-oracle/bin/root -l -b -q`), with `tol = 1e-300` for the denormals and `0.1` elsewhere:

| diagonal | `d1` | `d2` |
|---|---|---|
| `{1e300}` | `2.420369946780824e+178` | `404` |
| `{1e300, 1e300}` | `inf` | `408` |
| `{1e-300, 1e-300}` | `0` | `-408` |

`{1e300}` needs 250 steps to come back under 1 and stops at 101, so `d1` is a large number and `d2` is 404 rather than the `1e300 = m * 2**e` answer. With two of them the second multiply overflows to `inf` and the exponent still advances by four. `{1e-300, 1e-300}` flushes to zero because the second product underflows before the (already exhausted) second cap lets it climb back.

## What is exact and what is not

Every operation is a multiply or divide by a power of two, so the portable rows agree bit for bit on any machine - no `refmachine.ROOTS_MACHINE` guard is needed and none is used in `tests/test_pyroot_linalg_decomp.py`. The oracle rows are pinned as the oracle's own decimal printout.
