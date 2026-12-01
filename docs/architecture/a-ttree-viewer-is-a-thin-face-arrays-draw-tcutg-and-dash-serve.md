---
title: "A TTree viewer is a thin face: arrays, draw, TCutG and dash.serve already exist"
kind: "architecture"
summary: "The Excel-like TTree viewer is a thin face over machinery that exists: tree.arrays' windowed cut-filtered reads, treedraw's plots, TCutG and gui.dash.serve — a browser face over one new io-module, with the name TTreeViewer unclaimed."
tags: [ttree, viewer, design, dash, plotly, arrays, gui, scan]
created: "2026-12-01T12:37:03.096Z"
updated: "2026-12-01T12:37:03.096Z"
---
The TTree viewer commissioned as "an Excel-like spreadsheet over a tree, with trivial plotting and quick cuts" needs almost no new engine: reading, listing, cutting and plotting already exist as public machinery, and what is missing is only the surface — a grid, a plot pane, and a cut box wired together. The design conclusion: the viewer owns no reading, cutting or drawing code; it is a thin face over three existing calls, and the recommended face is the browser, because plotly supplies hover, zoom, box-select and lasso for free.

```text
the viewer needs            xrdroot already has it                 where
-----------------------     -----------------------------------    -------------------------
columns, types, sizes   →    tree.readable()/groups()/typenames()   src/xrdroot/tree.py:743-771
                             /show(), unreadable-with-reason
paged, cut-filtered reads→   tree.arrays(names, entry_start,       src/xrdroot/tree.py:779
                             entry_stop, library, cut=, aliases)
ROOT's own table        →    scan()                                 src/xrdroot/scan.py
plots with selections   →    treedraw.draw(source, varexp,          src/xrdroot/treedraw.py:627
                             selection, option, entries=)
graphical cuts          →    TCutG                                   pyroot/graphics/cutg.py:41
a live browser app      →    gui.dash.serve(obj, port)              src/xrdroot/gui/dash.py:34
figures that hover      →    the Picture layers, plotly backend      src/xrdroot/plot/
the ROOT-shaped entry   →    TTreeViewer - unclaimed in the namespace (absent from xrdroot.pyroot)
the entry point         →    TBrowser, which browses for real (7ce2a579)
```

## The recommended shape

One engine module — `src/xrdroot/treeview.py` in the io component, beside `scan.py` and `treedraw.py` — holding a `TTreeViewer` object whose `page(window, columns, cut)` is literally `TTree.arrays(visible, entry_start, entry_stop, cut=…)`, whose `plot()` is `treedraw.draw` or the Picture layers, and whose cut box is the same expression string `arrays(cut=…)` and `draw(selection=…)` already parse. Two thin faces over it: a browser face as a Dash app of three callbacks (page request, cut change, plot request) on the existing `gui.dash.serve`; and a terminal face that falls out for free (repr, slicing, plot, `cut=` attribute). A Qt `QTableView` face is deferred: it is one `ArrayModel` file over the same `page()` when wanted, not a redesign.

## The trade-offs that decide it

The browser over the native grid costs a tab and round-trips and buys plotly's interactions, which are the entire "in command of the data" feeling. The cut as one expression string costs the friendliness of filter-chip UIs and buys the property that makes a viewer not a dead end: the cut a user types is the same grammar their later macro uses, so the viewer's answer survives into the real analysis. Windowed reads over `entry_start/stop` cost full-tree sorting as a table gesture and buy honesty on 10⁹-entry trees. And every figure is an existing layer through an existing backend — the viewer cannot become a parallel implementation, which is the failure mode this project spent this same week deleting elsewhere.
