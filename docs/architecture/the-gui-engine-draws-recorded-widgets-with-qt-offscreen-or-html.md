---
title: "The GUI engine draws recorded widgets with Qt offscreen or as HTML"
kind: "architecture"
summary: "xrdroot.gui renders a recorded widget tree with PySide6 offscreen to PNG or as nested HTML; find_spec based availability, gui as an engine depending on core alone, `pip install --force-reinstall xrdroot`."
tags: [gui, qt, pyside6, render, architecture]
created: "2026-11-30T14:29:03.493Z"
updated: "2026-11-30T14:29:03.493Z"
---
`xrdroot.gui` turns a recorded widget tree into something a person can look at: **PySide6 offscreen for a real PNG of real Qt widgets**, an HTML page of nested panels where there is no toolkit. Neither toolkit is imported until `render` is called; both are dependencies of the kit, so a missing one means a broken install and the refusal names `pip install --force-reinstall xrdroot`.

```bash
pip install -e ".[dev]"                          # PySide6 and plotly come with it
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R, xrdroot.gui as G
f = R.TGMainFrame(); b = R.TGButton(); b.SetText('go'); f.AddFrame(b)
print(G.backends())                              # ['qt', 'html']
print(G.render(f, '/tmp/layout.png'))            # Qt, offscreen, real widgets
print(G.render(f, '/tmp/layout.html', 'html'))   # panels, no display needed
print(f.Render('/tmp/frame.png'))                # the two-call path from a macro"
```

```mermaid
flowchart LR
    A["TGMainFrame.AddFrame(TGButton)"] --> B["recorded tree: kind, text, size, children"]
    B --> C["xrdroot.gui.tree.node_of"]
    C --> D["gui.qt: PySide6 offscreen -> PNG"]
    C --> E["gui.html: nested divs -> HTML"]
    D --> F["QT_QPA_PLATFORM=offscreen, so a test and a headless host both work"]
```

## How the backend is chosen

`backends()` lists what can draw here, preferred first; `render` takes the first unless one is named. Qt's `available()` is `importlib.util.find_spec("PySide6") is not None` — no `try/except`, so there is no unreachable branch to cover — and the offscreen platform is set with `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` **before** `QApplication` is created.

## What the layers allow

`gui` is an engine component in `pyproject.toml`, depending on `core` alone and listed in `engines`/`facade`; `pyroot` depends on it. It reads recorded widgets duck-typed — `ClassName`, `_text`, `_width`, `_children` — so it never imports `pyroot`, and the component gate stays at `0 undeclared imports`.

## Two traps

A relative import inside `src/xrdroot/gui/qt.py` is `..errors`, not `...errors`: three dots goes above the package and raises `ImportError: attempted relative import beyond top-level package`.

And Qt's `QPixmap.save()` returns `True` for a suffix it does not know, so a bad-format check never fires; check `os.path.exists(path)` after the save instead, which is the failure a missing directory actually produces.
