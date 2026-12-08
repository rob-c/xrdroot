---
title: "A click-only widget is recorded, not refused"
kind: "instruction"
summary: "TControlBar/TSlider are recording objects (AddButton/SetRange/SetButtonWidth, Show/Draw no-ops) and gROOT.SaveContext is a no-op, so demos.C and geom/geodemo.C pass against ROOT; never refuse a widget a batch run never clicks."
tags: [gui, widgets, tcontrolbar, tslider, tutorials]
created: "2026-11-29T12:02:36.117Z"
updated: "2026-12-08T20:10:00.000Z"
---
A macro **builds** a `TControlBar` or a `TSlider`, and a batch run never shows or clicks it, so recording the buttons and the range is enough for the macro's real work to run and be compared against ROOT. That is what `src/xrdroot/pyroot/graphics/widgets.py` does, and `tutorials/demos.C` and `tutorials/geom/geodemo.C` pass against ROOT's own output because of it.

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 2 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out DIR \
  --only demos.C --only geom/geodemo.C
rg -n "TControlBar|TSlider" src/xrdroot/pyroot/graphics/widgets.py tests/test_canvas_draw.py
```

```mermaid
flowchart LR
    A["macro builds a TControlBar"] --> B{"does batch ever show or click it?"}
    B -->|no| C["record its buttons; Show/Hide/Draw do nothing"]
    C --> D["macro's physics runs and compares with ROOT"]
    B -->|"yes, an interactive session"| E["out of scope: this is a picture renderer"]
```

## What the implementation is, and what it unlocks

`TControlBar(orientation, title, x, y)` with `AddButton(label, action, hint)`, `AddSeparator`, `SetButtonWidth`, `Show`, `Hide`, `Draw`; `TSlider(name, title, x1, y1, x2, y2, option)` with `SetRange`, `GetPosition`, `GetMinimum`, `GetMaximum`, `SetFillColor`, `Draw`; and `gROOT.SaveContext()`, which `demos.C` and `geodemo.C` both call after `bar->Show()`. ROOT's own `root -b -q` writes no file and prints nothing for `SaveContext` - cling's saved context is what a session that comes back to it restores - so `TROOT.SaveContext` there is a documented no-op, and it is the last thing standing between either macro and PASS.

## What it is not

The widget itself is not refused and the drawing is not faked: a bar or a slider has no window to live in here, so `Show`, `Hide` and `Draw` do nothing rather than pretend. A macro that only constructs one is a macro whose *analysis* matters to the suite.

## The rule

A widget that exists only to be clicked is **not** a reason to refuse a macro: construct it, record its state, draw nothing — which is exactly what ROOT does in batch. Refusing costs five tutorials; recording costs sixty lines.
