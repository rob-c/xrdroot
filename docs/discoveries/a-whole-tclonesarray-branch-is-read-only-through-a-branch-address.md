---
title: "A whole TClonesArray branch is read only through a branch address, and ROOT's own files are split"
kind: "discovery"
summary: "TTree::SetBranchAddress(name, clones) corrupts the array it is handed when the branch is a TBranchObject; read a split-0 TClonesArray branch with GetBranch(name).SetAddress(ROOT.AddressOf(arr)) instead, and expect ROOT's own whole-object files to crash too."
tags: [tclonesarray, ttree, setbranchaddress, pyroot, streaming, tparticle]
created: "2026-12-04T20:40:00.000Z"
updated: "2026-12-04T20:40:00.000Z"
---

A tree branch holding a whole `TClonesArray` - `t.Branch("particles", &clones, 256000, 0)`, a
`TBranchObject` of class `TClonesArray` - is not read by `TTree::SetBranchAddress("particles",
clones)` from PyROOT. ROOT writes the branch's object pointer into the address it was given, so
the Python-owned `TClonesArray` is overwritten with a pointer to a new one and every later
`arr.At(i)` segfaults in `TObjArray::At`.

That is not a property of any one file: ROOT 6.40.04's own file, written by its own macro,
crashes the same way 6 times out of 6, while the same content written by xrdroot - byte for
byte the same basket - reads correctly when the branch address is taken properly.

```text
t.Branch("particles", &clones, bufsize, 0)      -> TBranchObject, whole array, no sub-branches
t.SetBranchAddress("particles", clones)         -> ROOT writes a pointer into `clones`: garbage
t.GetBranch("particles").SetAddress(AddressOf(arr)) -> arr holds the entry's objects
t.Branch("particles", &clones)                  -> split: a branch per member, 21 of them for
                                                   a TParticle, and SetBranchAddress works
```

## What to do

- Read a whole `TClonesArray` branch through `t.GetBranch(name).SetAddress(ROOT.AddressOf(arr))`
  and then `t.GetEntry(i)`; read a split one with `t.SetBranchAddress(name, arr)` as usual.
- A check that hands the tree a `TClonesArray` for a split-0 branch and calls `At()` will
  segfault on ROOT's own file as well: measure the writer by what ROOT reads from it with the
  idiom that works, or write the split shape ROOT writes by default.
- xrdroot's `Branch(name, clones)` now writes the split shape - `particles.fMother[2]` with a
  leaf of `fLen` 2 - and the split level 0 writes the whole array, as ROOT's `TTree` does.
