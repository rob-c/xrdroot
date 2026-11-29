---
title: "A GUI constructor must take the name ROOT passes, not only the object it stores"
kind: "gotcha"
summary: "ROOT's GUI constructors take names where a Python class tends to store objects (and numpy arrays where it defaults with `x or []`); accept both or the macro fails lines later with an error that names neither."
tags: [gui, qt, root-api, typemap, numpy, tgimagemap]
created: "2026-11-29T14:30:40.111Z"
updated: "2026-11-29T14:30:40.111Z"
---
ROOT's constructors take a `const char *` where a Python class is tempted to store an object. `TGImageMap(fMain, "worldmap.jpg")` passes a **file name**, not a `TGPicture`; a class that only accepts the object refuses that call and every macro like it, and the failure reads as a missing method several lines later (`'str' object has no attribute 'GetName'`). The same shape is waiting in `TGSpeedo`'s label, `TGIcon`'s picture and a `TGHtml` page's base URI. Accept both, and build the object from the name:

```python
if isinstance(picture, str):
    picture = TGPicture(picture)
```

The second half of the same lesson: `TGRegion(n, xs, ys)` is given numpy arrays by `WorldMap.C`, and a default spelled `list(xs or [])` raises *"The truth value of an array with more than one element is ambiguous"*. An array is not a bool. Spell the default as a `None` test:

```python
xs = [] if xs is None else list(xs)
```

```mermaid
flowchart LR
    A["a macro calls<br/>TGImageMap(parent, \"worldmap.jpg\")"] --> B{"the class takes<br/>only a TGPicture?"}
    B -->|yes| C["stores the str<br/>→ 'str' has no attribute GetName,<br/>three lines later"]
    B -->|"no: a str builds the picture"| D["TGPicture(\"worldmap.jpg\")<br/>the map draws"]
```

## How to tell it worked

`python -m xrdroot run WorldMap.C` (with `QT_QPA_PLATFORM=offscreen`) exits 0. Before the two fixes it exited 2 with `'str' object has no attribute 'GetName'`, then with the array truth-value error — neither of which named `TGImageMap` or `TGRegion`.
