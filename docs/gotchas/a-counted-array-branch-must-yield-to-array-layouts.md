---
title: "A counted-array branch must yield to ARRAY_LAYOUTS"
kind: "gotcha"
summary: "A general writer branch for stype 48 hijacks TGraph2D/TMatrixD counted arrays and yields silent garbage on read-back; take the branch only for classes with no winfo.ARRAY_LAYOUTS entry."
tags: [writer, stype-48, array-layouts, tgraph2d, silent-corruption]
created: "2026-11-28T16:30:11.278Z"
updated: "2026-11-28T16:30:11.278Z"
---
A counted basic array (`stype 48`, a title like `"[fDim] Internal parameters…"`) must **not** get a general writer branch: classes such as `TGraph2D` already have a `winfo.ARRAY_LAYOUTS` entry for exactly those members, and hijacking them makes `fX` read back as `-3.105e231` for `1.0`. The serviceable rule is to take the counted-array path only when the class has **no** `ARRAY_LAYOUTS` entry.

```bash
# the bisect that proves it: one branch in, three failures; branch out, clean
PYTHONPATH=$PWD/src pytest -q -p no:cacheprovider tests/test_writer_tarray.py
# with `number_array` for stype 48: 3 failed, 63 passed  (TGraph2D fX -> -3.105e231)
# without it:                        66 passed
rg -n "ARRAY_LAYOUTS" src/xrdroot/winfo.py | head -3   # classes whose counted arrays are already laid out
```

```mermaid
flowchart LR
    A["stype 48 element, title names a counter"] --> B{"class has an ARRAY_LAYOUTS entry?"}
    B -->|yes| C["leave it to the layout (TGraph2D, TMatrixD, TVectorD)"]
    B -->|no| D["_number_array: counter's value decides how many, rest zero"]
    C --> E["66 writer tests pass"]
    D --> E
```

## Why the general branch looked right and was not

`TFoam`'s `fAlpha`, `fMCvect`, `fPrimAcu` and `fRvec` are pointers to arrays counted by other members, and writing them from the row is exactly what a foam needs. But `TGraph2D`'s `fX`/`fY`/`fZ` are the same streamer type with the same kind of title, and that class already declares how its arrays are laid out. A writer branch keyed on the streamer type alone therefore claims work that another table already owns - and the symptom is not an exception but **silent garbage on read-back**, which is the worst failure this project has.

## The order to test it in

1. `pytest -q -p no:cacheprovider tests/test_writer_tarray.py` must stay at 66 passed;
2. `python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes TFoam,TLegend --out DIR` must report `PASS PASS`;
3. only then run the whole gate - a read-back regression shows up in step 1 and nowhere else.
