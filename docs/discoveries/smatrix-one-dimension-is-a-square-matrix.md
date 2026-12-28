# `SMatrix<T, N>` with one dimension is a full square matrix

`ROOT::Math::SMatrix<double,3>` keeps nine numbers and `m(0,1)` and `m(1,0)` independent; only an explicit `MatRepSym<double,3>` mirrors the triangle. The oracle prints `default 5 7 9 72` and `sym 7 7 9 48` for the two forms. `_declared_shape` now always returns `MatRepStd` unless a `MatRepSym` is named, and the representations keep their own storage counts.

## What this fixes

- `SMatrix["double", 3]` is `SMatrix["double", 3, MatRepStd["double", 3, 3]]`, not `MatRepSym`.
- `SMatrix.kSize` stays `D1*D2` (9); `MatRepSym.kSize` stays the stored triangle `D*(D+1)/2` (6).
- `AssignSym::Evaluate` refuses a non-representation matrix with a full sentence.
