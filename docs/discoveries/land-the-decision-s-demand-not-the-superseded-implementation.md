---
title: "Land the decision's demand, not the superseded implementation"
kind: "discovery"
summary: "The decision completed on main's architecture: the painter renders by any backend, and the gui shows the deep pad's turning page beside its untouched raster. Plus the fromlist trick for faking a missing submodule."
tags: [unification, painter, gui, plotly, web-engine, fromlist, landing, main]
created: "2026-12-01T09:38:11.484Z"
updated: "2026-12-01T09:38:11.484Z"
---
The four-paths decision is done on main twice over: rows 1 and 3 landed by cherry-pick (`2884e02e`, `c437b8b8`), and now rows 2 and 4's *substance* landed against the architecture main built for itself. The lesson of the second landing: when a branch's implementation of a decision was superseded, land the decision's *demand* against the architecture that replaced the implementation, not the implementation.

```text
the painter (row 2's demand):                    the gui (row 4's demand):
THistPainter.paint(pad, prim, opt, backend=…)     a pad drawn LEGO/SURF/ISO
  no backend  → prim.Draw(opt)   (unchanged)        gui/pads.deep(pad)  → True
  backend="plotly"/"bokeh"/…                      the HTML page  → embeds pads.page()
    → picture(prim._xrd, opt) by that backend      the live window → SetRendering("auto")
      one conversion, every renderer                 QWebEngineView shows the turning page;
                                                     the raster stays the default, untouched
```

Row 2: main's painter interface (`THistPainter.paint(pad, primitive, option)`) delegated to `primitive.Draw(option)` — matplotlib's pixels, one renderer. The demand is now the painter's own ability (`a57839c1`): with a backend named, the primitive's engine object — the `_xrd` it holds, the same `xrdroot.plot.picture` every backend draws — is rendered by that backend. Row 4: main's gui engine carried the pad as a `QLabel` pixmap (Qt) and a `data:` URL (HTML) — the flat raster, which *skips* exactly the `LEGO`/`SURF`/`ISO` data with a warning. The demand landed as three pieces: `gui/pads.py` (`87e2dacf`) reads what a pad drew through its own `primitives` and each object's `_xrd` — never importing the layer that built them — and builds the pad's data as plotly's page; the HTML backend embeds that page where it embedded the flat shadow (`7c7ba575`); the live `CanvasWindow` gains `SetRendering("raster"|"interactive"|"auto")` with the raster untouched as the default (`27c143c3`).

## Two testing lessons worth keeping

`from X import Y` imports the **parent** with Y in the fromlist. Faking the submodule's absence by `monkeypatch.setitem(sys.modules, "X.Y", None)` only works when it was never imported; once the parent's attribute exists, no import is consulted at all. The deterministic blocker keys on the fromlist: raise `ImportError` when the name appears there — that is what the import form actually checks. (`test_the_web_engine_is_absent_where_the_binding_ships_without_it`.)

plotly's own bundle contains the string `data:image/png`, so an assertion that a deep pad's page does not embed the raster must key on the `<img alt="pad">` tag the gui's raster embed is actually marked by, not on the MIME string.

## How it was verified

Every touched module at 100 per cent line and branch: `gui/pads.py` (22/6), `gui/html.py` (37/6), `gui/window.py` (162/34), `pyroot/graphics/painters.py` (25/6). The full suite: zero failures new with the landing and 8 of the baseline's went green; the two worker deaths in the run were the pre-existing node-down phenomenon (pure origin's own runs show 3 and 6 of them). CI on the push fails on exactly the four fit/minuit tests the previous main push failed on — sets extracted and compared, identical; lint and every other job green. The web-engine tests ran three times isolated under `-n 4` with no worker death — the segfault was not theirs.
