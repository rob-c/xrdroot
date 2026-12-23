---
title: "A branch's fill address outlives its scope by C++ stack reuse"
kind: "discovery"
summary: "A re-Branch must rebind the fill address: ROOT's stack reuse makes a dead address read the new locals, but our heap cells keep the old value forever."
tags: [ttree, branch, fill-address, stack-reuse, tmva, oracle-parity]
created: "2026-12-23T22:33:01.870Z"
updated: "2026-12-23T22:33:01.870Z"
---
A branch's fill address outlives its macro's scope in ROOT, because the stack storage a called function's locals take is what the next call's locals take: `Branch(name, &x)` from two successive calls of a helper ends up reading the SECOND call's `x` in the first branch too. Our fill addresses are heap objects that die with their scope, so a second `Branch` of the same name must rebind the existing branch's slot to the new address, and the store's fill fast path — which binds each slot's address once — must be rearmed by the rebinding. TMVACrossValidationApplication's helper fills its tree from two scopes; without the rebind every entry of the second thousand read the first scope's dead cell, one value over and over, and the application's histograms came out as one classifier's answer for every event.

```mermaid
flowchart LR
    A["Branch(name, &x1) in call 1<br/>fills 1000 entries"] --> B["ResetBranchAddresses"]
    B --> C["Branch(name, &x2) in call 2"]
    C -->|stack reuse: x2 sits where x1 sat| D["ROOT: both branches read x2<br/>— the reads are right"]
    C -->|heap cells: x2 is a new object| E["ours without the rebind:<br/>the fill keeps reading dead x1"]
    E --> F["rebind the slot and rearm<br/>the fill's cached bindings"]
```

## How it shows up

- The symptom is not a crash: `GetEntry` returns the right byte count and the bound cells simply never change past the boundary — the values of the entry before, forever.
- The store's column holds the stale value too, so a file written afterwards carries it; the reader, the batch and the buffers are all innocent.
- `TTree::Branch(name, address, leaflist)` in ROOT 6.40 makes a second branch beside the first without a word (TTree.cxx:2017 — no existing-name check), and a read finds the first by name; the C++ stack reuse is what makes the first branch read the new address, which no Python object model reproduces by accident.

## What to do

- Rebind on the re-Branch: when `Branch` hands back the branch already there, give it the new address the way `SetBranchAddress` does (`tree.py`), and clear the store's `_plain` cache so the fill's fast path reads the new address (`_rebind` in `reading.py`).
- Pin it with a test that fills from two different cells under one name and reads all entries back — the values must be each cell's own, in order.
