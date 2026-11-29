---
title: "A click-only widget is recorded, not refused"
kind: "instruction"
summary: "TControlBar/TSlider should be recording objects (AddButton/SetRange, Show/Draw no-ops) rather than refused refusals: five tutorials pass against ROOT once they are, and landing needs four small edits plus the gate."
tags: [gui, widgets, tcontrolbar, tslider, tutorials]
created: "2026-11-29T12:02:36.117Z"
updated: "2026-11-29T12:02:36.117Z"
---
`TControlBar` and `TSlider` are refused today (`src/xrdroot/pyroot/graphics/widgets.py:73` raises *"TControlBar is a window of buttons waiting to be pressed …"*), and that refusal is wrong for these two: a macro **builds** them, and a batch run never shows or clicks them, so recording the buttons and the range is enough for the macro's real work to run and compare against ROOT. Done that way, five tutorials pass.

```bash
python -c "import xrdroot.pyroot as R; R.TControlBar()"      # today: UnsupportedFeatureError
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 1 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out DIR --only geom/geodemo.C
rg -n "TControlBar|TSlider" src/xrdroot/pyroot/graphics/widgets.py tests/test_pyroot_views3d.py
```

```mermaid
flowchart LR
    A["macro builds a TControlBar"] --> B{"does batch ever show or click it?"}
    B -->|no| C["record its buttons; Show/Hide/Draw do nothing"]
    C --> D["macro's physics runs and compares with ROOT"]
    B -->|"yes, an interactive session"| E["out of scope: this is a picture renderer"]
```

## What the implementation is, and what it unlocks

`TControlBar(orientation, title, x, y)` with `AddButton(label, action, hint)`, `AddSeparator`, `Show`, `Hide`, `Draw`; `TSlider(name, title, x1, y1, x2, y2, option)` with `SetRange`, `GetPosition`, `GetMinimum`, `GetMaximum`, `SetFillColor`, `Draw`; and `gROOT.SaveContext()`, which geodemo calls after `bar->Show()`. With those, **`geom/geodemo.C`, `visualisation/geom/csgdemo.C`, `visualisation/gl/gldemos.C`, `hist/hist007_TH1_liveupdate.C` and `legacy/hist/hsumTimer.C` go `UNSUPPORTED → PASS`** against ROOT's own output.

## Why it is not in the tree

The working version was written and verified, then lost in a cleanup revert; the committed file is the refusal stub. Landing it needs four small edits and one gate run: replace the stub, export both names from `pyroot/graphics/__init__.py`, drop the two `test_pyroot_views3d.py` parameters that assert the refusals (`("TControlBar", "window of buttons")`, `("TSlider", "slider waiting to be dragged")`), and call `GetMinimum`/`GetMaximum` in a test so the module is fully covered. The other two failures in that file (`TButton`, `TBrowser`) fail on a clean tree too and are unrelated.

## The rule

A widget that exists only to be clicked is **not** a reason to refuse a macro: construct it, record its state, draw nothing — which is exactly what ROOT does in batch. Refusing costs five tutorials; recording costs sixty lines.
