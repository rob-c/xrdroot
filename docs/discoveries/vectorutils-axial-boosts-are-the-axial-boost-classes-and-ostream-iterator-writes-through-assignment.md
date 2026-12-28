# VectorUtil's axial boosts are the axial boost classes

`ROOT::Math::VectorUtil::boostX`, `boostY` and `boostZ` are the same transformation as
constructing `BoostX(beta)`, `BoostY(beta)` or `BoostZ(beta)` and applying it to the
four-vector; the implementation delegates to the same `_boosted` helper with the other
two components zero. `testBoost.cxx` also streams a `Boost`'s three components through a
`std::ostream_iterator<double>(std::cout, "\t")`: the iterator writes each value on
assignment through its slot and then its delimiter, so no separate output-buffer
protocol is needed.

## Why the stream iterator is an engine class

`std::ostream_iterator` belongs to the C++ standard library, not to ROOT: adding it to
`pycxx.std.streams` with `__class_getitem__`, `__setitem__`, `__deref__` and `__iadd__`
lets both translated macros and ranges such as `GetComponents(oi)` use it, and the
stream's own `<<` supplies the formatting. The xrdroot pin moves to the pycxx tag that
carries the class.
