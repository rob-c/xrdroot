---
title: "Core hot paths are benchmarked, and the Vavilov table is memoised for a 200x win"
kind: "instruction"
summary: "`tools/bench_core.py` measures core's hot primitives; memoising the Vavilov setup took `VavilovI` from ~9.9k to ~2.0M calls/s with unchanged values."
tags: [core, performance, benchmark, vavilov, profiling]
created: "2026-11-28T20:44:56.152Z"
updated: "2026-11-28T20:44:56.152Z"
---
`tools/bench_core.py` measures core's hot primitives as calls per second, and the first optimisation it argued for is a bounded memo on the Vavilov setup: `TMath::VavilovI` went from about 9.9k to about 2.0M calls/s when the same `(kappa, beta2)` repeats, with every value unchanged.

```text
before (ROOT's own behaviour: rebuild the table per call)
  vavilov_i        9,858 calls/s
  vavilov        350,636 calls/s
  voigt          441,110 calls/s
  landau_i     2,468,801 calls/s
  bessel_i0    3,212,679 calls/s
after the memo, same machine
  vavilov_i    2,052,492 calls/s      <- 208x
  vavilov        673,314 calls/s      <- 1.9x (its one-time setup is cached too)
```

## What the tool is

`python tools/bench_core.py [--only NAME] [--calls N] [--passes N] [--json FILE]` runs each case three times and reports calls per second from the best pass. The cases are one call of a primitive an engine makes in a loop: `VavilovI`/`Vavilov`, `Voigt`, `LandauI`, `DiLog`, `BesselI0`/`BesselJ0`, `Gaus`, `Hash`, `TRandom3.Rndm`/`TRandom1.Rndm`, `xrdroot.numerics.gauss.nodes`, and `xrdroot.cppstd.printf.cformat`. Numbers are per machine; compare two revisions, not two laptops.

## Why the Vavilov setup is memoised

`TMath::VavilovI` builds its own cumulative table on every call - `VavilovSet` fills the fit's fourteen `AC` and nine `HC` numbers from `(kappa, beta2)` alone and then integrates the density over 100 to 200 steps. A scan over `x` (a plot, a fit, a toy study) therefore repeats the identical table thousands of times. `_vavilov_setup` is now `@lru_cache(maxsize=32)` returning tuples, so a repeated parameter pair costs a dictionary lookup. ROOT's arithmetic is untouched: the table is built by the same code, from the same constants, and the 720-point oracle comparison in `tests/test_special_more.py` still matches to 1e-12 relative. The cache is asserted in `test_the_vavilov_table_is_built_once_per_pair_of_parameters_and_answers_the_same`.

## What was deliberately not done

Vectorising the Chebyshev cosine transform in `ChebyshevApprox` would change the summation order and therefore the last digits of the coefficients; the class is pinned to ROOT's printed values, so it stays scalar until a test can be written that allows for it. The same reasoning applies to the Bessel and Struve series, which are already within a few machine epsilons of ROOT and cost single-digit microseconds per call.
