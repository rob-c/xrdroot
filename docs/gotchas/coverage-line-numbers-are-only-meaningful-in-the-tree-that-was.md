---
title: "Coverage line numbers are only meaningful in the tree that was measured"
kind: "gotcha"
summary: "A coverage report from a worktree names relative paths only: when a passed test shows missing lines, print module.__file__ and re-read the numbers in that tree before hunting suites."
tags: [coverage, worktrees, pytest, line-numbers, editable-install]
created: "2026-12-01T09:32:20.262Z"
updated: "2026-12-01T09:32:20.262Z"
---
Chasing a coverage report's missing lines across git worktrees misattributed them for several tool calls: the report names `src/xrdroot/plot/drawers.py` with no tree in it, a worktree's line numbers differ from the main tree's after any edit, and the same relative path exists in both. A passing test that calls `drawers._function_levels` appeared to leave its lines uncovered because the "missing 231-233" belonged to a different function in the tree actually measured — the candle branch, not the contour levels.

## What to do when a passed test shows missing lines

```text
PYTHONPATH=$PWD/src python -c "import xrdroot.plot.drawers as d; print(d.__file__)"
```

Confirm the module came from the worktree under test (the editable install of the main tree can look like the same file), then read the reported line numbers from **that** tree with the editor or `sed`, not from memory of another tree. If the lines really are covered by a suite that ran, the report is measuring another tree; if they are not covered, add the suite that covers them — here, `_grid`'s candle branch needed `test_plot_candle.py` and `test_pyroot_candle.py`, not the contour suites the stale numbers pointed at.
