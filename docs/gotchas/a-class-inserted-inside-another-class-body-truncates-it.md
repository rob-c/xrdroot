---
title: "A class inserted inside another class body truncates it"
kind: "gotcha"
summary: "Writing a new class before a method of an existing one ends that class there — TGaxis lost SetTitleColor and 25 tests failed; append new classes at the end of the module."
tags: [graphics, python, tpaletteaxis, tgaxis, mistake]
created: "2026-11-29T18:59:32.495Z"
updated: "2026-11-29T18:59:32.495Z"
---
`TPaletteAxis` is implemented — ROOT's colour bar beside a `COLZ` histogram, a `TGaxis` graduated over the histogram's z range — and the reason it fought back twice is worth keeping: inserting a new class **inside** another class's body silently truncates that class.

```bash
python -c "
import xrdroot.pyroot as R
h = R.TH2F('h','h',4,0,4,4,0,4); h.SetBinContent(1,1,5.0)
p = R.TPaletteAxis(4.05,-15,4.5,15,h)
print(p.ClassName(), p.GetHmin(), p.GetHmax())      # TPaletteAxis 0.0 5.0
p.SetHistogram(h); print(p.GetHmax())
"
pytest -q tests/test_pyroot_palette_axis.py tests/test_pyroot_graphics_gaps.py
```

```mermaid
flowchart LR
    A["new class inserted at TGaxis._graduate_by"] --> B["TGaxis ends there"]
    B --> C["SetTitleColor & the rest lost"]
    C --> D["ROOT.TGaxis raises 'does not yet' in 25 tests"]
    E["class appended at end of text.py"] --> F["TGaxis intact, TPaletteAxis exported"]
```

## The trap, exactly

`src/xrdroot/pyroot/graphics/text.py` holds `class TGaxis` with `_graduate_by` as one of its methods. Writing the new class *before* that method — at module indentation, in the middle of the class body — ends `TGaxis` at that point, so every method defined after it disappears. The symptom did not look like that at all: the suite reported **25 failures** whose first line was `AttributeError: ROOT's TGaxis has SetTitleColor; xrdroot.pyroot's does not yet`, i.e. it read as an export problem. Appending the class at the **end of the file** fixed it with no other change.

## What landed (`0a989ac1`)

| | |
|---|---|
| class | `TPaletteAxis(TGaxis)` in `graphics/text.py`, exported through `graphics/__init__.py`'s `__all__` (one line added next to `"TGaxis"`) |
| API | ROOT's ctor `TPaletteAxis(x1, y1, x2, y2, hist)`, `GetHistogram`, `SetHistogram` (re-graduates), `GetHmin`, `GetHmax` |
| range | `hist.GetMinimum()`/`GetMaximum()`, widened when the histogram is flat |
| tests | `tests/test_pyroot_palette_axis.py`, 5 tests |
| gate | part 1 **15 192 passed**, part 2 44 passed, TOTAL 100 %, ruff, mypy (1079 files), maintainability (35 971 functions), components (0 undeclared) |

## Still not implemented, with evidence

`THistPainter` (154 methods), `TGraphPainter` (112), `TGraph2DPainter` (90), `THistRenderingRegion` (3), `Hoption_t`/`Hparam_t` (3 each) — **named by zero tutorials, zero roottest files and zero files in root-oracle/test**. `TPaletteAxis` was named by 11 tutorials and is now the one that exists.
