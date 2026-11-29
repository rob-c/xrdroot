---
title: "Measure a component by its tutorials, not its class names"
kind: "instruction"
summary: "Count ROOT's tutorials per component before implementing: spectrum is 30/31 PASS while fits is 24 PASS with 12 DIFFs that are mostly ROOT's fit banner, not missing maths."
tags: [spectrum, fits, measurement, tutorials, roadmap]
created: "2026-11-28T23:09:50.147Z"
updated: "2026-11-28T23:09:50.147Z"
---
"Fully implement the spectrum and fits components" has a measurable answer: run ROOT's own tutorials for each and count. Measured on this tree, **spectrum is effectively done (30 of 31 PASS)** and **fits is 24 PASS / 12 DIFF / 5 FAIL / 1 UNSUPPORTED**, and most of the fits DIFFs are one printer rather than missing maths.

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 6 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out DIR --only legacy/spectrum
python -m tools.tutorials run ... --only math/fit
python -c "import json;d=json.load(open('DIR/results.json'));print([(t['status'],t['path'].split('/')[-1]) for t in d['tutorials'] if t['status']!='PASS'])"
```

```mermaid
flowchart LR
    A["legacy/spectrum 31"] --> B["30 PASS, 1 DIFF (FitAwmi peak count)"]
    C["math/fit 42"] --> D["24 PASS"]
    C --> E["12 DIFF: fit banner + NCalls + Minos"]
    C --> F["5 FAIL: IntegratorOneDimOptions, TBinomialEfficiencyFitter, 2D Fit result, pad format, translator"]
    C --> G["1 UNSUPPORTED: ROB option"]
```

## The fits worklist, in payoff order

| # | item | blocks |
|---|---|---|
| 1 | **ROOT's fit banner** (`FCN=… FROM MIGRAD STATUS=CONVERGED 62 CALLS 63 TOTAL`) | **8 of the 12 DIFFs** |
| 2 | `ROOT::Math::IntegratorOneDimOptions` (settable, read back) then `TBinomialEfficiencyFitter` | `TestBinomial.C` |
| 3 | `Fit()` returning a result for a 2D histogram; the pad image format list | `TwoHistoFit2D.C`, `minuit2FitBench.C` |
| 4 | `TLinearFitter`'s `ROB` option | `fitLinearRobust.C` |
| 5 | `TSpectrum3` (a class ROOT has and xrdroot has not) | nothing - no tutorial or roottest uses it, so it belongs last |

## Why the count beats the class list

Counting ROOT's tutorials found that `TSpectrum`, `TSpectrum2`, `TSpectrumFit`, `TSpectrum2Fit`, `TSpectrumTransform`, background, deconvolution and smoothing all already pass - work that a survey of class names would have redone. It also showed the reverse for fits: the missing `IntegratorOneDimOptions` is four classmethods, and the missing `TBinomialEfficiencyFitter` is a real fitter, but the loudest gap is a *print* statement.
