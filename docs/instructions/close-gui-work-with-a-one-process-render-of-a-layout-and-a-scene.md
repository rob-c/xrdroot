---
title: "Close GUI work with a one-process render of a layout and a scene"
kind: "instruction"
summary: "One end-to-end script renders a TGMainFrame holding a filled pad and an Eve scene in one process and reads the byte counts back — the fastest check that both paths and every name still work."
tags: [gui, eve, render, verification, end-to-end]
created: "2026-11-30T16:57:26.435Z"
updated: "2026-11-30T16:57:26.435Z"
---
The end-to-end check that closes the Gui/Eve/Core work: build a layout with a pad and a 3-D scene **in one process**, render both, and read the byte counts back. If the layout path and the scene path disagree, or a name regressed, this catches it in a second run rather than in a suite.

```bash
PYTHONPATH=$PWD/src python - <<'PY'
import os, tempfile
import xrdroot.pyroot as R
import xrdroot.gui as G

d = tempfile.mkdtemp()
canvas = R.TCanvas("c", "c", 400, 300)
hist = R.TH1F("h", "h", 20, 0, 10); hist.FillRandom("gaus", 500); hist.Draw()
frame = R.TGMainFrame(); frame.SetSize(480, 360); frame.SetCanvas(canvas)
frame.AddFrame(R.TGButton()); frame.AddFrame(R.TGComboBox())
frame.Render(os.path.join(d, "window.png"))            # Qt, offscreen

arrow = R.TEveArrow(); arrow.SetV(0,0,0); arrow.SetLength(3.0)
box = R.TEveBox(); box.SetV(-1,-1,0); box.SetLength(2.0)
points = R.TEvePointSet(); [points.AddDigit(i*0.1, i*0.2, 0.0, 1.0) for i in range(25)]
G.render_3d([arrow, box, points], os.path.join(d, "scene.html"))

for name in ("window.png", "scene.html"):
    print(name, os.path.getsize(os.path.join(d, name)))
print("backends", G.backends())
PY
# window.png 7883 · scene.html 8679 · backends ['qt', 'html']
```

```mermaid
flowchart LR
    A["TCanvas + TH1F.Draw"] --> B["TGMainFrame.SetCanvas"]
    B --> C["frame.Render(window.png)"]
    D["TEveArrow/Box/PointSet"] --> E["G.render_3d(scene.html)"]
    C --> F["byte counts > 0, backends listed"]
    E --> F
```

## Why one process for both

The two render paths share `xrdroot.gui`'s lazy `__getattr__` wiring; exercising them together is what proves the window path and the layout path still serve each other's names after any change to `gui/__init__.py` — the exact break that cost a night when two agents edited that file.

## The three numbers to expect

`window.png` around 7–8 KB (a pad's pixels plus two Qt widgets), `scene.html` around 8–9 KB with `include_plotlyjs="cdn"` keeping the page small, and `backends()` always listing `qt` first when PySide6 is importable. A zero or a missing file means the canvas rasteriser or the offscreen platform broke, not the GUI layer.
