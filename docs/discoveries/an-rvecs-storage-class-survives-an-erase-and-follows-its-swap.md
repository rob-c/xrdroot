# An RVec's storage class survives an erase and follows its swap

ROOT's `RVec::isSmall()` asks whether the data pointer is still the vector's inline buffer, not whether the current length fits there. `erase` and `clear` leave a grown vector grown, and `swap` has several branches that move whole buffers or exchange elements in place while keeping each vector's storage class.

## What ROOT's `swap` does

`RVecImpl::swap` trades pointers when both sides are already allocated (which includes adopting vectors), exchanges elements when neither side has to grow past its inline capacity, and grows a small vector that meets an oversized regular one. A small vector meeting an adopting vector takes the adopted buffer and becomes adopting too, while the adopting vector takes the small vector's elements and grows to a regular allocation. `ROOT::VecOps::swap` calls this `RVecImpl::swap`; `std::swap` uses move construction and assignment, which leaves both vectors allocated in the small-versus-regular cases, so the two spellings deliberately differ.

```mermaid
flowchart TD
    A[swap(a, b)] --> B{both not small?}
    B -- yes --> C[exchange data, size and adopting flag]
    B -- no --> D{one small and the other adopting?}
    D -- yes --> E[exchange data and adopting flag; both become allocated]
    D -- no --> F[exchange elements in place; grow a side that cannot hold the other's count]
```

The same pointer-identity rule makes a vector created by `(pointer, n)` neither small nor owning, and keeps it non-small after adopting is left behind. `ROOT::Internal::VecOps::RVecInlineStorageSize<T>::value` is the inline element count by type (12 for `int`, 8 for `double` on x86-64).

## Native RDF rows

The native RDF row fast path boxes each entry with `object.__new__` and fills the storage slots directly, so a new slot on `_RVec` has to be accepted by `vectorrows._vector_fields` and initialised there too. The class attribute `dtype` can be replaced by a test or a wrapper; the small-vector checks read `_data.dtype` so construction and assignment do not add descriptor reads to the original constructor's call count.

## Arithmetic and the VDT names

An integral `RVec<int>` divided by an integral scalar or vector is C++ integer division (truncated toward zero); the translator's `div()` helper only sees `RVec` objects and would otherwise fall into floating-point division, so `_RVec.__array_ufunc__` casts true-divide results back to the integral dtype. `ROOT.vdt.fast_*` delegates to `xrdroot.cppstd.cmath`'s existing VDT wrappers, the same functions `ROOT::VecOps` uses for fast maths.
