---
title: "ROOT's maths API now has a survey, and two of its seven libraries are complete"
kind: "discovery"
summary: "Use tools/maths_survey.py (spec maths_api.json, baseline maths_baseline.json) to measure the seven maths libraries: GenVector and Smatrix are now 100% present, 287 classes remain."
tags: [maths, genvector, smatrix, api-coverage, survey, ratchet]
created: "2026-11-29T16:24:15.626Z"
updated: "2026-11-29T16:24:15.626Z"
---
ROOT's maths API now has a measurable denominator of its own. `tools/maths_api.json` is ROOT 6.40.04's dictionary for the seven maths libraries (668 classes, method names deduplicated into shapes), `tools/maths_survey.py` asks xrdroot's `ROOT` namespace for each name, and `tools/maths_baseline.json` records what is answered, so `--ratchet` fails the moment something stops being answered.

| library | classes present / missing | methods present / missing |
|---|---|---|
| Smatrix | 172 / 0 | 2322 / 0 |
| GenVector | 116 / 0 | 4250 / 126 |
| MathCore | 37 / 123 | 600 / 604 |
| Minuit2 | 33 / 73 | 220 / 260 |
| Minuit | 2 / 3 | 26 / 305 |
| Matrix | 10 / 46 | 683 / 598 |
| MathMore | 10 / 42 | 66 / 49 |

## What the two complete libraries cost, and what it taught

`GenVector` needed the coordinate systems written as classes of their own (`coordinates.py`) and the rotation group as real 3×3/4×4 algebra (`rotations.py`); `Smatrix` needed `MatRepStd`/`MatRepSym` to hold numbers and answer ROOT's own `off0/off1/off2/offset`, plus `SMatrix`/`SVector` members and the row views. Three traps:

- A four-vector's `Mag()` **is** its mass in ROOT's 4D coordinate systems, while a three-vector's `Mag()` is its length.
- `Plane3D(a, b, c, d)` **normalises** the four numbers in its constructor, so `A()` of `Plane3D(1,2,3,4)` is `1/√14`, not 1.
- The boost matrix's dyad coefficient is `gamma - 1`, and using `beta²/(gamma+1)` instead keeps the energy right but breaks the mass; the oracle's numbers catch it where an invariant-mass check alone would look plausible.

```mermaid
flowchart LR
  spec["tools/maths_api.json<br/>668 classes"] --> survey["tools/maths_survey.py"]
  ns["xrdroot.pyroot.ROOT"] --> survey
  survey --> base["tools/maths_baseline.json<br/>ratchet"]
```
