---
title: "Both backends carry the pad picture, and what is really implemented"
kind: "architecture"
summary: "HTML now embeds the pad as a data: URL like Qt's QLabel pixmap; of 508 names, 295 widget-ish and 161 Eve exist with 13 Qt kinds, 3 plotly shapes and 7 utilities carrying real behaviour."
tags: [gui, eve, html, qt, measurement]
created: "2026-11-30T16:46:17.186Z"
updated: "2026-11-30T16:46:17.186Z"
---
Both backends now carry a pad's own picture: Qt puts it in a `QLabel` as a `QPixmap`, the HTML backend embeds it as a `data:image/png;base64,` URL so the page shows the histogram with no file beside it. Counting what is really implemented, measured from the kit: **295 widget-ish names, 161 Eve names, 63 `*_t` structs**, with 13 Qt widget classes, 3 plotly shape families and 7 utility classes carrying genuine behaviour.

```bash
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R
print(len([n for n in dir(R) if n.startswith(('TG','TQ','TRoot','TVirtual'))]),   # 295
      len([n for n in dir(R) if n.startswith('TEve')]),                          # 161
      len([n for n in dir(R) if n.endswith('_t')]))                             # 63"
python -c "import xrdroot.gui.qt as q; print(len(q.KINDS))"                       # 13
```

```mermaid
flowchart LR
    A["508 plain Gui/Eve/Core names"] --> B["295 widget-ish + 161 Eve"]
    A --> C["63 *_t structs"]
    B --> D["13 kinds -> real Qt widgets"]
    B --> E["3 shapes -> real plotly traces"]
    B --> F["rest: record name, text, state, size, children"]
    C --> G["real fields, read from the oracle"]
```

## The split, stated plainly

**Real behaviour:** the 13 Qt widget kinds (`QCheckBox` … `QTabWidget`), the 3 plotly shapes (line, mesh, marker), `TBase64`, `TMD5`, `TArrayL64`, `TPoint`, `TRefCnt`, `TRegexp`, `TColorNumber`, and the 63 struct records whose field names came from `dir(ROOT.X())`.

**Recorded:** everything else — `TVirtual*` interfaces, handlers, iterators, `*Imp` classes and the Eve editors. Each keeps its `ClassName`, name, title, state, size and children, so a macro that builds and queries works; none pretends to a window.

## Why a widget is only a widget

`TRootCanvas` renders a pad rather than behaving like one, and a `QWidget` here has no event loop, so signals fire nowhere and a resize redraws nothing. That is the line the GUI scope labels mark: present, queryable, drawable — not interactive.
