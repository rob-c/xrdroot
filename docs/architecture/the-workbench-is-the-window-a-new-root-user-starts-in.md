---
title: "The workbench is the window a new ROOT user starts in"
kind: "architecture"
summary: "xrdroot view opens a native Qt window - files on the left, a live plot in the middle, the selection and the studies on the right, the rows and the ROOT macro below - built on a toolkit-free workbench that the browser face shares."
tags: [gui, qt, treeviewer, tbrowser, workbench, design]
created: "2026-12-02T09:30:00.000Z"
updated: "2026-12-02T09:30:00.000Z"
---

# The workbench is the window a new ROOT user starts in

The analysis engine is done (see
[the tree viewer is the analysis workbench](the-tree-viewer-is-the-analysis-workbench.md)):
kept cuts, the cut flow, peak and side-band fits, subtraction, before/after comparison, the
pass saved and a ROOT macro that replays it all. This note designs the window that puts it in
front of someone who has never used ROOT, so that it is where they start, and where they stay
until they want to write code - and then it hands them the code.

ROOT's `TBrowser` shows what is in a file; its `TTreeViewer` draws a branch. Neither tells a
newcomer what to do next, neither remembers what they did, and neither teaches them ROOT. The
workbench does all three: **every object is one click from a picture, every picture is one
drag from a cut or a fit, and everything done is already a ROOT macro.**

## Principles

1. **Nothing to type before the first picture.** Open a file (or the demo file), click a
   branch: its histogram is drawn with automatic binning. Typing is for later.
2. **The mouse makes the first cut.** Drag across the plot and a small bar offers what a
   range is for: *Cut to this range*, *Fit a peak here*, *Side bands around it*, *Zoom*.
3. **The selection is always visible and always live.** The cuts are a list with switches;
   every row says how many entries pass and what fraction it kept; switching one off
   redraws everything at once.
4. **Plain words first, ROOT's words beside them.** "Gaussian + exponential" is what the menu
   says, `gaus(0)+expo(3)` is what the tooltip and the macro say. Errors are sentences.
5. **Every action is already code.** The *ROOT macro* tab is the session as a `.C` file,
   rewritten after each step: the user watches ROOT being written and can copy it at any
   time. Exporting is saving that text.
6. **Nothing is lost.** Every change can be undone; the session saves and reopens.
7. **ROOT-faithful where it is ROOT's.** `TBrowser` stays the faithful `TRootBrowser` it is;
   the workbench is a new window, launched by `xrdroot view` and by `TTree::StartViewer()`.

## The window

```
┌ File  Edit  View  Study  Help ─────────────────────────────────────────────────────────┐
│ [Open…] [Demo] [Undo] [Redo]  [Export macro…] [Save pass…]                             │
├──────────────┬───────────────────────────────────────────────┬─────────────────────────┤
│ Files        │ m            ▾ bins [auto] from [auto] to [auto] │ Selection               │
│ [filter…]    │ [Plot] [log y]                                 │ Try a cut: [pt > 20   ] │
│ ▾ demo.root  │ ┌─────────────────────────────────────────────┐ │ passes 4 927 of 20 000  │
│   ▾ events   │ │                ▄                            │ │ (24.6%)        [Keep]   │
│     m   f64  │ │               ███                           │ │ ☑ mass   m>4&&m<6  ▇▇ 31%│
│     pt  f64  │ │   ▆▅▄▃       █████    ▂▂                    │ │ ☐ hard   pt>20     ▇  52%│
│     eta f64  │ │  ███████▆▅▄▃▃███████▃▃██▂▁▁                 │ │ ☑ central|eta|<2   ▇▇ 88%│
│     nj  i32  │ └─────────────────────────────────────────────┘ │─────────────────────────│
│   h_m  TH1F  │  [Cut to this range] [Fit a peak here]        │ Study                   │
│              │  [Side bands around it] [Zoom] [Clear]        │ (Fit|Side band|Subtract │
│              │                                               │  |Compare)  results     │
├──────────────┴───────────────────────────────────────────────┴─────────────────────────┤
│ Rows | ROOT macro | Steps | Messages                                                   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ demo.root · events · 20 000 entries · 4 927 pass (24.6%) · cut (m>4&&m<6)&&(|eta|<2)   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Files** (left dock): every open file as a tree - directories, trees, branches (with type
  and shape), histograms and other objects, each with a one-line detail (`TTree · 20 000
  entries`, `double`, `TH1F · 3 000 entries`). A filter box narrows it. Double-click a tree to
  make it the current one; click a branch to plot it; click a histogram to show it. Files are
  opened from the menu, the toolbar, the command line, or by dropping them on the window.
- **Plot** (centre): a native, crisp, instantly redrawn histogram - not a picture of one -
  with the expression box (completing branch names and `TMath::` functions), binning boxes
  that say `auto` until set, *log y*, and drag-to-select. Hover reads out the bin. The fitted
  curve is drawn over the bars; windows and side bands are shaded. A 2-D expression `y:x` is a
  heat map. When nothing is open the centre is the **welcome page**: *Open a ROOT file…*, the
  recent files, *Open the demo file*, and three lines on what to do first.
- **Selection** (right dock): *Try a cut* answers as you type (debounced): `passes N of M
  (p%)`, or the formula's error as a sentence in red. *Keep* names it and adds it to the list.
  Each kept cut is a row: a switch, its name, its expression, and a bar of the fraction of the
  previous step it kept (the cut flow, in place). Drag rows to reorder; the context menu edits,
  renames, removes, and shows *all the other cuts* (N-1) for the plotted expression.
- **Study** (right dock, below): four tabs. *Fit* - a model menu in plain words, the range from
  the drag or the whole axis, a *Fit* button, a results table (mean, sigma, yield, the rest by
  name, chi2/ndf). *Side band* - the window from the drag, optional side bands, observed,
  expected and signal. *Subtract* - another branch, side-band subtracted in the window.
  *Compare* - small multiples of every numeric branch before and after the selection, the most
  changed first; click one to plot it.
- **Rows / ROOT macro / Steps / Messages** (bottom dock, tabs). *Rows* is a lazily paged table
  of the entries that pass. *ROOT macro* is the session's `.C` text, read-only, with *Copy* and
  *Export…*. *Steps* lists what has been recorded, each removable. *Messages* collects every
  refusal and what each export wrote.
- **Status bar**: file, tree, entries, how many pass and the live cut.
- **Keys**: Ctrl+O open, Ctrl+E export macro, Ctrl+S save session, Ctrl+Z / Ctrl+Shift+Z
  undo/redo, Ctrl+L focus *Try a cut*, Ctrl+F fit, Escape clears the selection.

Previews never record. Recording happens on the explicit gestures - *Plot*, *Fit*, *Side
band*, *Subtract*, *Save pass* - so the macro replays exactly what was pressed.

## Layers

```mermaid
flowchart LR
  engine["xrdroot.treeview / viewsession / viewmacro (io)"] --> bench["xrdroot.gui.bench (toolkit-free)"]
  bench --> qt["xrdroot.gui.qtbench (PySide6)"]
  bench --> web["xrdroot.gui.treeviewer (Dash, optional)"]
  qt --> cli["xrdroot view"]
  web --> cli
  qt --> pyroot["TTree::StartViewer (pyroot)"]
```

- **`xrdroot.gui.bench`** holds all behaviour and imports no toolkit: the open files and
  their explorer items, the current tree's `TTreeViewer`, the plotted expression and its
  binning, the drag selection, the cut rows, the studies' results, the rows page, the macro
  text, undo/redo, the status line. Everything it shows is returned as plain frozen
  dataclasses (`PlotData`, `CutRow`, `StudyResult` …), and it says what changed through a
  list of listeners called with a topic name. It is tested without Qt.
- **`xrdroot.gui.qtbench`** is the window: widgets that draw those dataclasses and turn
  gestures into `Workbench` calls, nothing more. The plot is a `QWidget` painted with
  `QPainter`; its axis maths (nice ticks, data-to-pixel and back, log scale) is pure and lives
  in `bench.axes`.
- **The browser face** (`gui/treeviewer.py`, Dash) stays as it is for now and is moved onto
  `bench` afterwards.
- All three are in the **graphics** component (it owns `xrdroot.gui`, and may import io).

PySide6 is a hard dependency, so the window needs no extra; it is imported only inside
`qtbench` (through `gui.window.qt_modules`, whose refusal names the fix), and the application,
the event loop and the open-window list are `gui.browser.qt`'s, shared with `TBrowser`.

## `xrdroot view`

```
xrdroot view [FILE ...] [--tree NAME] [--session S.json] [--web [--port N]]
```

With no `--web` it opens the Qt window (the files opened, the named tree - or a file's only
tree - made current, a session reopened) and runs the event loop. With no display it refuses
in a sentence that suggests `--web`. `--web` serves the existing Dash face, as today.

## Phases

1. **The toolkit-free workbench** (`gui/bench`: `explorer`, `plotdata`, `workbench`, `models`)
   and `viewmacro.macro_text` (the macro as a string; `write_macro` writes it).
2. **The plot** (`gui/bench/axes.py` and `gui/qtbench/plot.py`): draws a `PlotData`, drag
   selects a range, hover reads a bin, log y - in parallel with phase 1, against `plotdata`.
3. **The window** (`gui/qtbench/window.py` and its panels, the welcome page with the demo
   file, `xrdroot view` defaulting to Qt).
4. **Reach**: `TTree::StartViewer()` opens it outside batch; `docs/root.md` *Start here*; the
   Dash face on `bench`; a PyROOT script beside the C++ macro; a background worker for large
   trees.
