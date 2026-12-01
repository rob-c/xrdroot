---
title: "An object's file bits are its directory word, heap bits masked"
kind: "discovery"
summary: "TObject::Streamer writes fBits masked of kIsOnHeap|kNotDeleted, and TDirectory::Append sets kMustCleanup - so a directory-registered object streams 8, a member object 0; the heap bits never reach a file."
tags: [tobject, fbits, tdirectory, tree-branches, tree201, writer-fidelity]
created: "2026-12-01T23:22:54.170Z"
updated: "2026-12-01T23:22:54.170Z"
---
The `fBits` a ROOT file's objects carry follow one law, read off ROOT 6.40's own
source and verified against its files: `TObject::Streamer` writes
`fBits & (~kIsOnHeap & ~kNotDeleted)` (TObject.cxx:1036), and `TDirectory::Append`
sets `kMustCleanup` on everything it keeps (TDirectory.cxx:227). So an object a
directory registered - every `new TH1F` with `AddDirectory` on - streams its
bits as 8, a member object that never joined a directory as 0, and the heap bits
never reach a file. Reading adds `kIsOnHeap | kNotDeleted` back
(TObject.cxx:1006), so an in-memory object always looks like 0x03000000-or-more.

```text
in memory (new TH1F, registered)          on file
  kIsOnHeap|kNotDeleted|kMustCleanup  ──TObject::Streamer──▶  8
  0x0300000|8                            masks 0x0300000, keeps 8

member object (an axis)                   on file
  0 (never directory-registered)  ────────TObject::Streamer─▶  0
```

## What this fixed

`tree201_histograms.C`'s branch entries (a tree's histogram columns are compared
entry by entry, unlike file histograms whose comparison walks only the arrays):
ours carried the writer's 0x03000000 default where ROOT's carried 8. Two pieces
closed it - `TDirectory::Append` now sets `kMustCleanup` in pyroot's directories,
and `booking.py::axis_members` names `fBits: 0` for an axis (a member object:
ROOT's own axes carry zero, and the writer's default was standing in for the
bits the members never named).

## Why hsimple never showed it

The file-histogram comparison (`cli/diff.py::_histograms`) walks the bin
contents and errors, not the record's bits - so our 0x0300000 file histograms
passed against ROOT's masked-8 ones everywhere except a tree's branch columns,
where the dicts are compared whole.
