---
title: "AutoSave gives the before-Write tree record on file - and localises the header's last bytes"
kind: "discovery"
summary: "TTree::AutoSave mid-fill writes the before-Write tree record with open baskets inline - a ground-truth file at last; a byte-diff localises the live streamer's last 17-per-branch to three exact pieces."
tags: [ttree, print, header, autosave, tree107, tree123, gettotalsize]
created: "2026-12-01T17:56:39.977Z"
updated: "2026-12-01T17:56:39.977Z"
---
`TTree::AutoSave()` called mid-fill writes the tree record with every open basket riding INLINE in its branch — a **ground-truth before-Write tree record on file**, parseable and byte-comparable. This ends the dead end that no such record ever exists: `asv.root` (the probe of iteration 18) holds the exact bytes ROOT's `Print` header adds, because `TTree::Print`'s header is `skey + Σ fTotBytes + b.Length()` where `b.Length()` is precisely this record streamed live — the AutoSave'd record IS the scratch (1726 bytes for the t/t, n+s[n], 10-entry shape: the header pin exactly).

```text
TTree::Print header          = skey + Σ fTotBytes + b.Length()
                                                   └─ the live TTree scratch
TTree::AutoSave mid-fill ──────────────────────► writes that scratch to a file:
   branch record:  [fields][leaf][fBaskets: nulls…, THE OPEN BASKET whole]
   open basket:   key(keylen 63+bl+tl, TBasket fields and all) + fLast = keylen+values
   leaf:           ROOT 6.40's own shape, 8 bytes over our files' legal older one
```

## What a byte-diff of a first-cut live streamer against asv.root established

A live tree-record streamer was built (`Measuring` buffer, `_objarray`/`_table`/`_attributes` from the writer, the branch records in live state): it **parses**, its tree front matches the oracle byte-for-byte, and both branch records come out **17 bytes short each** — localised by the diff to three known pieces:

- **The open basket's key is the on-file shape**: `fKeylen = 63 + bl + tl` (65 for n/t), and `fLast = keylen + values` (105 for the 40-byte n basket) — the nineteen `TBasket` fields ride in the in-memory key too, and the buffer's `WriteFastArray(fLast)` therefore carries 19 more bytes than the `44+bl+tl` key of the 23-pin model. The flush rule's buffer consequently starts at `63+bl+tl`, not `44+bl+tl` — every boundary pin's admissible-K range includes it, so the 23 pin totals stay valid: the true decomposition is `streamed(flushed) + inline(keylen 63-based) + (37 − 38)` — the same totals, reshuffled constants.
- **The fBaskets object array holds nulls then the basket**: for wb=0 the record holds one null slot then the open basket (two slots), matching the written records' slot count. The first cut wrote the basket at slot 0.
- **The live leaf record is 8 bytes longer than our writer's**: ROOT 6.40's own leaf (68 bytes for the n shape) against our files' legal older-version shape (58) — our files are backward-compatible so only the scratch must match ROOT's own. The live leaf's TITLE is also the leaf's own name (`n`), not the leaf-list spec (`n/I`) — as is our writer's.

The first cut was reverted whole (the header is −34 with it; the honest fallback is no further off), and the working tree returned to the pushed per-branch model. The next pass rebuilds `_live_*` against asv byte-for-byte — the byte-diff harness is the method: stream, decompress the asv record, walk both, fix the first structural window, repeat. Expect the front to stay exact and the three pieces above to close the 17 per branch; then wire at `core.py:_record`, pin on the seven header pins plus live2 (1010654), tree107 (7018766) and tree123 (24271934), and both tutorials PASS.
