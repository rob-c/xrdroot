# ROOT.clad differentiates a declared function with dual numbers

`clad::differentiate(f, 0).execute(x)` reaches xrdroot through the interpreter's translated line, so `ROOT.clad` differentiates the Python function `gInterpreter.Declare` made. A dual number carrying the value and its first two derivatives passes through the function's arithmetic and the `TMath` calls it makes; the chosen argument is seeded and the requested derivative is returned.

## What has to agree with Clad

- `clad::differentiate<2>(f, 0)` translates to `ROOT.clad.differentiate[2](f, 0)`: the order is a subscript, bare `differentiate` means order 1.
- `TMath::Min` and `TMath::Max` return the chosen a dual argument, so its derivative follows the branch; a constant branch contributes zero.
- `erf`'s derivative is `2/sqrt(pi) * exp(-x*x)` and `erfc`'s is its negative.
- `Power` with a dual exponent is evaluated as `exp(exponent * log(base))`.
- The host's `ROOT` global is swapped only while the function runs and put back in a `finally`, so later lines see the real namespace.
- Derivative orders other than 1 and 2 are refused with an `UnsupportedFeatureError` naming the order and the supported ones.
