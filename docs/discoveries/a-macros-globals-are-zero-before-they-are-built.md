A namespace-scope variable in translated C++ is bound to its zero value at the top of the Python module, before any dynamic initialiser runs. Constructors that run before a later global's declaration can therefore read its zero fields or write through an `Unconstructed` stand-in, exactly as C++ zero-initialises static storage and then dynamically initialises it in declaration order.

## Where it shows

`pycxx` `v2.11.61` emits the pre-declarations in `emit_module.py::_predeclare_values()` and defines `Unconstructed` in `runtime/objects.py`. The same release adds iterator and range erase to `std::set`, `std::multiset` and `std::map`, and compares pointers to objects by address through `address_order` so `this < &c` cannot recurse through the class's own `operator<`.

Tests: `tests/test_pycxx_programs.py`, `tests/test_std_cppstd_pure_containers.py`, `tests/test_pycxx_pointer_identity.py`, and xrdroot's `tests/test_pycint_macro_variables.py`. `test/bench` runs `bench -s` to exit 0 with these changes.
