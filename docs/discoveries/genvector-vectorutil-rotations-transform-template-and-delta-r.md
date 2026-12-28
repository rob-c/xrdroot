# VectorUtil's rotations, Transform3D's template Rotation and LorentzVector's DeltaR

`VectorUtil::Rotate(v, alpha, axis)` applies Rodrigues's formula to the axis; `Rotate(v, rotation)` calls `rotation(i, j)`, which in ROOT's `Rotation3D` counts columns first and so transposes a `RotationZ` matrix. `Transform3D::Rotation<R>()` is a template member that builds `R` from the transform's 3x3 rotation, and `LorentzVector::DeltaR` wraps `dphi` into `(-pi, pi]` and uses eta unless `useRapidity` is true.

## What this fixes

- `VectorUtil` now has `ProjVector`, `PerpVector`, `Perp2`, `Perp`, `RotateX/Y/Z`, `Rotate(v, alpha, axis)`, `Rotate(v, rotation)`, `Mult`, `DeltaR2RapidityPhi` and the signed `InvariantMass`.
- `Transform3D.Rotation` is `@typed`, so `Rotation['RotationZYX']()` and `Rotation['ROOT::Math::RotationZYX']()` return the named rotation.
- `LorentzVector.DeltaR` exists; `LorentzVector<4D<float>>` is a single-precision subclass whose `DeltaR` rounds its Scalar return to float32, as ROOT prints 4.60575008392333984.
