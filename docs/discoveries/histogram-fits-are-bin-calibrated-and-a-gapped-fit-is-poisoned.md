---
title: "Histogram fits are bin-calibrated, and a gapped fit is poisoned"
kind: "discovery"
summary: "A TH1-fitted function's integral is counts × bin width; and a fit over a histogram with an empty window is poisoned — fit side-bands through a Graph of the side bins instead."
tags: [fit, sideband, treeview, graph, integral]
created: "2026-12-01T15:50:43.481Z"
updated: "2026-12-01T15:50:43.481Z"
---
A function fitted to a histogram is calibrated in bin *contents*, so its integral is counts times the bin width. The side-band study in `src/xrdroot/treeview.py` divides the fitted function's integral by the bin width before reading the window's background off it; the same correction is why a naked `function.integral(a, b)` after `h.fit(...)` under-counts by exactly one bin width.

## What happens on a gapped histogram

A histogram fit cannot exclude a middle window — `_spans` in `src/xrdroot/fit/hfit.py:161` gives one contiguous `(low, high)` per axis, and a likelihood or chi2 fit over a gapped histogram is *poisoned* by the window's empty bins: the minimizer crushes the model to explain them (a measured expo slope went from −0.500 to −0.589 and the extrapolated background came out 6× low). The side-band therefore fits its model to a `Graph.new` of the side bins, one point per bin outside the window with `yerr=sqrt(counts)`: the window's bins are simply not points, so their emptiness can tell the fit nothing. `Graph.new(name, x, y, title=, yerr=)` in `src/xrdroot/graph.py` builds the fitable `TGraphErrors`.

```mermaid
flowchart LR
    values[tree arrays] --> hist[full histogram]
    hist -->|centres, counts, outside window| graph[Graph.new side bins]
    graph -->|fit expo| fn[fitted function]
    fn -->|integral / bin width| expected[expected background]
    values -->|count in window| observed[observed]
    observed --- expected --> signal
```

## The cut flow is proven by running it

The cut flow's export (`src/xrdroot/cutflow.py`) writes plain ROOT C++ and is proven by running it: `python -m xrdroot run cuts.C` under xrdroot's own translator writes `cutflow.root`, whose rows must equal the Python cascade's `survivors` and `fails()` — a mechanical test, in `tests/test_treeview_workflows.py`. The macro's entry point is named after the file's stem (`cuts_9_lives` for `9 lives.C`) so `.x` and `run` both find it, and cut strings are C-escaped, so a cut named `the "big" one` survives.
