---
title: "A class a namespace declares is that namespace's in the file it is written to"
kind: "instruction"
summary: "A class a namespace declares carries its qualified C++ name into the file - the streamer record, the checksum and its members' types - and the file's streamer list names a class before the classes its members reach."
tags: [namespaces, writer, streamer-info, checksums, layout]
created: "2026-12-05T23:12:29.674Z"
updated: "2026-12-05T23:12:29.674Z"
---
A class declared inside a namespace is that namespace's in any file it is written to: the streamer record names it `edm2::B`, the checksum is computed over the qualified name, and a member written with the bare name - `std::array<B,42>` inside the namespace - has the qualified one as its type. C++'s scope rules resolve the name; the file carries the resolution.

## The layout is where the qualification lives

The translation keeps the class findable by its own name alone - the code inside the namespace writes `B` - so the qualification lives in `_cxx_layout_`, the one place a library that writes objects member by member reads the C++ names from. `ClassDecl.namespace` carries the path (`_flatten` sets it, a template's instances inherit it through `copied`), and the layout spells the class, its bases and its members' types with the qualified names - `_spelled` resolves a bare name through `Program.qualified` for a data layout only, never for a method's signature, which stays as the program wrote it.

```mermaid
flowchart LR
    A["namespace edm2 { class B; class A { B b; }; }"] --> P["_flatten sets ClassDecl.namespace"]
    P --> Q["Program.qualified: B -> edm2::B"]
    Q --> L["_cxx_layout_: name edm2::A, member edm2::B"]
    L --> F["file: streamer edm2::A, checksum over the qualified name"]
```

## The file lists a class before the classes its members reach

`Catalogue.info` builds a member's class's information *while* building the owner's (`_object_array` describes the element), so a completion-ordered list names `B` before `A`. ROOT's own list names the owner first: a class's streamer information is finished - its elements *name* a member's class without describing it - before the member's is ever built. `Catalogue.asked` keeps the ask order and `entries()` follows it, which is the order `TClass::Init` warnings print in (`roottest`'s stdarray refs compare them line for line).

## What it moved

Five `roottest/root/io/stdarray` rows went DIFF -> PASS (`modelReadDict2TFile`, `modelReadDictTFile`, `modelReadDict2TFile`'s kin, `modelReadDictTXMLFile`, `modelReadNoDictTFile`, `aclic01`), and the `edm2::B` record is byte-identical to the oracle's (the kit's was the checksum of `B`, 0x42, where ROOT writes the checksum of `edm2::B`, 0x1a946).
