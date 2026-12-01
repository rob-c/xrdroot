---
title: "The iminuit swap's residual 12 failures are engine parity, pinned by test line and value"
kind: "instruction"
summary: "The iminuit swap's residual 12 failures are pyminuit2's NFcn accounting, simplex precision, scan grid and MIGRAD convergence, each pinned to its test line and value against the standalone Minuit2 oracle."
tags: [iminuit, pyminuit, minuit2, parity, fit, oracle]
created: "2026-11-29T22:16:05.127Z"
updated: "2026-11-29T22:16:05.127Z"
---
The fit swap was attempted five times and is **12 failures of 35** away. Those 12 are no longer missing `iminuit._core` names — they are **`pyminuit2`'s minimiser disagreeing with compiled Minuit2**, and each is pinned to its test line and its values, so the next attempt starts at the numbers instead of at an `AttributeError`.

```text
  pytest -q tests/test_fit_root.py tests/test_fit_graphs.py tests/test_pyroot_minuit2.py
  with the wheel: 35 passed    with pyminuit: 12 failed / 23 passed (c2ebc318)

  attempts: 15 failed/20 -> 15/20 -> 13/22 -> 12/23 -> 12/23 (residuals identified)
```

## The residual 12, by test line and value

| where | asserts | we give | Minuit2 gives |
|---|---|---|---|
| `test_pyroot_minuit2.py:63` | `NFcn() == 74` | **104** | 74 — MIGRAD's evaluation accounting |
| `:121`, `:162`, `:186` | `UserState().Value(0) == 3 ± 0.2` | **2.6** | 3.0 — `MnSimplex`/`MnMinimize` precision |
| `:219` | the scan keeps the lowest point `== 2 ± 2e-6` | **1.80** | 2.0 — the scan's grid |
| `test_fit_root.py:142`, `:164` | a 4-parameter Gaussian's mean `round(…, 1) == 0` | **0.4**, **0.42** | ≈0 — MIGRAD not moving from the start |
| `pyroot/minuit2.py:224` | — | `AttributeError: 'MnUserParameterState' object has no attribute 'set_error'` | the last binding name |

The names already supplied, with the line that reads each, are in `docs/instructions/the-iminuit-core-names-xrdroot-reads-by-line-and-what-four.md`; this page is what is left after them.

## What the next attempt must do first

Record those four numbers from the **standalone Minuit2 oracle** — `ROOTSRC=<checkout with math/minuit2 and math/mathcore> sh src/pyminuit2/oracle/build.sh`, then `./minuit2-oracle PROBLEM` — exactly as `minuit2-standalone.json` was made. Then improve `MnMigrad`'s convergence, `MnSimplex`'s precision, the scan grid and `NFcn` until they agree with it, add `set_error`, and remove the wheel from `fit/minuit.py` in the same commit as the 35 tests going green.

**Do not** change one of those numbers to fit a test: the swap would look finished while the engine disagrees with the oracle it is supposed to reproduce, which is the one thing this project's rules forbid.
