---
title: "Qt kind matching needs specific names first, and a QApplication"
kind: "gotcha"
summary: "TGSpinButton matches \"Button\" — order the Qt kind table most-specific first; QPixmap is in QtGui, and constructing a widget without a QApplication aborts with exit 134."
tags: [qt, pyside6, gui, widgets, ordering]
created: "2026-11-30T14:37:05.612Z"
updated: "2026-11-30T14:37:05.612Z"
---
A GUI frame now draws the pad inside it: `SetCanvas(canvas)` on any recorded widget, carried through `gui.tree.node_of` as `Node.canvas`, and the Qt backend renders it with the pad's own `SaveAs(path)` and a `QLabel`/`QPixmap`. Thirteen recorded kinds map to their Qt class, and **the specific names must come before the general one**.

```bash
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R, xrdroot.gui as G, tempfile, os
c = R.TCanvas('c', 'c', 200, 150); h = R.TH1F('h', 'h', 4, 0, 4); h.Fill(1); h.Draw()
f = R.TGMainFrame(); f.SetCanvas(c)
p = os.path.join(tempfile.mkdtemp(), 'g.png'); G.render(f, p)
print(os.path.getsize(p))      # 2 453 — the histogram's pixels inside the frame"
```

```mermaid
flowchart LR
    A["f.SetCanvas(TCanvas)"] --> B["Node.canvas"]
    B --> C["qt._canvas_widget: canvas.SaveAs(tmp png)"]
    C --> D["QLabel with QPixmap"]
    E["Node.kind"] --> F["KINDS table, first match wins"]
    F --> G["CheckButton, RadioButton, SpinButton before Button"]
```

## The ordering trap

`"TGSpinButton"` contains `"Button"`, and so does `"TGCheckButton"`. With `("Button", "QPushButton")` first, a spin box came out as a `QPushButton` — `AssertionError: TGSpinButton` from a test that names each kind and its expected class. Order the table most-specific first, and keep the test that walks every fragment:

```python
for kind, expected in (("TGSpinButton", QSpinBox), ("TGCheckButton", QCheckBox), …):
    assert isinstance(qt._widget_for(Node(kind), QtWidgets), expected), kind
```

## Two Qt details

`QPixmap` lives in `PySide6.QtGui`, not `QtWidgets` — `AttributeError: module 'PySide6.QtWidgets' has no attribute 'QPixmap'` is the symptom.

And a widget cannot be constructed before a `QApplication` exists: doing so aborts the interpreter (exit 134) rather than raising. A test that builds widgets creates the application first — `QtWidgets.QApplication.instance() or QtWidgets.QApplication([])`.
