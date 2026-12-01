---
title: "Before-Write tree-Print spec - the twin is two-dimensional and a deterministic probe pins it"
kind: "discovery"
summary: "The 25-byte contradiction is dissolved: flush rule corrected, fTotBytes verified with gap 0, and the twin is two-dimensional (wb and maxbaskets) - a deterministic probe (live2.C) pins the rebuild of sizes.py's twin."
tags: [ttree, print, tree107, autoflush, baskets, ftotbytes, gettotalsize]
created: "2026-12-01T16:56:46.748Z"
updated: "2026-12-01T17:14:50.203Z"
---
This supersedes the "open question" in the previous version of this spec. The 25-byte contradiction is dissolved, the flush rule is corrected, and the remaining work is now a rebuild of `sizes.py`'s twin from real streamer semantics — with a deterministic oracle probe that pins every state at once.

## Corrections to the previous spec

- **The flush rule's buffer holds values only.** The in-memory basket key is `K = 44 + len(branch) + len(tree)` (34-byte key header + `TBasket` + name + title strings), the buffer grows by the entry's *values* (the offset table is NOT in the buffer), and the branch flushes *after* an entry when `K + Σvalues + 8·nevb + this_entry_values ≥ 32000`. The previous version had offsets in the buffer, which fits tree107's stat by coincidence of its data and is falsified by the flushvar probe (uniform 100-int entries): the corrected rule gives the oracle's 78/78/44-open, the old rule gives 77/77.
- **`fTotBytes` at before-Write is exactly Σ over flushed baskets of `values + (8 + 4·entries if variable else 0) + keylen`, with `keylen = 63 + bl + tl`** — verified with a gap of 0 on deterministic data (`live2.C`: nt = (i·37)%500; oracle prints tot 996664 before, 1004541 after; both reproduced by the formula, after = before + the last basket's 7877). The open basket is NOT in fTotBytes. The earlier −87 and the 25-byte contradictions were state-mixing and arithmetic slips.
- **`maxbaskets = max(10, wb + 1)` at every flush** (oracle prints: ntrack wb=0 → maxb=10; stat wb=32 → maxb=33; after Write wb=33 → maxb=34). The basket arrays in the record have `maxbaskets` slots (`basket_entry` one more on read), so the twin depends on BOTH `wb` and `maxbaskets` — a two-dimensional state, which is why single-constant offsets (+6/−2) fitted the one-basket probes but failed for stat.

## What `GetTotalSize` actually is

`TBranch::GetTotalSize` streams the branch into a scratch `TBufferFile` **at call time** and answers `fTotBytes + b.Length()`. The scratch contains the branch record, the basket arrays at `maxbaskets` slots, and the branch's `fBaskets` object array — whose entries are streamed with their **whole buffer inline** while the basket is open (`TBasket::Streamer` writes `fLast` bytes when the basket has one). So the before-Write scratch carries the open basket's values; the after-Write one does not (Write flushes it); the read-back one re-reads it from the record.

The measured structure term of the before-Write formula IS the open basket's inline metadata + key, not a separate quantity: its scaling laws (all oracle-fitted exactly): `128 + 1·(bl−1) + 2·(counter−1) + 2·(tlen−1) + 4·open_entries` for a variable branch, `140 + 2·bl + 2·tl` for a fixed one (no counter, no offsets).

## The two calibration laws (iteration 16, verified exactly on every pin)

With `ours(wb)` = `sizes.py streamed()` at `baskets = wb` (the writer's `_branch` already sizes the arrays at `max(10, wb+1)` slots, so the slot count was never the problem):

- **read scratch = ours(wb) − (4·wb − 2)** — exact at wb=1 twice (px/F 475→473, ntrack 491→489), wb=3 (fv 547→537) and wb=33 (stat 1179→1049).
- **after-Write scratch = read scratch + (4·wb + 4)** — exact at wb=1 (473→481), wb=3 (537→553), wb=33 (1049→1185).

`TBasket::Streamer`'s write side (from source) settles what rides inside the scratch: `[key (= K = 44+bl+tl)][version i16][fBufferSize, fNevBufSize, fNevBuf, fLast: four i32][flag i8][if offsets: WriteArray = count i32 + 4·nevb][if buffer: fLast bytes]`. So the before-Write scratch carries the open basket as `K + 2 + 16 + 1 + (4 + 4·nevb) + (K + values)`; the after-Write and read-back ones carry no buffer. What `fBaskets` holds in each state (empty, stub, full) is the one piece left to settle by streaming against the pins, not by more hand decomposition — the structure/twin split has one degree of freedom that hand-fitting keeps reshuffling.

**Method rule from four iterations of this**: no more hand-decomposing scratch values into structure + twin — the decomposition has repeatedly absorbed ±20-byte errors into whichever side I last assumed. Build the scratch as one real stream and pin it on live2's three values (9115/1185/1049) plus the single-basket states (477/481/473 px).

## The pinning probe

`live2.C` (in /tmp/t107 during the session; deterministic, no random) prints, for a two-branch t3 with 1000 entries where stat flushes to 31 baskets:

```text
before: total=1005779 tot=996664 wb=32 maxb=33   (stat)   ntrack: total=4647 tot=0 wb=0 maxb=10
after:  total=1005726 tot=1004541                 (stat)
read:   total=1005590 tot=1004541 wb=33 maxb=34   (stat)   ntrack: total=4560 tot=4071
```

ntrack's 4647 and both tot series are reproduced exactly by the formulas above; the three stat scratch lengths (before 9115 = open values 7780 + structure + twin; after 1185; read 1049) are the target the rebuilt twin must hit. Our `sizes.py streamed()` at `baskets=32/33/34` gives 1155/1175/1195 — the single-basket fits it was calibrated on do not extrapolate, because the real record's arrays scale with `maxbaskets` and the +6/−2 state offsets scale with the basket count too (after−read here is 136, not 8).

## What to build next

Rebuild `sizes.py`'s twin as a real stream of the branch record: arrays at `max(10, wb+1)` slots (`bytes` i32 each, `entry` and `seek` i64 each), the `fBaskets` array with the open basket streamed as ROOT streams it (TKey + version + four i32 + flag + `fLast` bytes + the offset table), and the class-reference states of the scratch buffer. Pin it on live2's three scratches and the single-basket probes, then implement the before-Write `Print` at `core.py:_layout` with: `Total = Σflushed + open_values + structure + twin`, `Baskets` = flushed count, `File Size =` the Σ of flushed-basket objlens (the harness masks the digits), `One basket in memory` only when nothing is flushed. The header line (tree key Nbytes + Σ fTotBytes + streamed-TTree) is still unverified.
