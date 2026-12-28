# GenVector's rotations keep the vector's type and its eta coordinates overflow as C++ does

A GenVector rotation times a vector has the vector's class, not the rotation's; generic helpers such as `closeEnough(Rotation3D, V)` need that inference. `ROTATING_CLASSES` lists every rotating class bare and `ROOT::Math::`-prefixed; `RIGHT_RESULT_OPERATORS` adds `(name, "*")` for each, and `pycxx.Dialect.right_result_operators` lets `infer._type_binary` answer the right operand's type after `_free_result`.

## What this fixes

- `VECTOR_READS` spells both lowercase and uppercase readers; `_genvector_members` supplies `CoordinateType` and `Scalar` from the vector's first template argument, so `std::numeric_limits<Scalar1>::epsilon()` resolves in a template body.
- `RhoEtaPhiVector` has ROOT's beam cases: with `rho == 0`, `Z()` is `eta - etaMax` or `eta + etaMax`, `R()` is `max(|eta| - etaMax, 0)`; `etaMax` is 22756, `sinh`/`cosh` overflow to infinity, and the converting constructor scales `rho` by `z / Z()` when `|eta| > bigEta`.
- `three_of` accepts a foreign vector spelling `x()`, `y()`, `z()`.
