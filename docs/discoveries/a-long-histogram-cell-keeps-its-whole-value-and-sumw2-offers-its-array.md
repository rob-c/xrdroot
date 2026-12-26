A `TH1L`'s cells are `long long` values, so `GetAt` must return the stored integer
rather than round it through `float`; `GetSumw2()` returns an object whose
`GetArray()` gives the squared-weight array a C++ macro expects.

## Why

ROOT's `TH1L` derives from `TArrayL64`, whose `At` returns a `long long`; a
`long long` greater than `2**53` cannot survive a detour through `double`, which is
why `ConvertToTH1L` from an `RHistEngine<long long>` rounds `(1LL << 60) - 1` to
`1LL << 60`. The root cause was `Bins.GetAt` forcing `float`.

ROOT's `TH1::GetSumw2()` also returns a `TArrayD*`, not a bare pointer to doubles.
The Python implementation has long returned a NumPy array because callers mutate
and reshape it; a small `np.ndarray` view carrying `GetArray()` keeps that
behaviour while letting translated code call `GetSumw2()->GetArray()`.
