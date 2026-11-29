---
title: "A painter hook in Drawn.Draw never runs for a histogram"
kind: "gotcha"
summary: "Histograms do not draw through Drawn.Draw (drawn.py:192), so a painter hook added there is dead code that keeps every test green; find the histogram's own Draw first."
tags: [painting, canvas, histograms, coverage, painter]
created: "2026-11-29T21:29:48.098Z"
updated: "2026-11-29T21:29:48.098Z"
---
A histogram's `Draw` does not go through `Drawn.Draw`, so a painter hook added at `src/xrdroot/pyroot/graphics/drawn.py:192` never runs for a `TH1F` — the branch stays uncovered and the test fails silently on the assertion, not on an error. Locate the histogram's own `Draw` before wiring a painter to it.

```bash
rg -n "def Draw" src/xrdroot/hist.py src/xrdroot/pyroot/graphics/*.py | rg -i "hist|th1"
# Drawn.Draw is at pyroot/graphics/drawn.py:192 and ends in draw_hook(self, option) - it is the
# fallback for drawn primitives, not the path a histogram takes.
python -c "
import xrdroot.pyroot as R
h = R.TH1F('h','h',4,0,4); h.Fill(1.5)
print(type(h).__mro__[:4])          # where TH1F's Draw really comes from
"
pytest -q tests/test_pyroot_painters.py --cov=xrdroot.pyroot.graphics.drawn --cov-report=term-missing
```

```mermaid
flowchart TD
    A["h.Draw('HIST')"] --> B{"TH1F's own Draw"}
    B --> C["hist component"]
    D["Drawn.Draw (drawn.py:192)"] --> E["draw_hook"]
    D -.->|"hook added here"| F["never reached by a histogram: branch uncovered"]
```

## What the failed attempt looked like

`Drawn.Draw` was changed to `painter = painter_for(self); if painter is not None: painter.paint(None, self, option); return` before `draw_hook(self, option)`, and `THistPainter.Paint` was changed to call `draw_hook` rather than `hist.Draw` (that would ask for a painter again and recurse). All 129 guard tests still passed — the change was simply **dead for histograms**: `drawn.py:199-202` remained uncovered, and a test asserting `seen == [(hist, "HIST")]` failed because the pad hook was never asked.

## The lesson

A refactor that leaves every existing test green is not evidence that the new path runs. Cover the new branch with a test that drives the **public** call (`TH1F.Draw`), and if it cannot be reached, the hook is in the wrong class — which is what the coverage report said here, one line at a time.
