---
title: "A branch a split object's member is offers the members its records hold"
kind: "instruction"
summary: "A split class-member branch offers its records' members to a draw, the dimensions left off the name"
tags: [draw, learn, split-branches, fixed-arrays, tclonesarray, whole-branch]
created: "2026-12-06T00:37:26.989Z"
updated: "2026-12-06T00:37:26.989Z"
---
A branch a split object's class member is - one record a member by value, or the
row of records a fixed array of classes holds - offers what its records hold to a
draw expression, exactly as a whole branch does. Without that, a draw like
`Tree2.Draw("r.p.nt")` over a split-2 clones array refuses with a full sentence and
a PASS is lost.

## The shape measured on the oracle

`roottest/root/tree/array/objArrayTest` writes a `TClonesArray` of `Reconstruction`
objects that each hold `Particle p[2]`, at split level 2. The oracle's own file:

```text
Main (kBranchAny)
  r (fType 3, the clones; leaf r_ counts them)
    r.fUniqueID, r.fBits
    r.p[2] (fType 31, kBranchAny, leaf r.p typed Particle)   <- childless
    r.np
```

The branch `r.p[2]` is childless, named with its dimensions, one leaf typed the
class - the same shape `TStreamerElement::CannotSplit` gives a fixed array of
classes anywhere (round 211's W0-319). Each entry's value is a *list of records*
(one `Particle` record per element, a row per clones object).

## The learn walks the records, and the name leaves the dimensions off

The draw's learn-walk (`xrdroot/formula/objects.py`) samples only whole-object
branches. Two changes make a record-holding split column a first-class citizen:

- `_whole` accepts a childless branch whose typename is `"list"` as well as `"dict"`.
- `_learn` descends collections one at a time, however many were crossed to reach
  the records (the clones' Each-of-arrays makes *two* list levels), marking the
  crossing so the records' member is also a name of its own, as `fTracks.fPx` is.

The name offered is the member with the branch's dimensions *left off* - `r.p.nt`,
not `r.p[2].nt` - because that is how the tree itself resolves `r.p` to the branch
`r.p[2]`; the dimensions belong to the branch's own name, and in an expression
brackets index instead. The read needs no new machinery: `_take` already walks a
list of records per entry, so `Whole.read` crosses the collection on the way in.

```text
draw "r.p.nt" -> resolve "r.p" --bare--> branch "r.p[2]" (childless, list of records)
             -> learn: records' member "nt" offered as "r.p.nt" + bare "nt"
             -> read: branch values (rows of records) walked by _take
             -> one value per element of every clones object: mean 2.0, 120 entries
```
