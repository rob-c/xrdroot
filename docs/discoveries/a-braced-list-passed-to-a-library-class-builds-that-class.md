# A braced list passed to a library class builds that class

ROOT's convergence test writes `testConvergenceSettings(formula, {x}, {a}, ...)` where the
parameter is a `RooArgSet`. A Python list has no `snapshot` and is not a `RooArgSet`, so the
translator now emits a library class's constructor for a braced argument to a parameter of
that class, while scalars, strings, enums, pointers and containers keep their existing
conversion. `std::initializer_list<T>` also keeps its element type: it now builds a typed
list whose elements are constructed as `T`, so an initializer list of `std::pair` values
answers `.first` and `.second` rather than lists.

## Why the two changes travel together

Both came from the same `testRooRombergIntegrator.cxx` translation: the braced argument
reaches `RooArgSet` and the typed initializer list reaches the assertion helpers. The tests
pin the translated form and the runtime shape of both values.
