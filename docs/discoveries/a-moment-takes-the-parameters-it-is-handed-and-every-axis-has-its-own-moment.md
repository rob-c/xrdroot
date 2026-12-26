A TF1 moment uses the absolute value of the function and, when parameters are given, sets
them on the function first — `TF1_EvalWrapper` calls `SetParameters`, so the test's
`Mean(-10, 10, par, eps)` leaves those parameters behind. `Mean` and `Variance` forward their
`params` to `Moment`/`CentralMoment`; without that a `gaus` made with ROOT's zero defaults
integrates the zero function and every moment is `nan` at the caller, not `0`.

## Every axis has a moment

ROOT's `TF2::Moment2` and `TF3::Moment3` divide the box integral of `x^nx y^ny z^nz f` by the
box integral of `f`; the central versions subtract each axis's mean only when that axis's power
is nonzero. A zero integral logs `Integral zero over range` and returns `0`. The helper
integrator keeps the function's own `fNpx`/`fNpy`/`fNpz`, so a test that raises those to 100
raises the work of every moment too. The translated `CompiledTF3` lambda also needs
`ROOT::Math::bigaussian_pdf` and `normal_pdf` to accept coordinate arrays: `pymaths.rootmath`
now returns the vectorised shapes result directly (numpy.float64 is still a float), keeping
the compatibility identity with `ROOT.Math` while avoiding a point-at-a-time fallback.
