---
title: "TButton and TBrowser are registered dynamically"
kind: "discovery"
summary: "TButton/TBrowser are not defined in pyroot/__init__.py or graphics/__init__.py, so exporting widgets there makes them vanish; run `grep -rn \"TButton\" src/xrdroot/pyroot/` first."
tags: [pyroot, exports, widgets, tbutton, tbrowser]
created: "2026-11-29T15:19:18.397Z"
updated: "2026-11-29T15:19:18.397Z"
---
`TButton` and `TBrowser` are not defined anywhere in `src/xrdroot/pyroot/__init__.py` or `src/xrdroot/pyroot/graphics/__init__.py` — they are registered dynamically — so adding a widget export to `graphics/__init__.py` makes them vanish, and the fix is to find the dynamic source before editing that file, not to rearrange the export line.

```bash
grep -rn "TButton" src/xrdroot/pyroot/ | head          # the first command of the next attempt
python -c "import xrdroot.pyroot as R; print(hasattr(R,'TButton'), hasattr(R,'TBrowser'), hasattr(R,'TControlBar'))"
# with widgets exported from graphics: False False True
python -c "import xrdroot.pyroot.graphics as G; print(hasattr(G,'TButton'))"   # False
```

```mermaid
flowchart LR
    A["widgets exported from graphics/__init__.py"] --> B["hasattr(graphics,'TButton')"]
    B -->|"False"| C["the name was never registered: it is dynamic"]
    C --> D["grep -rn TButton src/xrdroot/pyroot/"]
    D --> E["export from there, not from graphics/__init__.py"]
```

## What falsified the earlier recipe

The previous attempt appended, rather than spliced, the export and still got `TButton False, TBrowser False, TControlBar True, TSlider True`. That rules out the splice theory: the two older names were never in `graphics/__init__.py` to begin with. Importing `graphics.widgets` (which pulls `..core.objects`) disturbs whatever builds them — most likely a lazy name→module map or a `SUBMODULES` scan that the new module changes the shape of. The `grep` above is what tells you which, and it is one command.

## The widget code itself is not the problem

The recording classes are measured: `AddButton`/`AddSeparator`/`Show`/`Hide`/`Draw` do nothing, `SetRange`/`GetPosition`/`GetMinimum`/`GetMaximum`/`SetFillColor` keep the value, and with them in place `geom/geodemo.C`, `visualisation/geom/csgdemo.C`, `visualisation/gl/gldemos.C`, `hist/hist007_TH1_liveupdate.C` and `legacy/hist/hsumTimer.C` pass where they are `UNSUPPORTED` without. The guard to keep green is `pytest -q tests/test_pyroot_views3d.py tests/test_canvas_draw.py` at **131 passed**.
