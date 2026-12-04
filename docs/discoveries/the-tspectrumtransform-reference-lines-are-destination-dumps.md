---
title: "The TSpectrumTransform reference lines are destination dumps, not return values"
kind: "discovery"
summary: "TSpectrumTransform reference lines record a C++ destination's contents - the result sits at the front with zeros behind, and op Q means Transform twice on one Settings"
tags: [pyspectrum, tspectrum, transforms, reference-data, tests]
created: "2026-12-02T12:28:11.469Z"
updated: "2026-12-02T12:28:11.469Z"
---
`TSpectrumTransform`'s reference files (`tests/data/spectrum-transform-6.40.txt`,
`spectrum2-transform-6.40.txt`) record what ROOT's C++ macro *wrote into a
destination it had made room for*, not what a transform returns. An engine
test that compares the engine's return value directly fails on length: the
1-D Haar forward of a size-16 source returns 16 numbers while the reference
line holds 32, and the 2-D Haar forward returns a 4×8 matrix while the
reference holds 4 rows of 16.

```text
engine transform(source)  ->  [======== 16 values ========]
C++ macro's dest          ->  [======== 16 values ========][==== zeros ====]
                                  the reference line keeps all 32
```

## The mapping

- A transform's result is as wide as its kind makes it — the imaginary
  Fourier kinds twice the rest — and it sits **at the front of the reference
  line, with zeros behind it**, exactly where `vector_out`/`matrix_out` leave
  the untouched part of a larger destination (`target.flat[:len(values)] = values`).
  Compare `out` padded (or truncated) into `zeros(len(expected))`, not `out`
  itself.
- The operation letter `Q` means **`Transform` called twice on one
  `Settings`**: the first call doubles a cosine's or sine's `size` (ROOT
  leaves `fSize` doubled), so the second call reads 32 channels with the
  first call's settings. Reuse the same `Settings` object and call twice —
  that quirk is what the reference pins.
- `F` is `filter_zonal` and `E` is `enhance`, each with the region set —
  `SetRegion(4, 11)` for 1-D, `SetRegion(1, 2, 2, 6)` for 2-D — and the
  filter/enhance coefficients (0.5 / 2.0) the macro passed.
- One more inversion to remember when reading pytest's output:
  `pytest.approx` reports *expected* length first — "Lengths: 32 and 16"
  means the reference held 32 and the actual list had 16, not the other way
  round.

The 2-D source the macro used is 4 rows of 16 channels, of which a 4×8
transform reads the first 8 columns; the first 8 columns of that formula are
exactly `[[f(i, j) for j in range(8)] for i in range(4)]`, so the engine test
can build either shape.
