---
title: "TBrowser browses for real, behind ROOT's own batch warning"
kind: "discovery"
summary: "TBrowser fully implemented (7ce2a579): the pinned batch warning kept, the model real (gROOT's lists, gDirectory, adds), Browse draws onto the browser's pad, and the window renders as a Qt tree+pad PNG or HTML page."
tags: [tbrowser, gui, pyroot, rendering, widgets]
created: "2026-12-01T09:47:20.015Z"
updated: "2026-12-01T09:47:20.015Z"
---
`TBrowser` is fully implemented now (`7ce2a579`): ROOT's own batch behaviour, grown to the whole contract. The decision that shaped it: **keep ROOT's batch warning word for word** — `roottest/root/meta/tclass/execBrowseNonAccessibleType.ref` pins it, and real ROOT prints it in batch however functional the browser behind it is — and build everything behind it. The model reads `gROOT`'s canvases, files and functions and the directory's list and keys plus what was added with names and checkboxes; `Browse` descends a folder and gives anything drawable its default action, which draws it onto a pad of the browser's own; the window it cannot show renders offscreen instead — a Qt `QTreeWidget` of the entries beside the browsed pad, or a self-contained HTML page — both through the gui engine, so a browser is drawn like any recorded widget.

```bash
# the end-to-end: a histogram browsed, drawn, and the window rendered both ways
h = R.TH1F("h", "a gaussian", 64, -4, 4); h.FillRandom("gaus", 5000)
b = R.TBrowser("mybrowser", h, "My Browser")     # the pinned warning, then the model
b.Browse(h)                                      # drawn onto the browser's pad
b.Render("/tmp/browser.png", "qt")               # 18-20 KB: tree + pad window
b.Show()                                         # a self-contained HTML page with the pad embedded
```

```mermaid
flowchart TD
    A["TBrowser(): ROOT's batch warning, kept - the ref pins it"] --> B["model: gROOT's lists + gDirectory + adds"]
    B --> C["Browse: folder descends, drawable draws onto the pad"]
    C --> D["window: QTreeWidget of entries + the pad, or HTML"]
    D --> E["both through the gui engine, as recorded widgets are"]
```

## What bit, for the next window

- The browser node **carries a canvas and children**: `gui.qt._build` made it a pad label and silently dropped the tree, because the canvas takes precedence over the kind. A composite needs its own branch — `_browser_window` builds the tree and the pad side by side.
- `TBrowser.Browse(obj, oneLevel)` **shadows `TObject::Browse(browser)`** exactly as the C++ overloads do; mypy calls it an incompatible override, so the shadow is marked `# type: ignore[override]` with the class kept to the oracle's method list.
- The old stub's absence was pinned in `test_pyroot_views3d.py` (`repr == "<TBrowser in batch>"`, `not hasattr(GetBrowserImp)`) — the pin documented the stub, not ROOT; the updated test keeps the word-for-word warning and pins the grown contract instead.
- An added entry **also appears from the directory's list** — twice, as ROOT's panel does (Browser items plus Memory); assert `count == 2`, not 1.
