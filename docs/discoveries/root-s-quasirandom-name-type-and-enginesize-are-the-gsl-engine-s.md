---
title: "ROOT's QuasiRandom Name, Type and EngineSize are the GSL engine's, and ROOT has no Size()"
kind: "discovery"
summary: "QuasiRandomSobol.Name() prints GSL's \"sobol\", Niederreiter's \"niederreiter-base-2\", EngineSize() is gsl_qrng_size (4976/1540 whatever the dimension), and ROOT has no Size() at all."
tags: [randoms, quasirandom, sobol, niederreiter, gsl, oracle-probe]
created: "2026-12-08T22:55:21.076Z"
updated: "2026-12-08T22:55:21.076Z"
---
`ROOT::Math::QuasiRandom<E>` is a thin template over a GSL quasi-random engine, so every reporting method hands back what GSL says and none of them describes the C++ class a macro wrote. `math/quasirandom.C` prints `r1.Name()` and `r2.Name()`, so it wants `sobol` and `niederreiter-base-2`, not `QuasiRandomSobol`; before this `xrdroot.pyroot.core.randoms` had no `Name()` at all and the tutorial died with `'QuasiRandomSobol' object has no attribute 'Name'`.

Measured on ROOT 6.40.04 at `~/.local/root-oracle` with a probe compiled against `Math/QuasiRandom.h` (the header is the authority here — it is short):

| call | Sobol | Niederreiter | where it comes from |
|---|---|---|---|
| `Name()` / `Type()` | `sobol` | `niederreiter-base-2` | `gsl_qrng_name` |
| `EngineSize()` | `4976` | `1540` | `gsl_qrng_size`, bytes of GSL's state |
| `NDim()` | the dimension asked for | the dimension asked for | ROOT's own |

```mermaid
flowchart LR
  A["math/quasirandom.C<br/>r1.Name(), r1.Next(x)"] --> B["QuasiRandom&lt;GSLQRngSobol&gt;"]
  B --> C["gsl_qrng_name -> sobol"]
  B --> D["gsl_qrng_size -> 4976"]
  B --> E["NDim() -> the dimension"]
  E --> F["xrdroot _Base2Sequence.NDim"]
  C --> G["xrdroot NAME class attribute"]
  D --> H["xrdroot ENGINE_SIZE class attribute"]
```

## What not to model

- **There is no `Size()`.** `QuasiRandom` has `EngineSize()`, which forwards to the engine's `Size()`; `s.Size()` on the ROOT object is a compile error. xrdroot keeps a `Size()` of its own on `_Base2Sequence` returning the dimension, with a docstring saying so.
- `EngineSize()` does not follow the dimension: `QuasiRandomSobol(1)` and `QuasiRandomSobol(6)` both report 4976.
- `Rndm()` is `GSLQuasiRandomEngine::operator()`, which is `assert(fQRng->Dimension() == 1)`: it is a one-coordinate sequence's draw and ROOT aborts on anything wider, so xrdroot refuses it with a full-sentence `UnsupportedFeatureError`.
- `Skip(n)` is `n` draws thrown away, returning `True` when each draw's status was zero.

## The numbers the tutorial prints

Empty bins of a 200×200 grid over 10000 points: pseudo-random (`RandomMT`, seed fixed) 31139, Sobol 30512, Niederreiter 30512 — the last two are equal because Niederreiter is Sobol with the origin in front. A probe and xrdroot agree on all three, which is what makes `math/quasirandom.C` PASS.
