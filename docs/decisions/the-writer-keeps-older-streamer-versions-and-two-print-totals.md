---
title: "The writer keeps older streamer versions, and two Print totals ride on it"
kind: "decision"
summary: "tree122/tree500's Print totals are off by 45/6 bytes because the writer streams TTree 19 and TBranch 12 where ROOT 6.40 writes 20 and 13 (plus TIOFeatures and newer base versions). Measured; the writer keeps its versions by decision."
tags: [tree122, tree500, streamer-versions, record-bytes, print]
created: "2026-12-02T22:04:45.226Z"
updated: "2026-12-02T22:04:45.226Z"
---
Two tutorials' Print totals differ by a handful of bytes (tree122_vector3.C: ours 243122,
ROOT's 243106; tree500_cernbuild.C the same shape) while every branch column in both is
exact. The difference is in the written TTree record itself, and measuring it down to the
bytes shows it is **our writer's older streamer versions**, not arithmetic: ROOT 6.40 writes
TTree at version 20 and TBranch at 13; we write 19 and 12, and inside those records ROOT's
class descriptions carry newer base versions too (a `TBranchElement`'s base at 3 where ours
says 2) plus a `TIOFeatures` record we never write. So the records differ in shape at
several places at once, and the total lands 45 bytes the wrong side for one tree and 6 the
other side for another.

## What was measured

```text
tree                                      ROOT record   ours   version
vector3.root (4 branches, 3 baskets)        2465        2510    20 / 19
one.root     (1 vector branch)               829         823    20 / 19
two.root     (vector + float branch)        1326        1309    20 / 19
```

Driving a byte diff over the small pair shows the divergence is structural: the version
word, a base class's version (3 against 2), the missing `TIOFeatures` record, and - once
those are past - the branch records shifted by their own version words. Every *parsed*
field of the tree and of its branch is identical in both files (tot_bytes 7861, zip 875,
one basket, entry_offset_len 1000, split 99, compress 101).

## The decision, and why

The writer keeps its own versions. Writing ROOT's would mean raising `TREE_VERSION` and
`BRANCH_VERSION` and every base version those records embed, which touches every record the
kit writes and every test that pins one, and it would not change what any file *contains* -
`xrdroot diff` and ROOT's own reader both read either version, which is why these two
tutorials are DIFF on a printed total rather than wrong on disk. The kit already carries
ROOT's versions where they are needed: `wmeasure.ROOT_VERSIONS` and `Measuring.features()`
stream at ROOT's versions when a *measurement* is being taken, and the reader handles both
(``if version >= 20: buf.skip_record()``, ``if version >= 13: buf.skip_record()``).

Recorded so the next investigator does not re-derive it: the remaining difference in these
two tutorials is the writer's version, measured, and not a defect in the accounting.

## Superseded

This decision was reversed in round 212: the writer streams ROOT 6.40's versions now
(`TREE_VERSION` 20, `BRANCH_VERSION` 13, `TAttMarker` 3, and ROOT's streamer-record shapes),
because `io/tree/tree202_benchmarks.C` prints the file size it wrote and only ROOT's own
bytes make those numbers agree. See
[the writer streams ROOT 6.40's TTree and TBranch versions](the-writer-streams-root-6-40-s-tree-and-branch-versions.md).
