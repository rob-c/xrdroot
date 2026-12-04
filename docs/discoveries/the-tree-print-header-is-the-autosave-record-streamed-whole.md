---
title: "The tree-Print header is the AutoSave record, streamed whole"
kind: "discovery"
summary: "The before-Write Print header's missing X is not arithmetic: the whole tree record AutoSave writes mid-fill is now streamed byte-exact (live.py), replacing every fitted constant. tree107 PASSes."
tags: [tree-print, tstreamer, autosave, live-record, tree107]
created: "2026-12-01T18:45:33.216Z"
updated: "2026-12-01T18:45:33.216Z"
---
The last unknown in `TTree::Print`'s before-Write arithmetic — the header's duplicate-class savings, modelled with fitted constants since iteration 14 — is not a formula at all: the header's tree-own part IS the length of the tree record `TTree::AutoSave` writes mid-fill, streamed whole. `src/xrdroot/pyroot/trees/live.py` streams it byte for byte (verified IDENTICAL against the oracle's own AutoSave records), so every constant the old model fitted (+37, −65 per counted duplicate, 287+name+title) is now the stream's own mechanics. tree107_tree.C PASSes.

## What the old model could not see

All oracle-measured, each verified byte-exact or length-exact against a probe:

- A counted leaf's counter rides **at the `fLeafCount` pointer** as a full item (`[count][class ref][record]`) in a branch's own column, and as a 4-byte object reference in the tree's record. The leaves `TObjArray` holds one slot — the leaf — not `[leaf][counter]`.
- A leaf that counts another branch's carries `isrange=1` and its maximum (`TLeafI::FillBasket` tracks `fValue[0] > fMaximum`), and a `TLeafD`'s limits are two **doubles** — twice the integer pair every other leaf writes.
- The live leaf's title is the leaf list less the type (`slot.title.split("/")[0]`).
- The live **basket key** is the on-file shape: version 1004 (8-byte seeks), `objlen = bufsize − keylen`, `keylen = 63 + len(branch) + len(tree)`, datime `0x9c421000` (constant across sessions). The buffer itself begins with the header-only copy of the key — whose own keylen field is the constant **29**, `nevsize` the branch's entry-offset-len, the rest zero — then the values. `fLast` counts key+values, **not** the offset table.
- The `fBaskets` objarray holds one slot per basket **ever made** (`flushed+1`); the last slot is the open basket, or — when a fill ends exactly on a flush boundary — one more null.

## How to work on it

The probes are `TTree::AutoSave` mid-fill, whose record survives in the file (asv/asv4/exact.C under `~/.cache/xrdroot-runs/probes-i19/`). Byte-diff by streaming with `origin = keylen` so object and class references match the reader's buffer coordinates (`ref = position + MAP_OFFSET`); verify columns with `live_column` (the `GetTotalSize` scratch) against `Print`'s own numbers. `TBranch::Streamer`'s write side is `WriteClassBuffer`, so the shape comes from `TBranch.h`'s member comments, not the hand-written reading path.

## Where it lives

```mermaid
flowchart LR
    A[store slots + flush emulation] --> B[memory.py: LiveBranch descriptions]
    B --> C[live_column: GetTotalSize scratch]
    B --> D[live_record: the AutoSave record]
    C --> E[Print branch columns]
    D --> F[Print header Total]
    G[oracle AutoSave probes] -.byte-diff.-> D
```
