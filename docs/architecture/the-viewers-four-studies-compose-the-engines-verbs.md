---
title: "The viewer's four studies compose the engine's verbs"
kind: "architecture"
summary: "TTreeViewer's fit/sideband/distributions/cascade are compositions of arrays, draw and Histogram.fit — each NamedTuple answer carries the histogram, the fit and the counts."
tags: [treeview, architecture, fit, sideband, cutflow]
created: "2026-12-01T15:50:56.549Z"
updated: "2026-12-01T15:50:56.549Z"
---
The viewer's four studies are engine methods, each a NamedTuple answer that carries its own evidence — the design follows from TTreeViewer owning no reading, cutting or drawing: every study composes `tree.arrays`, `treedraw.draw` and `Histogram.fit`, so a study's numbers are the same numbers the analysis's own lines would produce.

## The four studies

| Study | Method | Composition |
| --- | --- | --- |
| Peak fit | `viewer.fit(expr, model, cut=, fit_range=)` | `self.plot` → `DrawnHistogram`, then `Histogram.fit` with the fitted function attached, so drawing draws both |
| Side-band | `viewer.sideband(expr, window, model, span=, bins=)` | `tree.arrays` for the values, a `Graph` of the side bins for the fit, the window's own count for observed |
| Distributions | `viewer.distributions(columns=, cut=)` | one `self.plot` per non-jagged numeric column, the live cut applied |
| Cut flow | `viewer.add_cut(name, cut)` then `cascade()` | `tree.arrays` under each cumulative selection; `export_c()` re-runs it as ROOT C++ |

```mermaid
flowchart TD
    tree[tree.arrays] --> plot[treedraw.draw]
    tree --> arrays[raw values under the cut]
    plot --> hist[Histogram]
    hist --> fit[Histogram.fit]
    arrays --> fit
    arrays --> graph[Graph.new of side bins]
    graph --> fit
    named[named_cuts] --> cascade[cascade survivors]
    cascade --> export[export_c ROOT macro]
    fit --> records[PeakFit / Sideband records]
    plot --> distributions[one histogram per column]
```

The window of a side-band is a `(low, high)` pair or the cut string naming it — `_edges` parses the two numbers out of any string, refusing one that does not name exactly two. The cascade is cumulative as a cut flow is: cut *i* counts what survived *i−1* and passed *i*, and `fails()` is each cut's own take.

## Why the record carries the graph

The `Sideband` NamedTuple holds the full histogram, the fit's graph (`sides`), the `FitResult`, and the observed/expected counts — with `signal` a property. The graph is in the record because the fitted curve hangs on it: the window's bins are not points in it, so the study's answer can be re-drawn, and the histogram is the eyeball's answer (the data, the window, the signal over it) while the graph is the fit's.
