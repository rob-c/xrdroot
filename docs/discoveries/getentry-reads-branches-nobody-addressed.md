---
title: "TTree::GetEntry reads every branch, so 01/test3's four errors come from a branch nobody addressed"
kind: "discovery"
summary: "ROOT reads all of a tree's branches on GetEntry and refuses a vector<ClassA*> record holding ClassB; our reader reads only addressed branches, which is why 01/test3's four error lines are missing."
tags: [roottest, tree, datamodelevolution, readclass, polymorphism]
created: "2026-12-24T22:37:52.030Z"
updated: "2026-12-24T22:37:52.030Z"
---
`roottest/root/io/datamodelevolution/01/test3` differs from its reference by exactly four lines: two `Error in <TBufferFile::ReadClass>: The on-file class is "ClassB" which is not compatible with the requested class: "ClassA"` and two `Error in <TBufferFile::ReadObject>: got object of wrong class! requested ClassA but got ClassB`. They are genuine ROOT 6.40.04 output — reproduced by building the V1 and V2 dictionaries with the oracle's `rootcling` and running `test1.cxx+` then `test3.cxx+` — but they have nothing to do with the three branches `test3` actually addresses.

## What happens

`TBranch::GetEntry(0)` on each of the file's branches in turn shows the pair comes from `TestVectorAS`, the `vector<ClassA*>` branch: its baskets hold `ClassB` records, and `TTree::GetEntry` reads every branch in the tree, not only the ones with an address, so a read of `TestAIns`, `TestD` or `TestDNS` still parses `TestVectorAS`. With only the V2 dictionary loaded there is no in-memory `ClassA`, so the record's `ClassB` (V2, which inherits `ClassA2`) is unrelated to the emulated `ClassA` the branch's element type asks for, and ROOT refuses it as a wrong class — once per record in the basket, hence two pairs.

```text
testv1.root  TestTree
  TestAIns   ClassAIns         <- addressed by test3, reads cleanly
  TestD      ClassD            <- addressed by test3, reads cleanly
  TestDNS    ClassD            <- addressed by test3, reads cleanly
  ...
  TestVectorAS  vector<ClassA*> <- NOT addressed, read anyway by GetEntry,
                                   its records are ClassB, so ROOT prints
                                   ReadClass + ReadObject twice
```

## What to do

We do not reproduce this because our reader reads the branches an address was set for and treats the file's own class as authoritative, so there is no in-memory class graph to disagree with. Reading every branch, and refusing a record whose class is unrelated to the requested one, would be the faithful change; it is not worth it for these two rows on its own, and it would have to come with ROOT's `CheckByteCount` noise that the same wide read produces. Reproduce a claim about this file with `rootcling -f Dict.cxx -s lib.so -I. Model.h ModelLinkDef.h` plus `/usr/bin/clang++ -std=c++20 -stdlib=libc++ -shared -fPIC` linked against `-lCore` only, since ROOT's own `-lto_library` flag fails on a conda clang.
