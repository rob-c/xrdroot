---
title: "The translator refuses 33 files and the queue is structural"
kind: "discovery"
summary: "cint_survey: 1504/1538 roottest files translate, 33 refuse in structural families (12 parser, 4 operator new), and accepting operator-new names traded refusals for SyntaxErrors so it was reverted."
tags: [pycxx, translator, cint-survey, refusals, operator-new]
created: "2026-11-29T02:22:02.254Z"
updated: "2026-11-29T02:22:02.254Z"
---
The translator is at **1504 of 1538 roottest files translated (97.8 %)**, 33 refused and 1 crashed — and the queue is structural, not a list of missing names. `python tools/cint_survey.py <rootsrc>/roottest --top 12` prints the causes; the two largest families ("a name was expected…" 7, "… was expected…" 5) are parser-level and belong together, while `operator new/delete` (4) is a design question rather than a patch.

```bash
python tools/cint_survey.py ~/src/.xrdroot-scratch/rootsrc/roottest --top 12
#   translated  1504   97.8%
#   refused       33    2.1%
#   crashed        1    0.1%
```

```mermaid
flowchart LR
    A["33 refusals"] --> B["12: expected X, saw Y (parser)"]
    A --> C["4: class's own operator new/delete"]
    A --> D["2+2: inline enum typedef, char* arithmetic"]
    A --> E["1 each: variadic template, function-try-block, SYCL, ..."]
```

## What was tried and reverted

Accepting `operator new`/`delete` as member names took the count from 33 to **31**, but the two files that stopped refusing then produced **emitted Python with a `SyntaxError`** — a translator that emits invalid code is worse than one that refuses with a sentence, so both edits were reverted (`git checkout` on `pycxx/parse_expr.py` and `pycxx/emit_classes.py`) and the survey is back to 33/1504/1.

## What "zero" costs, per component

| component | open | shape of the work |
|---|---|---|
| rdf | 2 (`df106` ×2) | one dataset-spec parser: `RNTuple:`/`TTree:` with `#`-options |
| geom | 3 (`GetElementTable`, parallel geometries, `csgdemo.C`'s `TControlBar`) | two implementations plus one GUI scope label |
| pycxx | 33 refusals | the 12 parser cases as one job, then `operator new/delete` as a decision (drop the member, or refuse the file), then one-offs; SYCL is a scope label |

A refusal that names its reason is the translator's contract; replacing it with a syntax error is a regression even when the count drops.
