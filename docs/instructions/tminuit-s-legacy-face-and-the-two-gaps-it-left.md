---
title: "TMinuit's legacy face, and the two gaps it left"
kind: "instruction"
summary: "mnexcm/mnparm/mnstat/SetErrorDef map onto DefineParameter/Migrad and leave Ifit.C at a translator gap (file-scope array read in a function) and fitcont.C needing Contour."
tags: [tminuit, mnexcm, ifit, fitcont, translator]
created: "2026-11-28T19:56:27.438Z"
updated: "2026-11-28T19:56:27.438Z"
---
`TMinuit` now carries ROOT's legacy C-style face, and the two tutorials that wanted it moved to specific, named gaps: `Ifit.C` reaches a translator issue and `fitcont.C` still needs `Contour`. The additions are `mnexcm`, `mnparm`, `mnstat`, `SetErrorDef`/`GetErrorDef`, plus `RooDataSet.from_numpy` for modern RooFit examples.

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 1 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out DIR --only math/fit/Ifit.C
# Ifit.C:49: AttributeError: 'list' object has no attribute 'value'
```

```mermaid
flowchart LR
    A["legacy macro"] --> B["mnexcm('SET ERR'), mnparm, mnexcm('MIGRAD'), mnstat"]
    B --> C["TMinuit: SetErrorDef, DefineParameter, Migrad, (least, errdef, npar)"]
    C --> D["Ifit.C past the API"]
    D --> E["next gap: a file-scope array read inside a function"]
```

## What each legacy call maps to

| ROOT call | what it does here |
|---|---|
| `mnexcm("SET ERR", arglist, 1, ierflg)` | `SetErrorDef(float(arglist[0]))` - `arglist` arrives as a numpy array, so it needs `list(arglist)`, not `arglist or ()` (which raises *truth value of an array is ambiguous*) |
| `mnexcm("MIGRAD", ...)` | `Migrad()` on the simplex |
| `mnparm(i, name, start, step, low, high, ierflg)` | the C-style spelling of `DefineParameter` |
| `mnstat()` | `(least, edm, errdef, nvpar, nparx, status)` |

## The two remaining gaps, in order

`Ifit.C:49` fails on `float z[5]` declared at **file scope** and read as `z[i]` inside a translated function: the runtime keeps module globals in cells, so the emitted `z[i]` meets a `Cell`/list mismatch - a translator fix, not an API one. `fitcont.C` needs `TMinuit::Contour` (an ellipse at the current `ERRDEF`), which is the next maths item after that.
