---
title: "A restart from where MIGRAD stalled fixes the Gaussian fit without touching the covariance"
kind: "discovery"
summary: "Re-seeding the metric and descending once more from where MIGRAD stopped fixes the 4-parameter Gaussian fit (6/106 → 5/107) without moving the Minuit2-pinned covariance, unlike scaled coordinates."
tags: [pyminuit2, minuit, migrad, restart, measured]
created: "2026-11-30T14:30:34.377Z"
updated: "2026-11-30T14:30:34.377Z"
---
One MIGRAD pass can stall inside its own starting point. Re-seeding the metric at the point it reached and descending **once more** fixes it, and costs nothing on the covariance: `src/pyminuit2/__init__.py::MnMigrad` now splits `_swept` (the descent loop) out of `__call__` and runs `_restarted` when the EDM never settled. Measured: **6 failed / 106 passed → 5 failed / 107 passed**, the difference being `tests/test_fit_root.py::test_pyroots_fit_of_a_python_gaussian_finds_its_mean_and_width`, whose mean had been stuck at `0.4`.

```text
  one pass      4-parameter Gaussian from [600, 0.43, 0.35, 600]   mean 0.4   RED
  restart       same fit, metric re-seeded at where pass 1 stopped  mean ~0   GREEN
  covariance    test_the_line_covariance_is_minuit2_s_unscaled_one  unchanged  GREEN
```

## Why a restart and not a coordinate change

Scaled coordinates also fix that fit, but they move the Hesse pass and the contour with them (measured twice: 6/106 and 7/105, with the covariance and contour pins red — see `docs/discoveries/scaled-coordinates-cannot-ship-alone-they-move-the-covariance.md`). A restart leaves every second difference where it was, so the Minuit2-pinned covariance stays exactly as recorded. That makes it the largest safe step available without porting Minuit2's `VariableMetricBuilder`.

## What is left

```
tests/test_fit_root.py:61, :76   pol1 at rtol=1e-9: ours chi² 36.4363683173, ROOT stored 36.4363683444
tests/test_fit_root.py:164       Ifit's first parameter 0.35 off
tests/test_pyroot_minuit2.py:63  NFcn() 247 vs ROOT's 74
tests/test_pyroot_fractionfitter.py  the fixture's first parameter 1.87 against ROOT's 3.71 — a
                                 different model mapping, not a stall
```
