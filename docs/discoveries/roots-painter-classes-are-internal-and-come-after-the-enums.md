---
title: "ROOT's painter classes are internal and come after the enums"
kind: "discovery"
summary: "The HistPainter chunk is 526 methods of internal painters (THistPainter 154, TPaletteAxis 170, TGraphPainter 112, TGraph2DPainter 90); do the Hoption_t/Hparam_t enums and TPaletteAxis first."
tags: [painting, histpainter, api-coverage, canvas, roadmap]
created: "2026-11-29T18:41:51.187Z"
updated: "2026-11-29T18:41:51.187Z"
---
The seven missing drawing classes are ROOT's **internal painters**, not user-facing API, so they belong at the end of the drawing work rather than the start: `THistPainter` (154 methods), `TPaletteAxis` (170), `TGraphPainter` (112), `TGraph2DPainter` (90), plus the two enums `Hoption_t`/`Hparam_t` and a 3-method `THistRenderingRegion`. Read the list with the coverage report, not from memory.

```bash
python -c "
import json
d = json.load(open('/Users/rcurrie/.cache/xrdroot-runs/api/api-coverage.json'))
def walk(o):
    if isinstance(o, dict):
        if o.get('library') == 'HistPainter' and 'name' in o: yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
for c in walk(d): print(c['name'], len(c.get('methods', [])))
"
# Hoption_t 3 / Hparam_t 3 / TGraph2DPainter 90 / TGraphPainter 112
# THistPainter 154 / THistRenderingRegion 3 / TPaletteAxis 170
```

```mermaid
flowchart LR
    A["Draw('COLZ')"] --> B["ROOT: THistPainter::PaintColorLevels"]
    B --> C["TVirtualPadPainter rectangles"]
    D["xrdroot: draw.py + canvas/"] --> E["option read directly, no painter objects"]
    B -.->|"to gain the names"| F["wrap the renderer one method per option"]
    C -.->|"or"| G["re-architect onto a painter interface"]
```

## Why the classes are not the first move

`THistPainter::PaintHIST()` is only ever called by the pad's `Draw` machinery. A macro that names one is doing something ROOT-specific; a macro that writes `h.Draw("COLZ")` never sees the class. So the payoff of 526 painter methods is API presence, not behaviour — while the enums and `TPaletteAxis` are named directly by macros (`TH1::kLinear`, `gStyle`, a colour bar on a `COLZ` plot) and are the honest first slice.

## The two routes, and the one to take first

| route | what it means | when |
|---|---|---|
| **wrap** | keep `src/xrdroot/draw.py` and `canvas/`, add ROOT's painter class names as thin objects delegating to it | first: `Hoption_t`, `Hparam_t`, `TPaletteAxis` |
| **re-architect** | route every drawing path through a painter interface, as ROOT does | only if a tutorial calls a painter method by name |

Which one is needed is decided by evidence already in the repository: `tools/tutorials` results show whether any tutorial *names* a painter. Check that before writing 154 methods.
