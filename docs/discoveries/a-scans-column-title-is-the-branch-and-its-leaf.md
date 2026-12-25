---
title: "A Scan column's title is the branch and its leaf"
kind: "discovery"
summary: "Print a Scan column as `<branch>.<leaf>` even when the two agree, and a split object's member as the file spells it — `i_simple` needs `value.val`, `runbadmix` needs `values.va`."
tags: [ttree, scan, roottest, leaves, pyroot]
created: "2026-12-25T05:03:13.213Z"
updated: "2026-12-25T05:03:13.213Z"
---
`TTree::Scan("*")` prints every column as `<branch>.<leaf>`, even where the branch and its leaf are spelled the same — `runsimple`'s `Branch("value", &value)` is scanned as `value.val` — and a split object's member is printed as the file spells it, never qualified twice. Getting this wrong is a one-line DIFF in five roottest files.

The rule comes from ROOT's `TTreePlayer::Scan`: the header of each column is the `TBranch`'s name followed by its `TLeaf`'s (`fName.name`), and a `TLeafElement` — the leaf a split object's member has — already carries the member's own spelling, so it is printed once. Two refs pin it: `roottest/root/tree/branches/i_simple.ref` has `*    Row   * Instance *       vec * value.val *` for a tree of `std::vector<int> vec` and `Int_t value`, and `fastcloning/runbadmix.ref` has `*    Row   * values.va *` for a branch `values` whose leaf is `values`.

```mermaid
graph TD
  A[TTree::Scan] --> B{varexp is '*'}
  B -->|yes| C[_scan_pairs]
  B -->|no| D[the caller's own text]
  C --> E[branch name + leaf name]
  C --> F[TLeafElement: the member's spelling once]
  E --> G[scan.scan titles=]
  F --> G
  D --> G
  G --> H[_layout header]
```

## Where the title lives

The title belongs to the *printing*, not to the evaluation: `_scan_pairs` is the one place that decides both the expression that is compiled and the title that is printed, so the two can never disagree, and `xrdroot.scan.scan` grew a `titles=` argument that `_layout` uses for its header only. Evaluating `value` while printing `value.value` is exactly what ROOT does.

## What to check before touching this again

1. `roottest/root/tree/branches/i_simple.ref`, `roottest/root/tree/fastcloning/runbadmix.ref` and `roottest/root/tree/cloning/references/index.ref` between them cover a plain leaf, a named-leaf branch and a split object's members.
2. A branch read from a file whose branches are literally `event.run` already spells its member — prefixing again gave `event..event.run`.
3. `TTree::Scan`'s `"*"` reads the *backing*, not the source, so a chain and a tree of one file are titled from what `_backing()` reports.
