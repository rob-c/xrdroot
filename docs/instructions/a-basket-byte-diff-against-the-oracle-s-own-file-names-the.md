---
title: "A basket-byte diff against the oracle's own file names the wrong side"
kind: "instruction"
summary: "Diff the kit's basket bytes against the oracle's own file for the same macro before suspecting the reader."
tags: [oracle, baskets, io, diagnosis, tref, fbits]
created: "2026-12-06T08:04:09.144Z"
updated: "2026-12-06T08:04:09.144Z"
---
When a kit-written file reads back wrongly, diff the kit's file against the
oracle's own file for the same macro **byte for byte** before reading any code:
run the family's macros under the oracle (~/.local/root-oracle), then dump both
files' baskets (`tree._backing()[column].basket(0).data`, remembering the
offsets table is record-absolute while `data` is the key-stripped payload, so a
row starts at `data[offsets[i] - keylen]`). Round 214's whole fix fell out of
one such dump: the oracle's split `fBits` rows were 54 bytes (nine objects times
`struct.pack(">IH", word, pidf)`) where the kit's were 36 — the kit's own
**reader** was already correct for ROOT's six-byte `kBits` layout, so the
four-byte **write** read back as eight garbage-phase words per row and the crash
looked like a reader bug. The oracle's file is the ground truth; the kit's
basket bytes say which side is wrong.

```text
roottest family's own macros
        │
        ├── under ~/.local/root-oracle  ──►  oracle's file ──┐
        │                                                    ├── basket-byte diff ──► names the wrong side
        └── under the kit (harness run)  ──►  kit's file   ──┘
```

## The dump recipe

```python
from xrdroot import open_root
f = open_root(path)
t = f["T"]
bk = t["N.fBits"].basket(0)
row = bk.data[bk.offsets[0] - bk.keylen : bk.offsets[1] - bk.keylen]  # one entry
```

Run the oracle side by running the family's own `.C` macros with
`PATH=$HOME/.local/root-oracle/bin:$PATH root -l -b -q -e '(void)gROOT->ProcessLine(".L classes.C+")' run.C`
in a scratch copy of the family directory (never the shared rootsrc checkout).
