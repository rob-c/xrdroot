---
title: "ROOT's Niederreiter is Sobol with the origin in front"
kind: "discovery"
summary: "ROOT 6.40's QuasiRandomNiederreiter is Sobol's sequence with the origin in front (measured over 5000 points); modelling that makes quasirandom.C PASS and corrected two pins written from the old model."
tags: [randoms, sobol, niederreiter, quasirandom, oracle-probe]
created: "2026-12-02T14:34:30.792Z"
updated: "2026-12-02T14:34:30.792Z"
---
ROOT 6.40's `ROOT::Math::QuasiRandomNiederreiter` is **Sobol's sequence with the
origin in front**, not a differently-tabulated family: a probe that draws one point
from each generator in the same loop shows `nied[i] == sobol[i-1]` at every one of
the first 5000 points, and the tutorial that counts empty bins
(`math/quasirandom.C`) prints the same 30512 for both. The kit used to give the
second generator a polynomial for its first coordinate, which made that coordinate
equal the second, and the tutorial's last line differed (30465 against 30512).

## The measurement

```text
i   sobol                 niederreiter
0   0.5      0.5          0.0      0.0     the origin, once
1   0.75     0.25         0.5      0.5     = sobol[0]
2   0.25     0.75         0.75     0.25    = sobol[1]
...
5000 points, 0 exceptions; also 0.000 0.500 0.750 0.250 for a 3-dimensional Next,
and RndmArray(2) gives 0 0 0.5 0.5
```

## What the code does now

`_Base2Sequence` gained `LEADING_ORIGIN` and an `_origin_given` flag: a sequence
that sets it answers the origin on its first `Next` **without consuming a point of
the recurrence**, so the call after it is the sequence's own first point. Only
`QuasiRandomNiederreiter` sets it. Two pins that had encoded the old behaviour -
`tests/test_pyroot_randoms.py`'s sequence and `RndmArray` tests - were corrected to
the oracle's numbers in the same commit, with the probe quoted in their docstrings.

`math/quasirandom.C` is PASS. The lesson generalises: a test written from the kit's
own model of a library function is not evidence; a probe of the oracle is.
