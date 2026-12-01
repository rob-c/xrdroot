---
title: "MnLineSearch is ported and pinned; two phase objects inside the limits"
kind: "architecture"
summary: "MnLineSearch is ported line for line with Minuit's own constants and pinned (five calls to 1e-15 on a known parabola); only the internal coordinates and the wiring remain."
tags: [pyminuit2, minuit2, line-search, port, measured]
created: "2026-11-30T17:39:47.484Z"
updated: "2026-11-30T17:39:47.484Z"
---
`MnLineSearch` is ported line for line from ROOT 6.40's `MnLineSearch.cxx` into `src/pyminuit2/builder.py` (`063c7050`), with Minuit's own constants — `overall 1000`, `undral −100`, `toler 0.05`, `slambg 5`, `alpha 2`, `maxiter 12` — and pinned by tests. It is the load-bearing piece the six single-piece transplants could not substitute.

```text
  on (x-3)**2 from x=0, step = -G*g with G = 2*up*step**2:
      slam 24.99999999999998  ->  lands at 2.9999999999999973  in FIVE calls
  on a step that only worsens:  returns the point it stood at, xvmin 0
```

## The shape it had to take

The algorithm's branches exceed the maintainability limits in one function (`ccn 44`, `cognitive 84`), so it is two phase objects with one job each — **never a raised limit**:

| piece | what it owns |
|---|---|
| `_floor_of` | `slamin`: the smallest step that still moves some parameter, × `sqrt(eps)` |
| `_TwoPoint` | the first phase: a parabola through the start (with its slope `gdel`) and the last point; `_proposal`, `_settled`, `_narrowed` |
| `_ThreePoint` | the second: a parabola through three tried points, the worst replaced; `_parabola_step`, `_clamped`, `_trial`, `_replace` |
| `three_point_parabola` | `(a, b, c)` through three points — `MnParabolaFactory`, pinned by `y = x²` |

`davidon` also moved onto numpy's `outer` products, which keeps its path count at one (`npath` was 256 over the limit from the nested comprehensions).

## What remains for the wiring

`MnUserTransformation`'s internal coordinates — where the `1.0` first step actually lives, and where limits become the `sin`/`sqrt` transformations — and then one commit driving `MnMigrad` through `seed_metric` → `line_search` → `davidon`, accepted only when `NFcn == 74` and the two `pol1` fits and Ifit and the fraction fitter pass together. The five-attempt history that says it must be that one commit is in `docs/discoveries/six-transplants-in-the-missing-pieces-are-mnlinesearch-s.md`.

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit2_builder.py
# 12 passed
```
