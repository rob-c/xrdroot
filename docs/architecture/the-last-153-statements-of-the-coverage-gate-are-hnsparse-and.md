---
title: "The coverage gate is down to 26 statements, all behind fit-convergence failures"
kind: "architecture"
summary: "The coverage gate is down to 26 missing statements and 48 failing tests; the hnsparse and roostats-plot blocks were one missing FAMILIES entry and one pyminuit index, and what is left is fit-convergence agreement."
tags: [coverage, gate, hnsparse, roostats, pyminuit, fit]
created: "2026-12-01T15:22:45.298Z"
updated: "2026-12-01T15:36:17.702Z"
---
After the pyrandom/pyquaf/pyformula extraction and this turn's three repairs, a full run reads 15,751 passed, 48 failed, 0 errors, and 99 % coverage with **26 statements and 9 partial branches** missing — down from 590 when the extraction was handed over. Two of the repairs were the kind the rule doc warns about: `src/xrdroot/pyroot/core/sparse.py` implemented `THnSparseD` completely but `"sparse"` was missing from `FAMILIES` in `pyroot/core/__init__.py`, so `ROOT.THnSparseD` did not exist and all eight `tests/test_pyroot_hnsparse.py` cases failed on a 0 % module; and `src/xrdroot/roostats/likelihoodinterval.py:102` indexed `self._minuit.values[name]` while the minimiser there is **pyminuit**, whose `values` is a list — `[p.GetName() for p in self._params].index(name)` is the idiom the same file already used twenty lines below.

```text
before this turn   15,613 passed   90 failed   70 errors   590 statements missing
after              15,751 passed   48 failed    0 errors    26 statements missing
```

## The 26 statements, and what stands behind each

Every one is one to five lines behind a failing test, so it is not a coverage gap to patch but a test to make true:

| file | missing | the tests that carry it |
|---|---:|---|
| `roostats/calculators.py` | 5 | `test_roostats_freq_calculators`, `..._numbercounting` |
| `roofit/mcstudy.py` | 3 | `tests/test_roofit_fit_mcstudy.py` (5) |
| `fit/minuit.py` | 2 | `tests/test_roofit_fit_minimizer.py` (10) |
| `pycint/runtime/root.py` | 2 | `tests/test_pycint_application.py` (1) |
| `roostats/neyman.py` | 2 | `tests/test_roostats_freq_neyman.py` (5) |
| `roofit/fitting/minimizer.py` | 2 | `tests/test_roofit_fit_minimizer.py` |
| eleven files with one each | 11 | `canvas/virtualx`, `fit/cost`, `plot/html`, `pycxx/emit_templates`, `pyroot/minuit2`, `roofit/fitting/result`, `roofit/mcstudydata`, `roostats/belt`, `roostats/likelihoodinterval`, `roostats/moretests`, `roostats/teststats` |

## What the 48 failures are made of

Not formatting. Sampling `tests/test_roofit_fit_minimizer.py`: `Nfcn` 9 against 8, `Nfcn` 41 against 40, `status 3` against 0, and ROOT's invalid-minimum message with `FVAL 102.533 / Edm 0.239047 / Nfcn 9` against this fit's `102.31 / 1.79e-08 / 31`. `tests/test_roostats_core_profilelikelihood.py` differs in the seventh digit of a MINOS end (`0.6748040` against `0.6748063`, ±6.7e-10). Those are convergence and MINOS agreement between this fit and ROOT's Minuit2 — the `fit/` + `pyminuit` project's numerical work, and each needs its own investigation, not one shared fix.
