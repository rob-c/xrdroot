---
title: "ROOT.TFitPanel is the graphics one; the fitters_extra copy is shadowed"
kind: "gotcha"
summary: "ROOT.TFitPanel is graphics/guinames' class — the fitters_extra one is shadowed and unreachable through the namespace; and SetModel with one arg silently clears the function."
tags: [pyroot, tfitpanel, guinames, shadowing, families, fit-panel]
created: "2026-11-30T23:27:14.602Z"
updated: "2026-11-30T23:27:14.602Z"
---
`ROOT.TFitPanel` resolves to **`xrdroot.pyroot.graphics.guinames.TFitPanel`**, not the one in `core/fitters_extra.py`: both modules export a class of that name into the one ROOT namespace, and the graphics families are gathered after the core families, so graphics wins. The `fitters_extra` panel is therefore shadowed — its class still exists and its direct-import tests still pass, but no `ROOT.TFitPanel` call can ever reach it.

```text
core/fitters_extra.py ──FAMILIES──┐
                                  ├─→ ROOT.TFitPanel = guinames' (graphics gathered last)
graphics/guinames.py ──__all__───┘         fitters_extra's: shadowed, importable, dead
```

## Why the live one is the right one

The graphics panel is the richer of the two — `SetModel`/`SetFitFunction`/`PerformFit`/`GetFitResult` beside `SetOptions` — so the shadowing direction is the one wanted. Removing the dead duplicate is a migration, not a deletion: it is registered through the core `FAMILIES` tuple in `src/xrdroot/pyroot/core/__init__.py`, and its tests in `tests/test_pyfumili_and_fitters.py` import it directly — both move together or neither does. The live one is tested at 100 % line and branch in `tests/test_pyroot_guinames.py`, which never imports the shadowed class. A fresh clone grepping `TFitPanel` finds two and must know which is live: `python -c "import xrdroot.pyroot as R; print(R.TFitPanel.__module__)"`.

## The trap while testing it

`TFitPanel.SetModel(model, function=None)` **overwrites the function even when the argument is left out** — calling `SetFitFunction` first and then `SetModel` with one argument silently unsets the function, and the next `PerformFit` returns None. Model first, then function, or pass both to `SetModel`.
