---
title: "kBranchObject on a non-TObject whole branch crashes ROOT's reader"
kind: "gotcha"
summary: "A whole branch of a non-TObject class must carry kBranchAny (0x20000), never the default kBranchObject (0x1000) — ROOT's own reader casts the object to TObject* for the pointer map and segfaults."
tags: [root, branch, bits, kbranchobject, writer, segfault, round-207]
created: "2026-12-04T12:59:00.958Z"
updated: "2026-12-04T12:59:00.958Z"
---
A whole-object branch's `fBits` decide how ROOT's reader treats the object at
the address: `kBranchObject` (0x1000) makes `TBranchElement::ReadLeavesMember`
cast the object to a `TObject*` for the buffer's pointer map, and that cast is
a segfault in ROOT's own reader when the class is not a `TObject`. The
non-TObject branch carries `kBranchAny` (0x20000) instead — measured on the
6.40 oracle, whose own unsplit `pair<int,double>` branch has exactly
`fBits=0x03020000` (heap bits + `kBranchAny`).

```mermaid
flowchart TD
    W["DeclaredWhole.build - a whole branch"] --> F{"flags from its maker?"}
    F -->|"None (the old default)"| OLD["WHOLE_BITS 0x101000:<br/>kIsFolder + kBranchObject"]
    F -->|"catalogue.tobject(class)?"| ASK{"derives from TObject?"}
    ASK -->|yes| OBJ["kBranchObject 0x1000:<br/>MapObject casts to TObject* - safe"]
    ASK -->|no| ANY["kBranchAny 0x20000:<br/>MapObject by class - ROOT's own answer"]
    OLD --> CRASH["ROOT's reader casts a pair or a<br/>macro's class to TObject*:<br/>segfault in TBufferIO::MapObject"]
```

## What bit it

`wbranch.Branch.bits` falls back to `WHOLE_BITS = 0x101000` — `kIsFolder` +
`kBranchObject` — for any whole-object branch whose maker passed no `flags`.
That is right for a class that derives from `TObject` (an unsplit `TH1F`) and
fatal for everything else: the kit's first whole `std::pair` branch (Round
207's `PairWhole`) segfaulted the oracle at `TBufferIO::MapObject` while every
byte the dumps could show — branch fields, leaf fields, streamer info, basket
payload — matched ROOT's own file. The one visible difference was
`fBits=0x03001000` vs `0x03020000`.

## The law

`wsplit._flags` already answers it the right way for split branches:
`ELEMENT_BITS | (BRANCH_OBJECT if catalogue.tobject(owner) else BRANCH_ANY)`.
`DeclaredWhole` now carries a `flags` field for its maker to fill, and
`PairWhole` passes `BRANCH_ANY`; a whole branch of a macro's class keeps the
old default until the oracle measures that case too (`W0-317`).

## How to find such a difference next time

When ROOT crashes reading a file whose every dumped record matches its own,
diff the branch record's `fBits` — `TBranchElement::Dump()` prints it, and it
is not part of any stdout a `.ref` comparison would show.
