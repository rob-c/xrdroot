---
title: "A container of a macro's class builds what is pushed into it"
kind: "discovery"
summary: "`clusters.push_back(j)` on a `std::vector<BxCluster>` stores a `BxCluster`, not the `int`: pycxx's opaque element type converts through the class the host's resolver answers, and roottest's `sample_writer.C` then writes instead of reading `fBits` off a number."
tags: [pycxx, stl, vector, roottest, newstl, declare, streamer]
created: "2026-06-11T00:00:00Z"
updated: "2026-06-11T00:00:00Z"
---

A class a macro declares at run time has no Python class when the macro is translated, so
`std::vector<BxCluster>` is built with an *opaque* element type: a placeholder carrying only the C++
name. An opaque element kept whatever it was handed, so `clusters.push_back(j)` stored the `int`
`j` — while C++ converts it, `clusters` holding `BxCluster` objects. The first symptom was not the
vector at all: `roottest/root/io/newstl/sample_writer.C` died on its `Fill()` with
`TypeError: int() argument must be a string … not 'NoneType'`, because the writer read `fBits` off
an `int`.

## Where the conversion belongs

`pycxx/std/containers.py`'s `_converted` is the one place a vector, set, map or pair element is
made, and it already built a *braced* list's element. It now also asks `_resolved_class(kind)` for
a value of any other type — the host's resolver, which `xrdroot.pyroot` supplies through
`extend_type_resolver` — and builds `made(value)`, which is C++'s implicit conversion. A type
nothing resolves, and a mapping (a row of members the writer hands over for an object already
made), are kept exactly as given, so nothing changes for a container of pointers, of ROOT's own
classes, or of a class no dictionary knows.

```mermaid
graph TD
  A["std.vector['BxCluster']()"] --> B["element: placeholders.BxCluster, opaque"]
  B --> C["push_back(3)"]
  C --> D{"_resolved_class(element)"}
  D -- "resolver answers" --> E["BxCluster(3): nhits 3, fBits 0x03000000"]
  D -- "nothing answers" --> F["kept as the int 3"]
  E --> G["tree Fill writes the TObject base row"]
  F --> H["writer reads fBits off an int: TypeError"]
```

## Proving it stays fixed

`tests/test_cint_declared_classes.py::test_a_push_of_another_type_builds_the_class_a_vector_stores`
declares `HeldCluster`/`HeldLaben`/`HeldEvent` exactly as the roottest does, fills three events of a
`HeldEvent*` branch, prints the nhits it read back and reopens the written file. With the engine's
conversion reverted the same run raises `MacroError: … int() … not 'NoneType'` at the `Fill()`, so
the test fails both ways the bug can show. The vector's own contract is pinned in pycxx by
`test_an_opaque_element_is_built_from_a_value_of_another_type_as_c_plus_plus_converts`, which also
pins that a value already of the class is copied (C++ copies into a vector) and that an unresolved
type keeps what it was given.
