---
title: "A new pyroot/core module reaches ROOT.Name only through the FAMILIES tuple"
kind: "gotcha"
summary: "A new pyroot/core module is invisible as ROOT.Name until its bare name is appended to the FAMILIES tuple in pyroot/core/__init__.py, which _gather loops over to copy __all__."
tags: [pyroot, core, registration, families, fumili, coverage]
created: "2026-11-30T07:10:33.831Z"
updated: "2026-11-30T07:10:33.831Z"
---
A new `pyroot/core/<module>.py` reaches `ROOT.<Name>` only through the `FAMILIES` tuple at the top of `src/xrdroot/pyroot/core/__init__.py`: `_gather()` imports every module in that tuple and copies its `__all__`. Adding `from .fumili import TFumili` at the bottom of the file is not enough — `import xrdroot.pyroot as P; P.TFumili` still raises `AttributeError: ROOT has TFumili; xrdroot.pyroot does not yet`. Append the module's bare name to `FAMILIES` (`"minuit", "fumili", "fitters_extra",`) and the name appears.

```text
core/__init__.py
  FAMILIES = ("colors", ..., "minuit", "fumili", "fitters_extra", ...)
       |
       +-- _gather(globals()) imports each, copies module.__all__ -> ROOT.<Name>
```

## Also true of this change

`xrdroot/fit/backends.py`'s `FAMILIES` is the other table: a fitting family belongs there only once its module exists in the tree. Writing `src/pyfumili/` is what earns `"fumili": (("pyfumili", "ifumili"), "Fumili: TFumili", "pyfumili")`.

## How to check it from a clone

```bash
PYTHONPATH=src python -c "import xrdroot.pyroot as P; print(P.TFumili, P.TFitPanel)"
PYTHONPATH=src python -c "from xrdroot.fit import backends; print(backends.FAMILIES)"
python -m pytest -q tests/test_pyfumili_and_fitters.py   # 15 passed / 5 failed at c58c95fb
```

## Where the work stopped

`origin/feat/fumili-and-fitters` (`c58c95fb`) carries `src/pyfumili/` (damped Newton on a finite-difference Hessian), `pyroot/core/fumili.py` (`TFumili`, `TFumiliMinimizer`) and `pyroot/core/fitters_extra.py` (`TBinomialEfficiencyFitter`, `TMultiDimFit`, `TFractionFitFCN`, `TFitPanel`, `TFitEditor` as recording widgets). It is WIP because the coverage gate wants 100 % line and branch and the suite is at 95 %, with five failing assertions — the `up` scaling of the covariance and what `TFumili` reads before a fit are the two substantive ones.
