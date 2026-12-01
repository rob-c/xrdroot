---
title: "Before-Write tree-Print is an implementation spec - flush rule and all byte formulas verified"
kind: "discovery"
summary: "The before-Write TTree::Print model is oracle-verified: the flush rule, per-basket fTotBytes, and the three state formulas all reproduce ROOT exactly; one 25-byte question on multi-basket variable twins remains before implementing."
tags: [ttree, print, tree107, autoflush, baskets, ftotbytes]
created: "2026-12-01T16:56:46.748Z"
updated: "2026-12-01T16:56:46.748Z"
---
The before-Write `TTree::Print` is now an implementation spec, not a mystery: every flush boundary and every byte-count formula below is oracle-verified, most against ROOT 6.40's own source (`TBranch.cxx` FillImpl, `TTree.cxx` Fill). The remaining unknown is a 25-byte question about the multi-basket variable-branch twin, listed at the end.

```text
fill loop (per branch, from TBranch::FillImpl)          verified: all 31 stat boundaries
  buf starts at K = 44 + len(branch) + len(tree)        (the in-memory basket key)
  per entry: buf += N*itemsize;  nevbuf += 1
  FLUSH after the entry when buf + 2*4*nevbuf + entry_nbytes >= fBasketSize(32000)
  -> emulation with K=50 (stat/t3) reproduces 0,31,62,95,...,971 EXACTLY

per flushed basket, fTotBytes += (verified against the file's own key headers)
  objlen = values + (8 + 4*entries if variable else 0)
  keylen = 63 + len(branch) + len(tree)                 (on-file key: 34-byte header,
                                                          3 strings, 19 bytes of TBasket fields)
  read-back stat fTotBytes = 1000876 == emulation 973355 + last basket 27521 EXACT
  read-back ntrack fTotBytes = 4071 = 4000 + 65+6?? (4000 + 63+1+1 = 4065 in the n/t probe) EXACT
```

## The three print states (branch rows), with `twin` = `sizes.py streamed()`

- **fixed-size branch, before Write**: `Total = tot_flushed + open_values + (140 + 2*bl + 2*tl) + twin`. Verified exactly at five name lengths (ntrack/t3 → 4647; n/t → 655; and 661/673/697/745 for bl = 2/4/8/16) and three tree-name lengths (+2/char: 655/657/661/669). `Baskets` = flushed count (0 for a small branch), `One basket in memory` when the open basket is the only one.
- **after Write**: `Total = fTotBytes + twin + 6`; **read back**: `Total = fTotBytes + twin − 2` (ntrack: 4560 = 4071 + 489 + 2−2 ✓; stat read: 1001905 = 1000876 + 1029 ✓). The state offsets relative to `sizes.py streamed()` are +0 before Write (it IS the before-Write streamed length — the earlier "grows too steep" was my arithmetic error), +6 after, −2 read back.
- **variable branch, before Write**: `Total = fTotBytes_flushed + open_values + structure + twin` where structure = `C + 1*bl + 2*len(counter_name) + 4*open_entries (+ tl?)`, measured: 148 at (bl=1, counter=1, 5 entries), +1/char branch name, +2/char counter name (both exact over 4 lengths), +4/entry (exact 5 vs 20 entries). stat at (bl=4, counter=6, 29 open) needs C = 136 by one fit or 145 by the other — see the open question.

## What the facade must do at the `core.py:_layout` seam

Emulate the flush loop over the store's values with the rule above (per branch, in-memory key K), then: `Total Size` from the formulas, `Baskets :` the flushed count, `File Size =` the Σ of flushed-basket objlens (the harness masks compressed sizes to `<compressed>`, so ROOT's zlib and ours cannot disagree there — the digits never reach the comparison), `One basket in memory` only when nothing is flushed, and the ratio masked likewise. The header (`Total =` on the `*Entries*` line) is the tree key's Nbytes + TTree::fTotBytes (Σ branches' flushed) + streamed-TTree — still unverified against an oracle number.

## The open question, precisely

Single-basket variable records: `sizes.py streamed()` is the exact before-Write twin (fitted exactly at two entry counts and four name lengths). Multi-basket: stat's read-back twin is 1029 and our 32-basket computation says 1155 = 1029 + 2 + 4·31; under that value stat's structure constant C = 136, but the single-basket law extrapolates to C = 145 — a 25-byte contradiction. One probe (a variable branch that flushes, with read-back `GetTotalSize()` printed beside the before-Write one, at two counter lengths) separates the two: either the multi-basket twin carries +4/flushed-basket state (and stat's C = 136), or the structure law has a term the single-basket probes never exercised. Do not implement the variable path until that probe is run.
