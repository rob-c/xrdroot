---
title: "TBranch's streamed length depends on the write state - no one constant fixes it"
kind: "discovery"
summary: "The streamed-TBranch length has THREE states (read-back −2, after-Write +6, before-Write ~+186 scaling with the open basket) — a blanket +6 fix breaks the circular and read-back tests, as seven failures showed."
tags: [ttree, print, totalsize, tree107, twins, states]
created: "2026-12-01T13:40:59.286Z"
updated: "2026-12-01T13:40:59.286Z"
---
The plan from the last pass at tree107 — "the sizes.py twin is 6 bytes short" — is WRONG as a blanket fix, and an hour was spent landing it before the circular-tree tests falsified it. The streamed-`TBranch` length that `TBranch::GetTotalSize` counts depends on WHICH STATE the branch is in when ROOT streams it, and there are three.

## The three states (measured on the oracle, same three branches)

`three.C` probe: px/F, n/I (counter), a[n]/I, 10 entries, printed **before Write**, **after Write**, and **read back** — `obj = GetTotalSize() − GetTotBytes()`:

| branch | before Write | after Write | read back | old twin |
|---|---|---|---|---|
| px (plain F) | 661 (tot=0) | 481 | 473 | 475 |
| n (counter I) | 655 | 477 | 469 | 471 |
| a (a[n]/I) | 807 | 545 | 537 | 539 |

Relative to the old twin: **read-back −2, after-Write +6, before-Write ≈ +186 and growing with the open basket's data** (the in-memory basket rides inside the streamed record). The +6 fit that looked exact across five shapes was fitting only the after-Write state; the circular-tree tests (oracle-verified, e.g. tree114's 76529) and the read-back reference-file test both use other states, and a blanket +6 breaks them (checked: 7 circular failures, then 1 read-back failure, then reverted).

## What to do

`Print` must first know its state — read-back, write-session-with-written-tree, or write-session-before-Write (tree107 prints BEFORE `Write()`, so the whole in-memory-basket arithmetic is in the target) — and then apply the state's own correction. The remaining pieces of the tree107 deficit: the "Baskets : N" column (ours prints 0 where ROOT prints the flushed count; the write facade's `from_store` stats see no baskets for a tree not yet written), the header's streamed-`TTree` (+34 in dec2), and the before-Write basket arithmetic above. Nothing of this landed; the tree is clean at commit `1c921775`.

```text
              state when ROOT streams the branch
read back ── after Write ── before Write (circular, tree107)
   −2           +6            ≈ +186 and scales with the open basket
```
