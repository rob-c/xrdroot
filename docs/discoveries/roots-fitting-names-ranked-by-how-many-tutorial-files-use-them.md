---
title: "ROOT's fitting names ranked by tutorial usage, and the three now answered"
kind: "discovery"
summary: "ROOT::Fit (70 files), MinimizerOptions (63) and Minimizer (57) lead the fitting names tutorials use; FitResult and Minuit2Minimizer are now answered, with TFumili/TBinomialEfficiencyFitter/TMultiDimFit still missing."
tags: [fitting, tutorials, roottest, survey, fitresult, minimizer]
created: "2026-11-30T01:16:34.839Z"
updated: "2026-11-30T01:16:34.839Z"
---
A survey of ROOT 6.40's `tutorials/` and `roottest/` (5 707 `.C`/`.cxx`/`.py`/`.h` files) counts the fitting names they use and checks each against `xrdroot.pyroot`. Three clusters dominate, and all three are now answered: `ROOT::Fit::*` (70 files), `MinimizerOptions` (63), `Minimizer` / `Math::Minimizer` (57 / 26) — `Minimizer` and `MinimizerOptions` were already there under `ROOT.Math`; what was missing was `ROOT::Fit::FitResult` and `ROOT::Math::Minuit2Minimizer`.

```mermaid
flowchart LR
  A["tutorials + roottest<br/>5707 files"] --> B["survey: names by file count"]
  B --> C["ROOT::Fit 70"]
  B --> D["MinimizerOptions 63"]
  B --> E["Minimizer 57"]
  C --> F["FitResult now in ROOT.Fit<br/>(ebd9425e)"]
  D --> G["ROOT.Fit.MinimizerOptions<br/>= ROOT.Math.MinimizerOptions"]
  E --> H["Minuit2Minimizer in ROOT.Math"]
```

## What landed

`src/xrdroot/pyroot/core/fitresult.py` on `main` (`ebd9425e`), registered from `pyroot/core/__init__.py` so both namespaces answer:

- `ROOT.Fit.FitResult` — ROOT's member names over the engine's result: `Parameters()`, `Errors(i)`, `Chi2()`, `Ndf()`, `MinFcnValue()`, `CovarianceMatrix()` / `CovarianceMatrix(i, j)`, `Correlation(i, j)`, `ParName(i)` / `GetParameterName(i)`, `Status()`, `IsValid()`, `Edm()`, `NCalls()`, `Print()` (and `str()` is the same text). An empty `FitResult()` reads as ROOT's invalid one.
- `ROOT.Fit.MinimizerOptions` is the same class as `ROOT.Math.MinimizerOptions`, which writes `xrdroot.fit.defaults.DEFAULTS` — so `SetDefaultStrategy(0)` from a macro really changes the next fit.
- `ROOT.Math.Minuit2Minimizer` — `MinimizerType()` answers `"Minuit2"`, `Algorithm()` the algorithm it was built with.

10 tests, 100 % line and branch on the new module, ruff and mypy clean.

## Still missing, by count

| Name | Files | Note |
|---|---|---|
| `TFumili` | 6 | ROOT's Gauss-Newton χ² fitter; `TFumiliMinimizer` (3) rides on it |
| `TBinomialEfficiencyFitter` | 5 | efficiency fit to two histograms |
| `TMultiDimFit` | 4 | multi-dimensional polynomial fit |
| `TFractionFitFCN` | 2 | part of `TFractionFitter`'s internals |
| `TFitEditor`, `TFitPanel`, `TFitEditor` | 5 | GUI — out of scope, refused in a sentence |

## How to reproduce the survey

```bash
python - <<'PY'
import pathlib, re
ROOT = pathlib.Path("/path/to/rootsrc")          # ROOT 6.40's sources
NAMES = re.compile(r"\b(T[A-Za-z0-9_]*(?:Fit|Minuit|Fumili)[A-Za-z0-9_]*|FitResultPtr|Minimizer|MinimizerOptions)\b")
counts = {}
for path in ROOT.rglob("*"):
    if path.suffix in {".C", ".cxx", ".py", ".h"}:
        for name in NAMES.findall(path.read_text(errors="ignore")):
            counts[name] = counts.get(name, 0) + 1
print(sorted(counts.items(), key=lambda kv: -kv[1])[:20])
PY
```
