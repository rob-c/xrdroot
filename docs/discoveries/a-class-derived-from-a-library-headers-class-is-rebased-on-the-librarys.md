# A class derived from a library header's class is rebased on the library's

When a program includes the header of a library that is already loaded, the translation
re-declares the header's classes beside the program, and each method the `.cxx` defines
only arrives when the library is loaded and `rebound` replaces the name in the module.
A class the program writes as `class Derived : Base` was built on the header's copy
before that happened, so after the swap `Derived` still inherits the bodyless copy and
`d.f()` raises `AttributeError: 'Derived' object has no attribute 'f'`. `pycint/library/loading.py`
now walks the module and rebases every class on the library's own class.

## The swap fixes the name, not the bases

`_rebound` sets `module[name]` to the library's class (`completed(held, made)` copies the
defined members across). Any class object created earlier from the local copy keeps its
`__bases__` tuple pointing at that local copy, so the library's bodies never enter
`Derived`'s MRO. `_rebase(module, local, linked)` rewrites `value.__bases__` in place for
every class in the module whose bases contain `local`, substituting `linked`.

## The header's copy must stay around to find the classes

`_rebase` runs right after `module[name] = linked`, and asks `local` (the old value), never
the new one. A module that had not defined the class is skipped (`not isinstance(local, type)`).

```mermaid
flowchart LR
    H["header: class Base (declares f, no body)"] --> D["program: class Derived(Base)"]
    L["libBase: class Base (defines f)"] --> S["loading: module['Base'] = linked"]
    S --> R["_rebase: Derived.__bases__ = (linked,)"]
    R --> C["d.f() calls the library's body"]
```

## Why ROOT's tests hit it

`gtest/roofit/roofit/vectorisedPDFs/testVectorizedPDFs` builds `libVectorisedPDFTests`
from `VectorisedPDFTests.h` and `.cxx`; each `test*.cxx` includes the header, derives
`class TestArgus : public PDFTest`, and calls `resetParameters()` — a method only the
library defines. Every such row failed with the same `AttributeError` until the rebase.
