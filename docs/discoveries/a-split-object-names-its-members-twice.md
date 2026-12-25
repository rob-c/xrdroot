---
title: "A split object names its members twice, and a dot branch names them once"
kind: "discovery"
summary: "Skip both of a group's member spellings when expanding `Scan(\"*\")`, and never add a second dot to a branch already named `sdot1.` — `nodot.ref` needs `sdot1.val`, not `sdot1..sdot1.value`."
tags: [ttree, scan, wtree, splitting, members, roottest]
created: "2026-06-11T00:00:00.000Z"
updated: "2026-06-11T00:00:00.000Z"
---

A split object's member is answerable under two names, and `Scan("*")` must skip both: the member's own (`value`) and the branch it is read as (`s2.value`). A branch whose name already ends in a dot gives its members the name with that one dot, so `sdot1.` holds `sdot1.value` and never `sdot1..value`. Both mistakes showed in one table: `roottest/root/treeformula/parse/nodot` printed nine columns where ROOT prints six.

## Why a member has two names

`Group.members` is a mapping from the member's own name to the branch it is read as, and the two agree only for the first object of a class written to a file. Our writer keeps every branch in one flat namespace, so the first `Simple` object writes its member branch bare, `value`, and the second has to be told apart and writes `s2.value`; ROOT, whose sub-branches live under their own mother, spells them all bare. The reader reports what the file holds, so a group's member is `{'value': 'value'}` for the first object and `{'value': 's2.value'}` for the second.

`_split_members` therefore collects the keys *and* the values of every group that is no one's member — a group that another object holds as a member, such as the `P3` inside `evt` of `small-evnt-tree-fullsplit.root`, is skipped as a plain branch, and its members' own branches (`P3.Px`) are where the scan takes those columns from.

```mermaid
graph TD
  A[evt group] --> B["members: {'P3': 'P3'}"]
  C[P3 group] --> D["members: {'Px': 'P3.Px'}"]
  B --> E["'P3' is someone's member: skipped as a branch"]
  E --> F["P3.Px scanned from its own branch"]
  G[s2 group] --> H["members: {'value': 's2.value'}"]
  H --> I["s2 is nobody's member: both spellings skipped"]
```

## The dot branch

`wsplit.Split.build` concatenates: `prefix = name if name.endswith(".") else ""`. A branch `sdot1.` therefore records `sdot1.value`, and `_object_columns` must not pad that name again — it pads with `name if name.endswith(".") else f"{name}."`. ROOT's own rule is in `pyroot/trees/branches.py:79`: `name + self.GetName() if name.endswith(".") else f"{name}.{self.GetName()}"`.

`roottest/root/treeformula/parse/runnodot.C` builds exactly this tree — `s1`, `s2`, `s3`, then `sdot1.`, `sdot2.`, `sdot3.` — and its ref prints `s1.value s2.value s3.value sdot1.val sdot2.val sdot3.val` with the six values `22 33 44 22 33 44`.
