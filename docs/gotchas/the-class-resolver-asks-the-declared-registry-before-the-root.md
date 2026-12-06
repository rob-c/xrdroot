---
title: "The class resolver asks the declared registry before the ROOT namespace"
kind: "gotcha"
summary: "A declared template instance's name reaches the ROOT namespace walk, which answers the stand-in's synthetic instance - the declared registry must be asked first, and class lookups must keep the template arguments."
tags: [templates, resolver, declared-classes, reader]
created: "2026-12-05T23:13:11.800Z"
updated: "2026-12-05T23:13:11.800Z"
---
The name of a class the program declared reaches the ROOT namespace's type walk too - the host resolves it - and there a template's name answers the stand-in's own instance: a class with no `_cxx_layout_`, whose members the translation never made. The declared registry must be asked first.

## What happens

`std.array['ArrayHolderT<int>', 3]` builds a container whose element is the stand-in's synthetic instance when the ROOT walk answers first: `_root_type_part` finds `ArrayHolderT` in the host (the DECLARED registry), and the template stand-in's `__getitem__` makes a class for the arguments - a class with no layout of the members the program declared. A read's converted element then fails to be the container's element: `push_back` tries the element class's constructor overloads and finds none that takes a record (`roottest`'s `colWiseRead_31` failed with "no overload of `__init__` takes 2 arguments").

```mermaid
flowchart LR
    N["ArrayHolderT<int>"] --> W{"ROOT namespace walk first?"}
    W -- yes --> S["the stand-in's __getitem__:\na synthetic class, no layout"]
    S --> X["push_back finds no overload\nthat takes a record"]
    W -- "no: find_class first" --> D["the class the translation made,\nits layout naming the members"]
    D --> O["the element converts, the member refills"]
```

## What to do

`_resolve_root_type` asks `find_class` first: it matches by the layout's own C++ name, so `ArrayHolderT<int>` is the class the translation made, with its layout. A name of ROOT's own - `ROOT::Math::XYZTVector`, a `vector<int>` - is still nothing the program declared, and the walk answers it unchanged. The same loss of template arguments sat in `converted`'s class lookups: a member of type `ArrayHolderT<int>` was searched for by the bare `found.name`, which finds the template stand-in; the lookups ask by `class_name(found)`, the full spelling with its arguments.
