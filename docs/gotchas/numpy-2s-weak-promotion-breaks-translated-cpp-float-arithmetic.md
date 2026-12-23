---
title: "NumPy 2's weak promotion breaks translated C++ float arithmetic"
kind: "gotcha"
summary: "NumPy 2 (NEP 50) silently degrades translated C++ float arithmetic — fmaf loses exactness and array reads return NumPy scalars; make both dtype-explicit."
tags: [numpy, nep50, float32, contraction, pycxx, oracle-parity]
created: "2026-12-23T21:20:45.948Z"
updated: "2026-12-23T21:20:45.948Z"
---
NumPy 2's weak-promotion rule (NEP 50) breaks translated C++ floating-point arithmetic in two places unless the arithmetic is made dtype-explicit: `pymaths.contraction.fmaf` multiplied its operands as they arrived (a NumPy 1 that made a NumPy float's product with a Python one a double kept it exact; NumPy 2 keeps it a float and rounds before the sum), and pycxx's C arrays read their elements as NumPy scalars (a Python double accumulated with a float element now rounds to the float at every step, where C widens the element and keeps the double). Both were found by tutorials that drift a float32 ulp at a time against the oracle: tree105 (a helix whose contracted `Float_t` multiply-adds came back unfused, 216 of 70000 numbers differing) and tree107 (a `Double_t` running sum of exact float32 chi2, 75 of 1000 entries differing with every chi2 bit-identical). The oracle itself settles what ROOT does: `__builtin_fmaf` on arm64 gives the fused value, and a plain double accumulates widened floats — probe it with a small macro before changing the arithmetic.

## What happens

- `fmaf`'s scalar path computed `product = a * b` as the operands arrived. Under NumPy 1, a NumPy scalar paired with a Python number promoted to double, so the product of two floats was exact and the one rounding left was the float's. Under NumPy 2 the product stays at the array's own width, rounds early, and the tie-breaking branch never fires: every contracted `Float_t` multiply-add of translated C++ silently became unfused.
- A C array's `__getitem__` returned NumPy scalars. `sumstat += chi2[n]` — a Python double plus a `np.float32` — used to give a double and now gives a float32: a `Double_t` accumulator rounded to the float at every step while every value it read was bit-identical to ROOT's.

## What to do

- Keep value-critical arithmetic dtype-explicit: `fmaf` takes `float(a) * float(b)` and adds in doubles, as its docstring always claimed; pycxx's `CArray.__getitem__` reads elements as plain Python numbers (`CharBuffer` already read a `char` as the `int` C promotes it to — the precedent to follow).
- Pin the fix with the oracle-proven numbers, not with round numbers: the helix step of tree105 and the chi2 row of tree107, each differing by a float's ulp between fused and unfused.
- When a NumPy bump lands again, grep the engines for arithmetic mixing NumPy scalars with Python numbers: NEP 50 also degrades integer accumulators — a `Long64_t` sum of int32 elements would wrap at 32 bits.

```mermaid
flowchart LR
    A[numpy 2 installed] --> B{where does implicit promotion remain?}
    B -->|a*b+c of floats| C[pymaths fmaf<br/>float() the operands]
    B -->|array element read| D[pycxx CArray<br/>python scalars on getitem]
    C --> E[tree105 bit-exact]
    D --> F[tree107 bit-exact]
```
