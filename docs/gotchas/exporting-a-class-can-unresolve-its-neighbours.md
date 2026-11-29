---
title: "Exporting a class can unresolve its neighbours"
kind: "gotcha"
summary: "Adding widget exports to pyroot/graphics/__init__.py made ROOT.TButton and ROOT.TBrowser stop resolving, so the fourth test failure is in the export list, not in the test file."
tags: [pyroot, exports, widgets, tests, gui]
created: "2026-11-29T14:58:43.298Z"
updated: "2026-11-29T14:58:43.298Z"
---
Exporting the widget classes from `src/xrdroot/pyroot/graphics/__init__.py` made `ROOT.TButton` and `ROOT.TBrowser` stop resolving, and the two tests that hit it are not about the widgets at all — so the file to inspect is the export list, not the test file.

```bash
grep -n "TControlBar\|TSlider\|_interactive" tests/test_pyroot_views3d.py    # only lines 110-111
# with the widgets in place, before touching any test:
python -c "import xrdroot.pyroot as R; print(hasattr(R,'TButton'), hasattr(R,'TBrowser'), hasattr(R,'TControlBar'))"
pytest -q tests/test_pyroot_views3d.py     # clean tree: 13 passed; with the widgets: 4 failed, 9 passed
```

```mermaid
flowchart LR
    A["recording TControlBar/TSlider exported"] --> B{"TButton / TBrowser still resolve?"}
    B -->|"no"| C["the __init__ splice broke name resolution for its neighbours"]
    B -->|"yes"| D["then only the two-widget parametrisation needs updating"]
    C --> E["fix the import line and the __all__ list, not the tests"]
```

## What the fourth failure looked like, and what it was not

With the widgets recording, `tests/test_pyroot_views3d.py` reported four failures. Two are the parametrisation at lines 110–111 (`("TControlBar", "window of buttons")`, `("TSlider", "slider waiting to be dragged")`). The other two were `test_a_button_is_a_raised_pad_with_its_title_and_its_method` and `test_a_browser_opens_nothing_in_batch_and_says_so`, both failing with `ROOT has TButton` / `ROOT has TBrowser; xrdroot.pyroot does not yet` — names that resolve on the untouched tree. Nothing in the test file mentions `TButton`'s or `TBrowser`'s registration, so the export edit in `graphics/__init__.py` is the suspect: a `from .widgets import …` line and an `__all__` splice added in the wrong place can shadow or truncate what the package re-exports.

## The order that avoids the same afternoon twice

1. Add the widgets **without** touching `graphics/__init__.py`'s existing lines — append the import at the end of the imports and add the two names at the end of `__all__`, then check `hasattr` for `TButton`, `TBrowser` and `TControlBar` in one command.
2. Only then update the two-widget parametrisation.
3. `pytest -q tests/test_pyroot_views3d.py` must read 13 passed before the gate; the five tutorials (`geodemo.C`, `csgdemo.C`, `gldemos.C`, `hist007_TH1_liveupdate.C`, `hsumTimer.C`) are the payoff.
