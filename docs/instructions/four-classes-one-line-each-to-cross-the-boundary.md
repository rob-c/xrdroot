---
title: "Four classes, one line each, to cross the boundary"
kind: "instruction"
summary: "TPaveStats, TLegend, TDatime and TVectorD each needed one thing: a MEMBERED entry, a harvested layout, a packed fDatime property, or ClassName() naming TVectorT<double> — 34/34 classes now cross."
tags: [persistence, io-matrix, tlegend, tdatime, tvectord, membered]
created: "2026-11-28T18:46:48.918Z"
updated: "2026-11-28T18:46:48.918Z"
---
Object persistence went from **29 of 33 measured classes crossing `tools/io_matrix` to 34 of 34**, and the four that were failing each needed one small, specific thing rather than a subsystem. `TPaveStats` and `TLegend` were already readable but not writable: their flat members were simply missing from `writer.MEMBERED`. `TDatime` already had a layout and needed a `members` property. `TVectorD` needed to say it is `TVectorT<double>`.

```bash
python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle \
  --classes TPaveStats,TLegend,TDatime,TVectorD --out DIR
# 4 of 4 classes cross the boundary both ways
rg -n "MEMBERED = " -A20 src/xrdroot/writer.py     # the flat-member route
```

```mermaid
flowchart LR
    A["a class that will not write"] --> B{"is it in MEMBERED and does it hold members?"}
    B -->|no| C["add the name; add a members property"]
    B -->|yes| D{"does ROOT write it under another name?"}
    D -->|yes| E["ClassName() returns the real one (TVectorD -> TVectorT<double>)"]
    D -->|no| F["harvest the layout from a donor"]
```

## The four, and the one line each needed

| class | what it lacked |
|---|---|
| `TPaveStats` | `MEMBERED` entry - it had a layout and a `members` dict all along |
| `TLegend` | a `winfo` layout (harvested from a donor) plus the `MEMBERED` entry |
| `TDatime` | a `members` property: `fDatime` packed as ROOT's getters unpack it (year since 1995 in the top six bits, then month, day, hour, minute, second) |
| `TVectorD` | `ClassName()` returning `TVectorT<double>`, a `members` dict, and its counted `fElements` array added to `COUNTED_ARRAYS`/`SKIPPED_IN_CAST` |

`_tarray_name` prefers `ClassName()` over a `classname` attribute, so a typedef-named class must override the *method* - setting `classname` alone changes nothing and the writer still refuses by the old name.

## Reading ROOT's bit packing instead of guessing it

`TDatime.h`'s getters are the specification: `GetYear` is `(fDatime>>26)+1995`, `GetMonth` is `(fDatime<<6)>>28`, and so on down to the second. Writing the inverse of those shifts is exact; guessing an encoding would have produced silently wrong dates in files ROOT reads happily.
