# An abstract translated class refuses direct construction

A translated C++ class that leaves a pure virtual member had a generated `__init__` that
happily allocated an instance; the pure method is not emitted as an attribute. ROOT's PyROOT
refuses `ROOT.MyAbstractClass()` with `TypeError`, while a Python subclass that defines the
missing member is concrete, as a C++ override is. pycxx v2.11.57 emits `require_concrete(self)`
at the start of an abstract class's constructors; the runtime walks `_cxx_pure_` and
`_cxx_methods_` along the MRO and counts a name in a Python subclass's dictionary as an
override. For the same reason `TClass.New()` returns `None` for an abstract class, as ROOT's
`TClass::New` returns `nullptr` after the compiler rejects the allocation.

## What to do

- Bump the pycxx pin to v2.11.57 so translated classes carry the constructor guard.
- Check `_is_abstract(cls)` in `TClass.New` before the I/O-constructor fallback, which would
  otherwise swallow the guard's `TypeError`.
