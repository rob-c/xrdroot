---
title: "Before-Write tree-Print per-branch model is implemented - the header's X is the last line"
kind: "discovery"
summary: "The before-Write per-branch Print model is implemented and exact (23 pins + 8/8 tree107 branches); tree107 and tree123 are each one header line away, with the header's X identified on 7 pins but off by 98 out of sample."
tags: [ttree, print, tree107, tree123, autoflush, gettotalsize, header]
created: "2026-12-01T16:56:46.748Z"
updated: "2026-12-01T17:36:20.279Z"
---
The before-Write `TTree::Print` per-branch model is COMPLETE and implemented: every branch total of tree107 and tree123 now prints ROOT's exact number, and both tutorials are down to a single remaining diff line - the header's `Total =`. This supersedes the "what to build next" section of the previous version.

```text
before Write (per branch)                       all 23 probe pins + 8/8 tree107 branches EXACT
  Total = Σflushed(values + (8+4e if counted) + 63+bl+tl)     ← fTotBytes, gap 0 on live2
        + before_write(branch, tree, flushed, open_e, open_bytes)
  before_write = sizes.py streamed()(flushed)                 ← the branch alone, as written
               + key(44+bl+tl) + 19 + (4+4·open_e if counted) + key + open_bytes
               + 37                                           ← the one identified constant
  Baskets : flushed count;  File Size = Σ flushed objlen (the harness masks its digits);
  One basket in memory when nothing is flushed.
```

The implementation lives in `pyroot/trees/sizes.py::before_write` and `memory.py::autoflush_in_memory` (the flush emulation: buffer = key + values, close after the entry whose buffer, entry offsets and own bytes first reach the basket's target), wired at `core.py:_layout` for a tree being filled and not written. `tests/test_pyroot_trees_autoflush.py` pins the deterministic live2 numbers through the facade: ntrack 4647 with one basket in memory, stat 1005779 with `Baskets : 32` - ROOT 6.40's own answers for the same fill.

## What remains: the header's own record

`TTree::Print`'s header (from source) is `skey + Σ fTotBytes + b.Length()` where `b.Length()` is the whole TTree streamed into a scratch - the branches ride in it whole, so it is the sum of the branches' before-Write scratches plus a tree-own part X. X is identified on seven pins:

- `X = 287 + len(name) + len(title) − 65·(counted branches) − 3·(fixed branches after the first)` - exact on the 1-fixed, 2-fixed, long-name, long-title, fixed+counted, fixed+2-counted and fixed+F-counted pins.
- OUT OF SAMPLE it misses tree107 by 98: the real X(tree107) is −250 where the law says −152. The deeper probes show why: the third counted branch saves 59 rather than 65, and the savings carry the branch name's length (a 2-char counted branch saves 4 less than a 1-char one). The duplicate-class accounting - which of `TBranch`, the leaf's class, the counter's leaf and `TBasket` have been streamed before, each then a 4-byte reference instead of a full tag - is the shape of the true law; the seven pins never exercised the third-duplicate case.
- tree123_clonesarray is the same single header line (its header Total = 24271934).

Finishing X means either probing the duplicate savings exhaustively (fixed, counted, class mixes, name lengths) or reimplementing the tree-record accounting with the class-set mechanism `memory.py::tree_record` already has for circular trees, extended to the live scratches. The per-branch model needs nothing more.
