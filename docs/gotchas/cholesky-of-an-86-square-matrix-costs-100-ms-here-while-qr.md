---
title: "Cholesky and inv of an 86x86 matrix cost 100 ms here, while QR and einsum cost a fraction of one"
kind: "gotcha"
summary: "On this shared Mac a Cholesky or LU factorisation of a 64-plus square matrix takes 76-310 ms under threaded OpenBLAS while QR and einsum take under a millisecond; solve linear fits by QR."
tags: [numpy, lapack, blas, performance, spline, fit]
created: "2026-12-03T09:38:13.047Z"
updated: "2026-12-03T09:38:13.047Z"
---
A weighted linear least-squares fit of a few hundred knots must not be solved through `np.linalg.cholesky`, `np.linalg.inv`, `np.linalg.solve` or `np.linalg.pinv` on this machine: at 86×86 the first three cost 76–310 ms and `pinv` 290–410 ms, where `np.linalg.qr` costs 0.2 ms and `np.einsum` 0.2 ms for the same-sized products. The cause is thread thrash in the threaded BLAS paths (`dpotrf`, `dgetrf`/`dgetri`, `dgemm` at this size), not arithmetic: the same calls take microseconds single-threaded.

## What was measured

The spline tile's fit (`src/xrdroot/spline.py`, `_factorised`) on the 86 bins of the RapidFit `mass` plot, taking the quickest of five runs at load average 40–60, 18 cores, 85 users:

| call | 86×45 | 86×86 |
|---|---|---|
| `np.linalg.qr(a, mode="r")` | 0.06 ms | 0.2 ms |
| `np.linalg.lstsq` | — | 0.65–1.2 ms |
| `np.linalg.cholesky(a.T @ a)` | 0.7 ms | 76–221 ms |
| `np.linalg.inv(a)` | — | 309 ms |
| `np.linalg.pinv(a)` | 47–263 ms | 286–410 ms |
| `np.einsum("ik,jk->ij", b, b)`, 86×86 | — | 0.2 ms |
| `b @ b.T` (one `dgemm`) | — | 11–19 ms |

`np.linalg.cholesky` bites hardest, because it looks like the right call for a normal matrix and is fast everywhere else: here it is 2600× slower than QR at the same size.

## What to do instead

```text
fit:  A = weighted design (bins x knots), b = weighted contents
      want: heights and covariance = inverse of (A^T A)

main, and in the tile before this fix   this fix
-----------------------------           -------------------------------
N = A^T A                11-19 ms       R = qr(A, mode="r")        0.2 ms
L = cholesky(N)          76-221 ms      inverse = back-substitute R
inv = substitute L                      covariance = einsum("ik,jk->ij",
heights = inv inv^T A^T b                     inverse, inverse)    0.2 ms
                                        heights = covariance A^T b
pinv(A) instead: 286-410 ms
```

Factor the *weighted design* by QR, not its normal matrix by Cholesky: `R` transpose `R` is the normal matrix, so QR takes the square root of the conditioning and never forms the product. Solve by substitution with a written-out triangular inverse rather than `np.linalg.solve`, and take the covariance as `R`'s inverse times its transpose built with `np.einsum` rather than a matrix multiplication, which avoids the small-`dgemm` path too.

A rank-deficient design has no factor to invert: detect it from the smallest diagonal entry of `R` relative to the largest, and fall back to `np.linalg.pinv` there, which is the minimum-norm answer the old code gave. That path is slow and should stay rare — a knot whose column is all noughts is the usual cause.

## Blast radius

Anything that runs while the machine is loaded: a GUI tile fitted on a click, a search that makes one fit per knot count, a benchmark gate. A `pinv` at 86×86 is a second, which is enough to fail a 150 ms budget in a way that looks like a slow machine rather than a slow algorithm.
