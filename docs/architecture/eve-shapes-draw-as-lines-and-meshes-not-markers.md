---
title: "Eve shapes draw as lines and meshes, not markers"
kind: "architecture"
summary: "three_d._trace_for picks the trace by element kind: Arrow/Tube a Scatter3d line to v+length, Box a Mesh3d of 8 corners, anything else a radius-sized marker, colour from COLORS with black fallback."
tags: [eve, plotly, 3d, shapes, architecture]
created: "2026-11-30T16:19:53.433Z"
updated: "2026-11-30T16:19:53.433Z"
---
Eve's 3-D backend draws the **shape an element is**, not a marker standing in for it: an `TEveArrow` (and any `…Tube`) is a `Scatter3d` line from its `SetV` position to the end of its `SetLength`, an `TEveBox` is a `Mesh3d` cuboid whose corner is that position, and everything else keeps its radius-sized marker.

```bash
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R, xrdroot.gui as G, tempfile, os
a = R.TEveArrow(); a.SetV(0,0,0); a.SetLength(3.0); a.SetMainColor(2)
b = R.TEveBox();   b.SetV(-1,-1,0); b.SetLength(2.0); b.SetMainColor(4)
p = R.TEvePointSet(); p.SetV(2,2,2); p.SetRadius(1.0)
h = os.path.join(tempfile.mkdtemp(), 'e.html'); G.render_3d([a,b,p], h)
doc = open(h).read()
print('mesh3d' in doc, 'lines+markers' in doc)     # True True"
```

```mermaid
flowchart LR
    A["element.ClassName"] --> B{"contains Arrow, Box or Tube?"}
    B -->|Arrow| C["Scatter3d line: v -> v + (length, 0, 0)"]
    B -->|Box| D["Mesh3d: 8 corners at v, edge = length, opacity 0.5"]
    B -->|Tube| C
    B -->|anything else| E["Scatter3d marker, size 4 + 2*radius"]
    C --> F["colour from COLORS, black fallback"]
    D --> F
    E --> F
```

## The table and its order

`SHAPES = (("Arrow", _arrow), ("Box", _box), ("Tube", _arrow))` is matched by substring, first match wins — the same rule the Qt kind table needed, for the same reason: a name can contain more than one fragment. Anything unmatched falls through to `_markers`, so a newly recorded Eve class draws something rather than raising.

## What the numbers are

A box's mesh has **8 vertices** and 12 edges given as `(i, j)` index pairs, its corner at `SetV` and every edge `SetLength` long — the test asserts `len(x) == 8`. An arrow's line runs `v → v + (length, 0, 0)`, so `max(x) == 3.0` for `SetV(0,0,0)` with `SetLength(3.0)`.

## The colour fallback

`COLORS` covers ROOT indices 1–7; an index it does not know answers `black` rather than raising, which is what a pad does when it has no colour for the index — and a test pins that with `_color: 99`.
