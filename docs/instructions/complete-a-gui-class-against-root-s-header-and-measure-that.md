---
title: "Complete a GUI class against ROOT's header, and measure that separately from tutorials"
kind: "instruction"
summary: "A tutorial says which names a class needs and its header says which it has — finishing the whole surface of TGHtml/TGSpeedo/TGImageMap/TRecorder moved the tutorial count by zero, so measure the two separately."
tags: [gui, root-headers, tutorials, tgimagemap, tghhtml, coverage]
created: "2026-11-29T14:47:59.016Z"
updated: "2026-11-29T14:47:59.016Z"
---
A tutorial tells you which names a class must have; ROOT's header tells you which names it *does* have. Both matter, and they are different jobs. On 2026-11-29 I finished the whole public surface of `TGHtml`, `TGSpeedo`, `TGImageMap` and `TRecorder` — every method `~/.local/root-oracle/include/<Class>.h` declares — and the tutorial count did not move: 16 of 34 before, 16 of 34 after. Each of those tutorials stops on some *other* widget (`CPUMeter.C` on the shaped window's picture accessors, the rest on names in `docs/instructions/expand-the-gui-one-row-of-names-per-commit-with-coverage.md`).

```mermaid
flowchart LR
    A["ROOT's header<br/>~/.local/root-oracle/include/X.h"] --> B["every public method"]
    C["the tutorial that uses X"] --> D["the names it calls"]
    B --> E["class complete<br/>(coverage gate)"]
    D --> F["tutorial passes<br/>(folder count)"]
    E -.->|"no effect"| F
```

## How to read the surface

```bash
cd ~/.local/root-oracle/include
sed -n '/^public:/,/^protected:/p' TGSpeedo.h    # what a macro can call
rg -n 'class TGRegion' -A 80 TGImageMap.h        # several classes per header
```

`TGImageMap.h` holds `TGRegion`, `TGRegionWithId` and `TGImageMap`; `TGHtml.h` holds a dozen element classes before the widget. A header's method count is not the widget's.

## What the four turned out to be

- `TGRegion` is a **region**, not an outline: `Unite`, `Intersect`, `Subtract`, `Eor`, `Contains`, `GetDimension`. Modelling it as the set of pixels its outline encloses makes those exact; a vertex list does not.
- `TGSpeedo` is mostly *state* — value, odometer, peak, mean, three threshold lamps, two label pairs — and the dial itself is a picture.
- `TRecorder` is a recording of typed events with kinds (`kCmdEvent`, `kGuiEvent`, `kExtraEvent`), replayed in order.
- `TGHtml` is an **HTML engine**; a Qt browser replaces its engine hooks (`ItemLayout`, `ProcessToken`, `FormCreate`, `LoadImage`), so those answer what ROOT's own would.

## How to tell it worked

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q tests/test_pyroot_gui_*.py \
  --cov=xrdroot.pyroot.gui --cov-branch      # 100 %, 2438 statements, 218 tests
```
