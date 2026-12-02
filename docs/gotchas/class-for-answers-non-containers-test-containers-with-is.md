---
title: "class_for answers non-containers; test containers with is_container_class"
kind: "gotcha"
summary: "class_for answers non-containers (TLorentzVector, opaque types); test containers with is_container_class, not class_for"
tags: [trees, containers, coverage, addresses, reader]
created: "2026-12-02T14:31:29.652Z"
updated: "2026-12-02T14:31:29.652Z"
---
A branch of a standard container now reads into the container's own address, and the distinction that made it work had to be precise: `cppstd.containers.class_for` answers classes that are *not* containers — `TLorentzVector` is registered among the stand-ins, and any unknown single-word name becomes an `_opaque` type. The test is `issubclass(found, _Container)`, wrapped as `is_container_class(name)` in `src/xrdroot/cppstd/containers.py`.

## What happens

`class_for` is a *name resolver*, not a container predicate. It happily returns `TLorentzVector` (a stand-in beside the containers) and, worse, invents an `_opaque` class for any unknown identifier-shaped name — `class_for("NothingDeclared")` succeeds. Two call sites each had a real defect from trusting it as a container test: `pyroot/trees/bind.py::is_object` (a whole `map` branch bound as an object branch, so `SetBranchAddress(&map)` read `size=0` — the rebuilt copy was dropped because the raw object has no `.value` to put it in), and `pyroot/trees/reader.py::_container_of` (a `TTreeReaderValue` declared for an undeclared name invented an `_opaque` class and crashed calling it as a container over a map's value).

```mermaid
flowchart LR
    B[branch classname] --> C{is_container_class?}
    C -- no --> O[object branch: bind._Whole reads a rebuilt copy into a cell]
    C -- yes --> A[address_of: Map / Vector / Collection reads item by item]
    A --> P[&map in a macro: Cell unwraps via addresses._held, Map.put fills it]
```

## What to do

Use `is_container_class(name)` whenever the question is "is this branch/reader-name a standard container this kit makes", never `class_for(name) is not None`. A cell holding one (`&set`, `&map` as macros write them) unwraps in `addresses._held` to its container address.

## The numpy-identity flip beside it

A map's `kinds` for a numeric typedef answer either the typedef *class* or its NumPy *dtype*, depending on whether NumPy was reloaded before the class was built — and the coverage tracer makes `pyroot.core.maths` reload NumPy. Both arms of `_code_of`/`_kind_code` answer the same streamer code, so written files agree, but the class arm can never fire under the coverage gate (it is live in a bare `import xrdroot.cppstd.containers` process). Do not delete the class arm as dead; do not pin a test to it either. The gotcha page `docs/gotchas/a-map-s-typedef-kind-flips-with-numpy-s-module-identity.md` records it, and the real closure is making `TYPE_RESOLVER` answer one shape for a numeric typedef.
