---
title: "xrdroot beats ROOT 19× on the vectorised fill, and the fit gaps are costed"
kind: "discovery"
summary: "Full table: FillRandom 100k runs 6.4 ms vs ROOT's 119.7 ms (19× faster), unbinned fitTo is now 4.7-5× behind after the Kahan kernel, and the remaining fit gaps are the costed engine ports."
tags: [performance, fillrandom, roofit, benchmark, roadmap]
created: "2026-11-30T19:45:40.823Z"
updated: "2026-11-30T19:45:40.823Z"
---
The complete measured picture of xrdroot vs CERN-ROOT 6.40.04 across the histogram and PDF paths, after the Kahan kernel landed: **xrdroot already beats ROOT by 19× on the vectorised fill**, is 4.7–5× behind on unbinned likelihood fits (was 12–15×), and the remaining gaps are all in the pinned Minuit2 engine's FCN call count and per-call numpy overhead — each an engine port, not a tweak.

```bash
cd ~/.cache/xrdroot-runs/bench-fit
python histfit.py xrdroot        # and: ~/.local/root-oracle/bin/python histfit.py root
python pdffit.py  xrdroot        # and the same under root
python -c "
import time, xrdroot.pyroot as R
h = R.TH1F('h', 'h', 100, -10.0, 10.0)
t = time.perf_counter(); h.FillRandom('gaus', 100_000); print((time.perf_counter()-t)*1000)"
# xrdroot 6.4 ms · ROOT 119.7 ms (same script with import ROOT)
```

```mermaid
flowchart LR
    A["the whole picture"] --> B["FillRandom 100k: 6.4 vs 119.7 ms - xrdroot 19x faster"]
    A --> C["unbinned fitTo: 16.5/113 ms vs 3.3/24.2 - ROOT 4.7-5x ahead, was 12-15x"]
    A --> D["binned fitTo: 4.8 vs 0.2 ms - ROOT 24x"]
    A --> E["TH1::Fit chi2: 2.9 vs 0.3 ms, NCalls 127 vs 55"]
    A --> F["per-event fill: 2.5 vs 0.86 us - a Python frame per event"]
```

## The table to quote

| path | xrdroot | ROOT | ratio |
|---|---|---|---|
| `FillRandom("gaus", 100k)` | 6.4 ms | 119.7 ms | **xrdroot 19× faster** |
| RooFit `fitTo`, unbinned 10k | 16.5 ms | 3.3 ms | ROOT 5.0× |
| RooFit `fitTo`, unbinned 100k | 113 ms | 24.2 ms | ROOT 4.7× |
| RooFit `fitTo`, binned 100 bins | 4.8 ms | 0.2 ms | ROOT 24× |
| `TH1::Fit("gaus")`, chi2 | 2.9 ms | 0.3 ms | ROOT 10× |
| `Fill` per event | 2.5 µs | 0.86 µs | ROOT 2.9× |

## The recommendation the table makes

A macro filling a histogram should use `FillRandom` or the array fill — the vectorised path is **19× faster than ROOT's own** — and only the per-event Python loop loses to compiled C++. The engine gaps are ranked and costed: the gradient calculator port (127→55 calls, ~2.3× on both fit paths) is first, then a compiled FCN for the binned NLL's per-call numpy overhead.
