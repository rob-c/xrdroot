---
title: "A split object's members are branches of the tree, so list only the top of it"
kind: "gotcha"
summary: "A split object's members are branches of the tree too; listing every `TTree.keys()` entry draws each column twice. Filter by `_nested`, and use `record.whole` (not `classname`) to tell an object from its members."
tags: [explorer, tree, groups, branches, files-column]
created: "2026-12-03T15:05:02.240Z"
updated: "2026-12-03T15:05:02.240Z"
---
When a ROOT file splits an object into members, every member is also a branch of the tree, so a listing built from `TTree.keys()` draws each column twice — once beside the object and once under it. List only what is not a member of a split object, and let the object's row open into its members.

## The rule

`Explorer._branches` (in `src/xrdroot/gui/bench/explorer.py`) filters a tree's keys by `Explorer._nested`, which is the union of `tree.branches[name].members.values()` over `tree.groups()`. A member is then reachable only by opening the object, which is the shape `TBrowser` draws, and `Explorer.find` still reaches it because the walk goes through `children`, which answers `_members` for a branch.

```mermaid
graph LR
  T["TTree.keys()"] --> G["groups(): evt, P3"]
  G --> M["members of evt: 39 labels<br/>members of P3: P3.Px/Py/Pz"]
  T --> F{"name in members?"}
  F -->|yes| U["under the object that holds it"]
  F -->|no| TOP["a row at the top of the tree"]
```

## What else it costs

- A member key is the branch label (`f.root:tree/P3.Py`), not a path under the object, so `f.root:tree/evt/...` would not resolve: `_folder_of` in `src/xrdroot/gui/qtbench/branches.py` finds the row a member came out of by asking each open row what it holds, not by reading a prefix.
- `tests/data/small-evnt-tree-fullsplit.root` is the file to try it on: `evt` (39 members) holds `P3` (3), and `TTree.keys()` has 45 entries, 44 of them behind `evt`.
- A member's record carries the object's `classname`, so "is this branch an object" must be answered by `record.whole`, not by `classname` — otherwise every member of `evt` is reported as a whole `Event`.
