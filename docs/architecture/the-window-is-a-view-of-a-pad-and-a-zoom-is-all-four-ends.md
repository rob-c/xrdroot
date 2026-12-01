---
title: "The window is a view of a pad, and a zoom writes all four ends"
kind: "architecture"
summary: "CanvasWindow paints canvas.render's own bytes of a pad and writes edits to the pad's members; a range edit must set all four fUx/fUy ends or the rasteriser silently ignores it."
tags: [gui, canvas, window, pad, fuxmin, rangeslider, coverage, menu-slots]
created: "2026-11-30T20:32:44.460Z"
updated: "2026-11-30T20:32:44.460Z"
---
The stage-2 window in `docs/architecture/how-xrdroot-renders-and-what-plotly-and-qt-could-add.md` is literal: "`QMainWindow` + CanvasView painting `canvas.render(...)`; menu-driven range/log edits write to the pad". The shape that satisfies it — and the acceptance "saving a PNG and comparing with batch" — is a window that owns no renderer at all: `CanvasWindow(pad)` paints the pad's own `SaveAs` bytes, and every edit writes the pad's members. A window picture is then byte-identical to the batch picture of the same pad, which `tests/test_gui_and_html.py::test_the_window_edits_the_pad_and_saves_what_the_batch_saves` asserts at SSIM 1.0.

```text
CanvasWindow(pad)          pad = a pyroot TCanvas/TPad (.members, SetLogy),
                           an engine canvas.model.Pad (.members, .frame, save_as),
                           or the members dict itself (canvas.render wraps it)
set_log(axis, on)          → pad.SetLogy(int(on)), else members["fLogy"] = int(on)
set_range(axis, (lo, hi))  → pad.SetUxmin(lo)/SetUxmax(hi), else members writes
save(path)                 → pad.SaveAs / pad.save_as / canvas.render — the batch path
```

## The pad's frame is all four ends or none

`canvas/frame.py:331` takes the stored frame only when the pad is *painted*, and `_usable` (frame.py:336) rejects it unless **all four** `fUxmin..fUymax` are set and distinct. Writing only `fUxmin`/`fUxmax` — the obvious first move for an x-zoom — leaves `fUymin == fUymax == 0.0`, the frame counts as "a range never set", and the zoom is **silently ignored** (two renders compare at SSIM 1.0). So `set_range` also writes the other axis's ends as they stand: `GetU*` on a pyroot pad (computed), `.frame` on an engine pad, the members' own values otherwise. On a logarithmic axis the stored ends are **powers of ten** (`canvas/model.py`'s `frame`), so a caller zooming a log axis passes decades.

## ROOT parity that fell out of it

`TPad` had `GetUxmin/GetUymin/GetUxmax/GetUymax` but not the setters — a translated macro calling `c1->SetUxmin(...)` hit "ROOT's TCanvas has SetUxmin; xrdroot.pyroot's does not yet". `pyroot/graphics/pads.py` now has all four `SetU*` writing the members the rasteriser reads.

## The coverage gate does not run itself

The window first landed (9e2fe17a, 3495d76b) with `gui/window.py` at **97 %** — the menu-click slots (`_toggle`'s `flip`, `_save_clicked`) only run on a click — and `withplotly._triangles` and the `gui/__init__` lazy arms had no covering test at all: the suite subsets that ran were green, so nobody noticed the gate was red. The tests that close it drive the slots directly: `_toggle("y")()`, `_range_edit("x")()` with `QInputDialog.getText` monkeypatched (`staticmethod(lambda *_a, _answer=answer, **_k: _answer)` — bind the loop variable), `_save_clicked()` under `monkeypatch.chdir(tmp_path)`, and one test walking every `__getattr__` arm of `xrdroot.gui`. A Qt menu slot needs a test that calls it; a click is not coverage.
