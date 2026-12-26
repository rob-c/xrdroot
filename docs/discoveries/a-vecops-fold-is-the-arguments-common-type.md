# A VecOps fold is the arguments' common type

`ROOT::VecOps::DeltaPhi` (and `DeltaR2`, `DeltaR`, `InvariantMass`, `InvariantMasses`) is a
template over its argument types. Its `Common_t` is `std::common_type_t<T0, T1, ...>`, or the
type of the explicit turn argument when one is passed: `DeltaPhi(1.0, 0.0, 180.f)` deduces
`Common_t` as `float` from that third argument, not from the two doubles. The subtraction is
computed in the arguments' common type, then widened for `std::fmod` against `2.0 * c`, and the
result converts back to `Common_t`. That is why two floats fold against a float pi and hit
exactly `-1.0` at the boundary, where a double pi gives `-0.9999998251544397`.

The Python runtime cannot see that static type by itself: pycxx's `f32` rounds to single but
returns a Python `float`, which NumPy treats as a double. So the translated call must keep the
C++ argument types: the ROOT dialect's `kinematic` call hook wraps scalar `float` arguments in
the runtime's `float32(...)` (a NumPy single), and the `common_type_calls` dialect table tells
the type inference that the call's result is the common element type - scalar for
`InvariantMass`, a vector for `InvariantMasses`, and automatic for the Delta functions. The
`pyrdf` kernel takes `c=None` to mean "fold against the arguments' own common type" rather
than always against a float64 pi.

```mermaid
flowchart LR
  A["DeltaPhi(0.f, 2.f * c - 1.f)"] --> T["translated float32(...) arguments"]
  T --> K["pyrdf kernel: Common_t = float32"]
  K --> P["fold against a float32 pi"]
  P --> E["exactly -1.0 at the boundary"]
  T --> C["common_type_calls gives decltype/return type"]
```
