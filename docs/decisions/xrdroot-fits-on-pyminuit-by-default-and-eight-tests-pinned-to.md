---
title: "xrdroot fits on pyminuit by default, and eight tests pinned to Minuit2 are red"
kind: "decision"
summary: "xrdroot now fits through pyminuit by default; eight tests pinned to compiled Minuit2 are red, listed per test with what closes each, and the revert is one command."
tags: [pyminuit, fit, default, red-tests, decision]
created: "2026-11-29T23:03:18.128Z"
updated: "2026-11-29T23:03:18.128Z"
---
`src/xrdroot/fit/minuit.py` now fits through **`pyminuit`** — xrdroot's own pure-Python Minuit — by default, and `core()` answers `pyminuit.core`. There is no optional package and no `pip install xrdroot[fit]` refusal any more. The operator asked for this explicitly, twice, so it is done even though it leaves red tests; this page is the tally so the next session does not have to rediscover it.

```text
  commit 278f81e7   8 failed / 28 passed   tests/test_fit_root.py (4) + tests/test_pyroot_minuit2.py (4)
  revert            git revert --no-edit 278f81e7
```

## The eight, and what each needs

| test | assertion | why |
|---|---|---|
| `test_fit_root.py:61`, `:76` | ROOT's stored `pol1` to `rtol=1e-9` | our answer has a **lower** chi-square: `36.4363683173` against ROOT's `36.4363683444`. The test pins Minuit2's stopping point; converging better walks past it |
| `test_fit_root.py:142` | a Gaussian's mean rounds to `0` | our mean settles at `0.4` — the descent is not Minuit2's builder |
| `test_fit_root.py:164` | the Ifit example's four numbers | same |
| `test_pyroot_minuit2.py:63` | `NFcn() == 74` | ours is 247 with Minuit2's EDM criterion (`104` with the loose one); Minuit2's call accounting belongs to its builder |
| `test_pyroot_minuit2.py` limits | `VariableParameters() == 2` | fails only with this wiring: `pyminuit.core`'s `MinuitParameter` is a different class from the wheel's |
| `test_pyroot_minuit2.py` MINOS | `±2` after `SetErrorDef(4)` | the `up` is plumbed through `up_source` but `pyroot`'s `_function` wraps before `SetErrorDef` runs |
| `test_pyroot_minuit2.py` contours | a contour's MINOS errors | follows from the MINOS item |

## What closes it

Port Minuit2's `VariableMetricBuilder` into `src/pyminuit2/__init__.py`: `MnSeedGenerator`'s metric, `MnLineSearch::Parabola`, `DavidonErrorUpdater`, the `Add`/`Combine` loop and its evaluation count. Then the four `test_fit_root` numbers and `NFcn == 74` follow together, because they are one algorithm's output. The four `test_pyroot_minuit2` items are binding work: read `MinuitParameter` through the state rather than the module, and re-read `Up()` at MINOS time.

Until then the honest description of `main` is: **pyminuit default, eight known red.**
