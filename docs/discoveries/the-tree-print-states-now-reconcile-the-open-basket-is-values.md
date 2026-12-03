---
title: "The tree-Print states reconcile - the open basket is values + structure + twin - 2"
kind: "discovery"
summary: "TTree::Print's three states reconcile to one formula set; the \"−87\" was state-mixing, the open-basket part is a 144 constant, and the real remaining error is the twin's +1/char name growth — fix that first."
tags: [ttree, print, totalsize, tree107, three-states, model]
created: "2026-12-01T15:30:34.590Z"
updated: "2026-12-01T16:40:32.206Z"
---
The three-state matrix from the earlier exploration now reconciles to ONE consistent formula set — every oracle number below is measured, and the pieces fit without fudge factors. This supersedes the "+6 fixes the twin" plan and the raw three-state table; the model is implementable once the twin's name-length bug is fixed (see the correction at the end).

## The reconciled formulas (oracle: three.C, scale.C, circ.C; old twin per branch shape)

- **before Write** (the open basket rides inside the streamed record, nothing counted in `fTotBytes`): branch total = `values` (N·itemsize) + the basket's streamed structure + `twin − 2`. Measured: px/10 entries → 40 + 148 + 473 = 661 ✓; scale.C shows the total is exactly linear at 4 bytes per entry (the values are the only per-entry part: a fixed-size branch writes no offset table).
- **after Write** (basket flushed to the file, still the write session): total = `fTotBytes` (the file's) + `twin + 6`. Measured: 106 + 481 = 587 ✓ for the same branch. A single flushed 1000×int basket counts `objlen + keylen = 4065` in `fTotBytes` (65 over its 4000 bytes of values; measured twice, write session and read back agree).
- **read back** (file closed and reopened): total = `fTotBytes` + `twin − 2`. Measured: 106 + 473 = 579 ✓.

The ±6/−2 differences are real states of ROOT's buffer (class-reference effects), not constants to smooth: the basket structure and the twin are the stable pieces, and the state supplies ±6 or −2.

## Where xrdroot stands — the seam is now exact

The write facade's `_backing()` builds a **memory snapshot** of the tree and reads it back as stats — so a before-Write `Print` reports the **after-Write state**: our 10-float branch prints `tot=106, obj=471, total=577` where ROOT prints `tot=0, obj=661, total=661` (and after Write ROOT's is 587 — ours is 577, also −10 short). `core.py:_layout` knows the state (`self._written`) and `from_store` takes it — the fix is: before Write, take the live columns' flushed-basket count and `fTotBytes` (flushed only), and add the open-basket formula above to the streamed part. The "Baskets : N" column comes from the same live count (ours prints 0 for tree107's 31-flushed branches because the snapshot's `basket_seek` is empty and `written` is False).

```text
state            fTotBytes part            streamed part
before Write     flushed baskets only      values + basket structure + twin − 2  (basket inside)
after Write      file's records            twin + 6
read back        file's records            twin − 2
```

## Iteration-13 correction: the "−87" was state-mixing; the basket part is name-independent; the twin grows too fast with names

The "write-time per-basket accounting" that looked 87 bytes heavier than the read-back record **never existed**: it came from subtracting the read-back `obj` from a before-Write `total`, two different states. Before Write a branch with nothing flushed has `tot = 0` and its whole `total` is the streamed object with the open basket inside (measured on the oracle: 1000×int `n` in tree `t` → 4615 total, `tot = 0`).

Three name shapes (branch/tree `n/t`, `ntrack/t3`, 26-char/`t`) at 1000 entries give, after subtracting our `sizes.py` twin and the 4000 bytes of values, an open-basket part of **144/141/118** — apparently name-dependent. But assuming the basket part is a **144 constant** makes the ORACLE's twin 471/488/549 against OUR 471/491/575: our twin is exact at short names and grows **about +1 per character too steep** (the `renamed` adjustment over-counts; +3 at 7 chars, +26 at 27). So the next pass is: fix the twin's name-length growth first (compare a written branch record name by name against the oracle's), then take the basket part as the constant, and only then re-fit the before-Write formula. Until the twin is right, no before-Write model can be verified — residuals of 3–26 bytes will mask or fake the ±6/−2 state effects.
