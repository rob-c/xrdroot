---
title: "A failing test is guilty until the untouched tree clears it"
kind: "gotcha"
summary: "Making TControlBar/TSlider recording fails test_pyroot_views3d.py in four places, not two: stash the change and rerun to tell (13 passed untouched vs 4 failed with it), then update the whole refusal list."
tags: [testing, widgets, stash, views3d, gui]
created: "2026-11-29T14:34:30.289Z"
updated: "2026-11-29T14:34:30.289Z"
---
Making `TControlBar` and `TSlider` recording objects breaks `tests/test_pyroot_views3d.py` in **four** places, not the two it looks like, and the way to tell is to stash the change and rerun the file: the untouched tree reports **13 passed**, the same file with the widgets recording reports **4 failed, 9 passed**. A wrong "those failures were pre-existing" conclusion costs the next person a hunt in the wrong file.

```bash
pytest -q tests/test_pyroot_views3d.py          # untouched tree: 13 passed
# …with src/xrdroot/pyroot/graphics/widgets.py replaced by recording classes, and the two
# obvious parameters removed from test_a_widget_that_is_only_interaction_is_refused:  4 failed, 9 passed
git stash -q -u && pytest -q tests/test_pyroot_views3d.py && git stash pop -q   # the check that decides it
```

```mermaid
flowchart LR
    A["widgets recording"] --> B["tests/test_pyroot_views3d.py"]
    B --> C{"stash and rerun"}
    C -->|"13 passed untouched"| D["the change caused the 4 failures"]
    C -->|"also 4 failed"| E["genuinely pre-existing"]
    D --> F["update the whole refusal list, not two entries"]
```

## The rule

A failing test after a change is **guilty until the untouched tree proves it innocent**: `git stash -q -u && pytest … && git stash pop -q` is three commands and settles it. Here it showed the opposite of what the first reading suggested — the shared refusal helper in that file lists more widgets than the two whose parameters were removed, so the update has to cover the whole list in one edit.

## What the widgets change is worth

Five tutorials go `UNSUPPORTED → PASS` against ROOT's output once `geodemo.C`, `csgdemo.C`, `gldemos.C`, `hist007_TH1_liveupdate.C` and `hsumTimer.C` can build their bars and sliders: the recording shape is `AddButton`/`AddSeparator`/`Show`/`Hide`/`Draw` doing nothing and `SetRange`/`GetPosition`/`GetMinimum`/`GetMaximum`/`SetFillColor` keeping the value, which is what ROOT itself does in batch.
