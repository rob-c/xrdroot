---
title: "A class member at split level one is a branch of its own"
kind: "instruction"
summary: "A class member at split level one is a branch of its own holding its whole record, carrying the kBranchAny the first fill's InitializeOffsets gives a childless kAny sub-branch."
tags: [writer, split, branches, bits, ttree]
created: "2026-12-04T21:56:23.678Z"
updated: "2026-12-04T21:56:23.678Z"
---
`TTree::Branch(name, &obj, 32000, 1)` of a class with a class member is a top branch with a branch per member, the class member's branch holding it whole - `fID` the member's, `fType` 0, one leaf typed the member's class - measured on the 6.40 oracle, whose dump and basket bytes this kit now reproduces exactly.

```mermaid
flowchart LR
    A["Branch(name, &amp;obj, 32000, level)"] --> B{"split level"}
    B -- "0" --> C["one whole branch\nfID -1, the record streamed"]
    B -- "1" --> D["top fID -2\n+ a branch per member"]
    B -- "2+" --> E["members split under it\nfType 2"]
    D --> F["class member's branch:\nfID its own, fType 0,\nthe whole record,\nkBranchAny by the first fill"]
    E --> G["kAny with children:\nno bit - InitializeOffsets\nresets it"]
```

## The bit arrives by a second pass

The class member's branch carries `kBranchAny`, and the bit is set not by `TBranchElement::Init` (whose list of streamer types does not name `kAny`) but by the first fill's `InitializeOffsets` (TBranchElement.cxx:3371): a sub-branch with no branches under it whose element type is past `kObject` gets `kBranchAny`, whatever the class; every other sub-branch has it reset. `SplitDeclared._flags` asks both passes, and both ask the question of the branch's own class - the class the member is, not the class that declared it - because ROOT's `CanSelfReference(fBranchClass)` does. A whole branch of a plain macro class carries `kBranchAny` too (`MacroWhole` passes the bit the catalogue's `tobject` answer says), keeping `kBranchObject` only for a class that really derives from `TObject`.

## The kind a macro's class gets

A class of numbers alone, standing on no base, is `Macro`'s; anything else (a `TString`, a class a member is of, a container) is `MacroSplit`'s even without a base, because `Macro`'s `_basic` writes numbers only and would crash on the first member it cannot pack. `_splittable` asks what its docstring always said: every member a plain number, and no base.
