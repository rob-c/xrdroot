---
title: "The TTree viewer is built: the engine, the browser face, and ROOT's own names"
kind: "discovery"
summary: "TTreeViewer landed in three rows — engine of pure delegation, Dash browser face, ROOT's names — and the build taught the do-nothing-list and leaked-fake-dash lessons."
tags: [ttreeviewer, spreadsheet, dash, fromlist, landing, io, gui, cuts]
created: "2026-12-01T14:53:50.864Z"
updated: "2026-12-01T14:53:50.864Z"
---
`TTreeViewer` is built and landed on main, in the shape the architecture doc drew: one engine module of pure delegation, a browser face over the existing Dash pattern, and ROOT's own names on top. The commission was "to ROOT what Excel is to csv files" — and the property that delivers it is that the viewer owns no reading, cutting or drawing: a page is `TTree.arrays` over `entry_start/entry_stop`, a plot is `treedraw.draw`, `text()` is `scan()`, and the cut box is the expression grammar `Draw` and `Filter` already read. The cut typed at the grid is the first line of the real analysis.

```text
xrdroot.treeview (io):      TTreeViewer - columns/types/groups, page(), [10:20], plot(), text(), cut, add_cut
xrdroot.gui.treeviewer:     grid_html (cells as what they hold), figure_json (plot() as Dash JSON),
                            serve() - ONE callback: expression, cut, window -> grid + figure + status
xrdroot.pyroot.trees.viewer: TTreeViewer by ROOT's name; tree.StartViewer() hands it back
```

Three commits: `43e1218a` (the engine, 62 statements at 100 %), `7c99da43` (the browser face, 62 statements, 14 branches at 100 %), `33b71fab` + `add793ac` (ROOT's names and the two fixes the suite forced).

## What the build taught

**A do-nothing list is a contract that outlives its entries.** `tests/test_pyroot_trees_write.py` asserted `StartViewer` returned None among the batch no-ops; giving it a body broke that PASS in a test whose name never mentions it. The honest update is not deleting the assertion but retiring the entry with a comment naming where the new contract lives — the viewer's return is now held by its own test.

**A fake module injected without monkeypatch leaks to every later test.** The established `_fake_dash_modules()` writes `sys.modules["dash"]` itself, and tests that then `monkeypatch.setitem` the same key record the fake as the pre-existing value — so teardown *restores the fake*, and any later test asserting Dash's absence finds it. The viewer's no-dash refusal failed only in suite order for exactly this reason. Two fixes: the viewer's own tests pop the three fake keys before monkeypatching them in, and its refusal test blocks the import through the **fromlist** (`from dash import Dash` consults the fromlist whatever `sys.modules` holds — real or fake), which makes the refusal honest in any order, on any machine.

**The component edge was new.** `graphics -> xrdroot.treeview` was the first io import in the gui component; graphics' `depends` now declares io, which the graph always allowed and nothing had needed before. The full suite: zero viewer failures, the only new-vs-baseline failure one TMVA deep-network die from the known unseeded shuffle; CI on the push fails on exactly the previous push's four fit/minuit tests — the standing red, nothing added, lint/docs/distribution green.
