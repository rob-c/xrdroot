---
title: "A braced list assigned to a container member builds the container, not a list"
kind: "gotcha"
summary: "An untyped braced list stored into a container-typed target must build the container, not a Python list; the declaration path already did, the assignment path did not."
tags: [translator, pycxx, containers, cpp-semantics]
created: "2026-11-29T17:56:36.932Z"
updated: "2026-11-29T17:56:36.932Z"
---
In C++ a braced list assigned to a container-typed target calls the container's `initializer_list` assignment, so `fVec = {17., 18.}` leaves `fVec` a `std::vector`. This kit's declaration path already built the container (`std::vector<double> fVec{}` was `ROOT.std.vector['double']()`), but the *assignment* path emitted a plain Python list, silently turning the member into a list.

```text
  std::vector<double> fVec{};           self.fVec = ROOT.std.vector['double']()   [ok]
  void Init() { fVec = {17., 18.}; }    self.fVec = [17.0, 18.0]                  [was a list]
                                        self.fVec = ROOT.std.vector['double']([...])[now]
                                                     ^ store() -> _braced_store()
```

## How it showed up

ROOT's own `tree/treeplayer/test/data.h` has

```cpp
std::vector<double> fVec{};
void Init() { ... fVec = {17., 18., 19., 20., 21., 22.}; }
```

and `tree/treeplayer/test/leafs.cxx` then calls `data.GetVecMember().resize(3210, 1001.f)`. Measured through the translator, the emitted line was `self.fVec = [17.0, ...]` and the program stopped at `AttributeError: 'list' object has no attribute 'size'`; after the fix the line is `self.fVec = ROOT.std.vector['double']([17.0, ...])` and the same probe prints `size=6` then `after=3210`.

## Where the fix lives

`pycxx/emit_calls.py`'s `store()` now asks `_braced_store()` before the scalar arm: a number keeps the conversion it had, and a container is built from the list. `_container_of()` moved from `VariableEmitter` (`emit_vars.py`) down to `ExprEmitter` (`emit_expr.py`) so the declaration path and the assignment path share one spelling rule - a plain list is still right where C++ deduced the container's type *from* the list, as `auto v = {1, 2}` does.

## What is still not C++

A braced list assigned to a **reference** to a container still rebinds the Python name rather than assigning into the object other aliases see. `tests/test_cint_vector_assignment.py` pins that this does not go through `assign_vector`, so a future round that makes it assign in place has its specification already written.
