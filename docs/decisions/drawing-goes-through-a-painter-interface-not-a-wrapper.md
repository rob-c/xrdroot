---
title: "Drawing goes through a painter interface, not a wrapper"
kind: "decision"
summary: "Chosen: route every drawing path through a painter interface like ROOT's, starting with a no-behaviour-change commit (painting.py protocol + THistPainter + TPad fallback), not 362 delegating wrapper methods."
tags: [painting, architecture, histpainter, canvas, decision]
created: "2026-11-29T20:11:38.128Z"
updated: "2026-11-29T20:11:38.128Z"
---
Drawing goes through a painter interface, the way ROOT does it: a pad asks a painter for a primitive's pixels instead of xrdroot's draw code reading the option string itself. This was chosen over wrapping the existing renderer, so that `THistPainter`, `TGraphPainter` and `TGraph2DPainter` are the real drawing path rather than 362 delegating names.

```bash
rg -n "def draw|option" src/xrdroot/draw.py | head          # the option string is read here today
ls src/xrdroot/canvas/ | head                              # and the rasteriser here
python -m pytest -q tests/test_canvas_draw.py tests/test_pyroot_graphics_gaps.py   # the guard pair
```

```mermaid
flowchart LR
    A["TPad.Draw(prim, option)"] --> B["painter for prim's classname"]
    B --> C["THistPainter.PaintHIST/COLZ/..."]
    B --> D["TGraphPainter.PaintAP/C/P/..."]
    C --> E["canvas/ rasteriser (unchanged)"]
    D --> E
    F["src/xrdroot/draw.py option parsing"] -.->|"replaced by"| B
```

## The first commit, and why it is the first

No behaviour change: introduce the interface and route **one** path through it, with the peninsula left standing for everything else.

1. `src/xrdroot/painting.py` (core component): a `Painter` protocol with `paint(pad, primitive, option) -> Any`, a registry `painter_for(classname)` and a `register(classname, painter)` — the same shape as ROOT's `TVirtualHistPainter`, minus the C++.
2. `pyroot/graphics/painters/`: `THistPainter` first, its methods delegating to the existing `canvas` calls; `Paint()` dispatches on the option string exactly where `draw.py` does today.
3. `TPad::Draw` calls `painter_for(...)` when a painter is registered and falls back to today's `draw.py` path otherwise — so the 15 000-test suite stays green while the new path is proven.

## Why not wrap

Wrapping gives the names in an afternoon and leaves two ways to draw a histogram forever: the one that runs and the one a macro calls. ROOT has exactly one, and the painter is it. The 362 methods are cheap to write once the interface exists and expensive to write twice.
