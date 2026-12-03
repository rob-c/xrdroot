---
title: "The workbench answers from kept values and cut masks, not from the tree"
kind: "architecture"
summary: "Route new workbench gestures through `gui/bench/_kept.Held` (kept values + cut masks), not `TTreeViewer.plot`, or they re-add the pass the build removed; two test files hold the reads and the numbers."
tags: [gui, bench, workbench, kept, masks, treeview, performance]
created: "2026-12-03T11:36:56.474Z"
updated: "2026-12-03T11:36:56.474Z"
---
The workbench no longer reads the tree to paint: `xrdroot.gui.bench._kept.Held` keeps each expression's values once per tree with no cut applied, each cut as a boolean mask over entries, and every picture, statistic, count and table page is answered from those two things. A new gesture must go through `Held` (`drawn`, `values`, `passing`, `mask`) and not call `TTreeViewer.plot` directly, or it silently reintroduces the extra pass the build removed.

```mermaid
flowchart LR
    file[(ROOT file)] -->|Reading.step, a chunk of entries| chunk[TTreeViewer.chunk]
    chunk -->|unselected values| held[Held]
    held -->|Column per expression| held
    cut[cut text] -->|Held.mask| held
    held -->|Mask per cut| held
    held -->|drawn: plan + Filling| picture[PlotData.bars / cells]
    held -->|values| stats[statistics box]
    held -->|passing: anded masks| counts[cut rows, N-1, region line, check]
    held -->|mask.numbers| rows[Workbench.rows page]
    picture --> face[the window]
    stats --> face
    counts --> face
    rows --> face
    held -.->|not keepable: fixed-size array, strings, weighing cut| engine[TTreeViewer.plot]
    engine --> picture
```

## What is kept, and by whom

- `Column` — one expression over the entries read so far, unselected: one value per entry, or one per element with offsets when the expression loops over a collection.
- `Mask` — one cut's answer, one boolean per entry, plus `weighs`: a cut whose value is not nought or one is a *weight* in `TTree::Draw`, so a mask cannot stand for it and the picture goes to the engine.
- `Held` — the store: `BUDGET` (1 GiB, settable as `Workbench.budget`), LRU eviction, the compiled formulas and `TreeNames` per tree. `Held.drawn(...)` bins from kept values through the engine's own `treedraw.plan`/`axes_for`/`Filling`, which is why the two paths agree bin for bin.
- `gui/bench/_reading.Reading` — a chunked read (`step`, `cancel`, `fraction`, `entries_read`), driven by `Workbench.reading()`; `plot_data` in between paints the entries read so far and the statistics box says `Entries N of M`. A partial read is resumable because a new `Reading` starts where the kept columns stop.

## The rule that keeps it honest

When a kept column cannot be answered as the tree reads it, the gesture falls back to the engine rather than answering differently — the refusals are enumerated in `_kept.keepable`, `_planned` and `_fills_of`.

## Checking a change here

`tests/test_gui_bench_kept.py` draws every chart of the demo tree both ways and compares edges, contents, errors and `selected` array by array; `tests/test_gui_bench_reading.py` counts the engine's reads at `viewer.chunk`/`values`/`rows_at`/`page` for every gesture. A change that makes a gesture read the tree again fails the second file; a change that moves a number fails the first.
