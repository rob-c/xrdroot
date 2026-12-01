---
title: "Guard a widget change with two test files and 131 passed"
kind: "instruction"
summary: "Run `pytest tests/test_pyroot_views3d.py tests/test_canvas_draw.py` for any widget change: 131 passed is the guard, and fewer means the export splice or the refusal parametrisation, not the classes."
tags: [testing, widgets, pytest, exports, gui]
created: "2026-11-29T15:11:14.086Z"
updated: "2026-11-29T15:11:14.086Z"
---
The guard for any change to `TControlBar`/`TSlider` is two test files run together, and it must read **131 passed** before and after:

```bash
PYTHONPATH=$PWD/src pytest -q -p no:cacheprovider tests/test_pyroot_views3d.py tests/test_canvas_draw.py
# 131 passed
```

```mermaid
flowchart LR
    A["widget change"] --> B["pytest tests/test_pyroot_views3d.py tests/test_canvas_draw.py"]
    B -->|131 passed| C["safe to gate"]
    B -->|"fewer"| D["the export or the parametrisation broke a neighbour"]
```

## Why these two files, and what each catches

`tests/test_pyroot_views3d.py` holds the refusal parametrisation at lines 110–111 (`("TControlBar", "window of buttons")`, `("TSlider", "slider waiting to be dragged")`) **and** the two tests that silently depend on `ROOT.TButton` and `ROOT.TBrowser` resolving — those are the ones that failed when the widget export was spliced badly into `src/xrdroot/pyroot/graphics/__init__.py`, and they look unrelated to widgets while being caused by them. `tests/test_canvas_draw.py` is where a recording-widget test belongs, since it already imports `xrdroot.pyroot as ROOT` and draws pads.

## The three checks that pin it down

| check | expected |
|---|---|
| `python -c "import xrdroot.pyroot as R; print(hasattr(R,'TButton'), hasattr(R,'TBrowser'), hasattr(R,'TControlBar'))"` | all three after the export |
| `pytest -q tests/test_pyroot_views3d.py` | 13 on the untouched tree; the same 13 with the widgets once the two params are gone |
| `pytest -q tests/test_pyroot_views3d.py tests/test_canvas_draw.py` | **131 passed** |

A smaller number than 131 means the export splice or the parametrisation, not the widget classes: the classes themselves were measured against five tutorials (`geodemo.C`, `csgdemo.C`, `gldemos.C`, `hist007_TH1_liveupdate.C`, `hsumTimer.C`), which pass with them recording and are `UNSUPPORTED` without.
