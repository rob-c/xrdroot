# An in-place RVec ufunc re-enters its own `__array_ufunc__`

NumPy's `NDArrayOperatorsMixin` implements `v += 1` by calling `np.add(v, 1, out=(v,))`.
When that ufunc is dispatched to `RVec.__array_ufunc__`, forwarding the `out` tuple
straight on makes NumPy call `RVec.__array_ufunc__` again for the same operation, so
every in-place arithmetic on an `RVec` ended in `RecursionError`. The fix is to unwrap
the inputs and every `out` operand through `_operand()` before calling the ufunc, then
return the explicit outputs (or the outputs NumPy made when an `out` entry was `None`).

The same round fixed three other RVec seams. An `RVec` built from a `(data, size)` pair
wraps borrowed memory: `_construct` now reshapes `np.asarray(memory).reshape(-1)[:size]`
so a `CArray` or `xrdroot.pyroot.stl.array<int,3>` indexes as numbers instead of failing
on `.item()`. `_operand()` flattens an object vector into a one-dimensional object array
with an explicit fill, because `np.asarray()` reaches through `pycxx` strings' sequence
protocol and turns two strings into a `(2, 1)` array. A branch of `RVec<char>` reads back
through `Vector.get`: `data()` is text, so the writer decodes it with `latin-1` into the
vector's integer dtype instead of handing NumPy a string to write as text.

```mermaid
flowchart LR
  A["v += 1"] --> B["np.add(v, 1, out=(v,))"]
  B --> C["RVec.__array_ufunc__"]
  C -.->|"forward out unchanged"| C2["re-entry: RecursionError"]
  C --> D["unwrap out through _operand"]
  D --> E["np.add(..., out=(ndarray,))"]
  E --> F["return the explicit out objects"]
```
