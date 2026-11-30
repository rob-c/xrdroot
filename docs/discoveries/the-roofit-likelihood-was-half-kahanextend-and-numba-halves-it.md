---
title: "The RooFit likelihood was half Kahan.extend, and numba halves it again"
kind: "discovery"
summary: "Kahan.extend was 48% of an unbinned fitTo; a numba kernel with the identical recurrence makes it bit-identical but 2.5-3.3× faster, and the hesse/flags repairs make fitTo run at all."
tags: [roofit, performance, kahan, numba, profiling]
created: "2026-11-30T18:12:49.162Z"
updated: "2026-11-30T18:12:49.162Z"
---
Profiling the two fit paths found one hot spot worth a whole evening: RooFit's likelihood spent **48 % of the fit inside `Kahan.extend`**, a pure-Python loop over every event, called once per NLL evaluation. The fix runs the identical recurrence through a numba kernel — bit-identical, because the steps and their order are unchanged and numba does not reorder — and the unbinned `fitTo` got **2.5–3.3× faster** (10k events 40.7 → 16.5 ms, 100k 369.9 → 113.2 ms, against ROOT's 3.3 ms and 24.2 ms).

```bash
cd ~/.cache/xrdroot-runs/bench-fit && python pdffit.py xrdroot   # and ... root for the oracle
python -c "
from pyminuit import Minuit"  # the bench scripts themselves live in bench-fit
PYTHONPATH=$PWD/src pytest -q --cov=xrdroot.roofit.fitting.kahan tests/test_roofit_kahan.py
```

```mermaid
flowchart LR
    A["fitTo, 88 NLL evaluations"] --> B["cProfile: kahan.extend 44 ms of 91 ms"]
    B --> C["numba kernel, same steps, same order"]
    C --> D["bit-identical total AND carry"]
    D --> E["10k: 40.7 -> 16.5 ms · 100k: 370 -> 113 ms"]
    F["< 4096 terms"] --> G["the Python loop: a compile costs more than it saves"]
    H["no numba"] --> G
```

## The measured state, xrdroot vs ROOT 6.40.04

| path | xrdroot before | xrdroot now | ROOT | gap now |
|---|---|---|---|---|
| RooFit fitTo, unbinned 10k | 40.7 ms | 16.5 ms | 3.3 ms | 5.0× |
| RooFit fitTo, unbinned 100k | 369.9 ms | 113.2 ms | 24.2 ms | 4.7× |
| RooFit fitTo, binned 100 bins | 4.7 ms | 4.8 ms | 0.2 ms | 24× |
| TH1::Fit("gaus"), chi2 100 bins | 3.0 ms | 2.9 ms | 0.3 ms | 10× |
| TH1::Fill, per event | 2.5 µs | 2.5 µs | 0.86 µs | 2.9× |

## What was wrong before any of this: fitTo did not run

`RooMinimizer.hesse` passed `ncall=` to a `Minuit.hesse()` that took none, and `Minuit.fmin` (`_Flags`) lacked `has_covariance`, `has_accurate_covar` and `nfcn` — iminuit's surface that the RooFit minimiser reads. Both are mended (`3fe5388d`), which repaired `fitTo` end to end, fixed ten tests and turned one strict `xfail` (`a point evaluated twice is logged twice, not once`) into the pass it now is.

## Why the remaining gaps are honest

The binned NLL and the `TH1::Fit` cost are per-call **numpy overhead on small arrays** — a 100-term sum costs the same as a 10 000-term one, and ROOT's compiled C++ pays no per-call tax. The fill loop is a Python frame per event. Closing those means either numba-compiling the FCN (per-fit compile latency) or batching the fill API — both algorithm changes to pinned engines, not evening work.
