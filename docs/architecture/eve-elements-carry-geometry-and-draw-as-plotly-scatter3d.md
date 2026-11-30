---
title: "Eve elements carry geometry and draw as a plotly scatter3d page"
kind: "architecture"
summary: "TEve* derive from _Eve with SetV/GetV/SetMainColor/SetLength/SetRadius while TG* keep _Widget, and gui.render_3d writes a plotly scatter3d page needing no GL context."
tags: [eve, plotly, 3d, gui, architecture]
created: "2026-11-30T14:31:20.690Z"
updated: "2026-11-30T14:31:20.690Z"
---
Eve's elements carry a real position once they derive from `_Eve` in `src/xrdroot/pyroot/core/guirecords.py`, and `xrdroot.gui.render_3d` turns a list of them into a plotly `scatter3d` page — a viewer that rotates, zooms and hovers with no GL context and no `$DISPLAY`.

```bash
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R, xrdroot.gui as G
arrow = R.TEveArrow(); arrow.SetV(1, 2, 3); arrow.SetMainColor(2); arrow.SetRadius(0.5)
box = R.TEveBox(); box.SetV(-1, 0, 1)
G.render_3d([arrow, box], '/tmp/eve.html')      # 7 826 bytes, contains scatter3d
print(arrow.GetV(), arrow.GetMainColor())       # (1.0, 2.0, 3.0) 2
print(hasattr(R.TGButton(), 'SetV'))            # False — a button has no place in a scene"
```

```mermaid
flowchart LR
    A["TEveArrow, TEveBox, ..."] --> B["_Eve base: SetV/GetV, SetMainColor, SetLength, SetRadius"]
    B --> C["gui.three_d.render(elements, path)"]
    C --> D["plotly Scatter3d per element, colour from COLORS table"]
    D --> E["self-contained HTML, include_plotlyjs='cdn'"]
    F["TGButton and every TG* name"] --> G["_Widget base only — no SetV, and hasattr says so"]
```

## The base class split that keeps the surface honest

`_widget(name)` picks the base by name: `name.startswith("TEve")` → `_Eve`, otherwise `_Widget`. `_Eve` adds `_v`, `_color`, `_length`, `_radius` and their accessors; `_Widget` does not. So `hasattr(R.TGButton(), "SetV")` is `False` — a GUI widget genuinely has no 3-D position, and a test asserts that rather than leaving the difference to chance.

## The colour table

`three_d.COLORS` maps ROOT's first seven colour indices (`1: black … 7: cyan`) to CSS colours; an index outside them falls back to black rather than raising, which is what ROOT does when a pad has no colour for the index. Marker size is `4 + 2 * radius`, so a `SetRadius(0.5)` arrow is visibly larger than a bare one.

## Both render paths, one package

`gui.render(widget, path)` → PySide6 offscreen PNG or HTML panels; `gui.render_3d(elements, path)` → plotly HTML. Neither imports its toolkit until called; both are dependencies of the kit, so the refusal names `pip install --force-reinstall xrdroot`.
