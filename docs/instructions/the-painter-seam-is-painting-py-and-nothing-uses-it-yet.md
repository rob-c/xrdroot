---
title: "The painter seam is painting.py, and nothing uses it yet"
kind: "instruction"
summary: "Step 1 of drawing through painters landed as src/xrdroot/painting.py (painter_for/register, paint protocol, 3 tests) and nothing imports it yet; steps 2-4 follow in that order."
tags: [painting, painter, canvas, architecture, step-1]
created: "2026-11-29T20:24:53.373Z"
updated: "2026-11-29T20:24:53.373Z"
---
`src/xrdroot/painting.py` is the painter seam: `painter_for(primitive)` finds the painter registered for a class, and `register(classname, painter)` is how a class gets one, with every painter answering `paint(pad, primitive, option)`. It is step 1 of drawing through painters as ROOT does, and it changes nothing that runs — no drawing path uses it yet.

```bash
python -c "
from xrdroot.painting import Painter, painter_for, register
class P:
    def paint(self, pad, primitive, option=''): return option
register('TH1F', P())
print(painter_for('TH1F'))            # the painter
print(painter_for('TNotAPrimitive'))  # None
print(isinstance(P(), Painter))       # True - the protocol is runtime_checkable
"
pytest -q tests/test_painting.py      # 3 passed
rg -n "xrdroot.painting" pyproject.toml   # it is listed under [tool.xrdroot.components.ownership.core].modules
```

```mermaid
flowchart LR
    A["painter_for(primitive)"] --> B{"registered under its class name?"}
    B -->|yes| C["that painter's paint(pad, primitive, option)"]
    B -->|no| D["None - caller keeps today's draw.py path"]
    E["register(classname, painter)"] --> B
```

## What step 1 deliberately does not do

Nothing imports it. `src/xrdroot/draw.py` still reads the option string itself and `src/xrdroot/canvas/` still rasterises; steps 2–4 of `docs/decisions/drawing-goes-through-a-painter-interface-not-a-wrapper.md` (@commit:30dc6a7b) move `THistPainter` onto it, make `TPad::Draw` prefer a registered painter while keeping the old path as a fallback, and only then delete the fallback.

## The registration order that keeps the suite green

| step | commit shape | proof |
|---|---|---|
| 1 | the seam alone (`f495f0a2`) | `pytest -q tests/test_painting.py`, TOTAL 100 % |
| 2 | `THistPainter` delegating to `canvas/`, exported and unused | `tests/test_pyroot_graphics_gaps.py` |
| 3 | `TPad::Draw` prefers a painter, falls back | `tests/test_canvas_draw.py` plus the full suite |

An entry in `src/xrdroot/pyroot/graphics/__init__.py`'s `__all__` is added one line at a time — see `docs/gotchas/edit-one-line-of-the-graphics-all-list-never-regenerate-it.md` (@commit:8c29b88a) — and new classes go at the end of their module, never in the middle of another class's body (`docs/gotchas/a-class-inserted-inside-another-class-body-truncates-it.md`, @commit:bfec0218).
