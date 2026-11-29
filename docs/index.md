---
title: "index"
kind: "architecture"
summary: "The ROOT file format in pure Python, read and written over any URL [xrdclient](https://github.com/rob-c/xrdclient) can open."
tags: [architecture, docs]
created: "2026-11-23T14:08:15.000Z"
updated: "2026-11-23T14:08:15.000Z"
---
# xrdroot

The ROOT file format in pure Python, read and written over any URL
[xrdclient](https://github.com/rob-c/xrdclient) can open.

```python
import xrdroot

with xrdroot.open_root("root://eos.example.org//store/events.root") as f:
    tree = f["Events"]
    for batch in tree.iterate(["pt", "eta"], step=10_000):
        analyse(batch)
```

No ROOT and no C++: the format itself, decoded into NumPy and handed on to
pandas, Awkward, Arrow, Polars and `hist` when asked. Nothing is downloaded: a
tree is read a basket at a time over the wire.

See [ROOT files](root.md) for the whole surface — reading, writing, histograms,
graphs and what the reader refuses — and [Maintainability
metrics](maintainability.md) for how this package is kept honest.

!!! note "House spelling: *maths*, never *math*"

    This project spells it **maths** — and *behaviour*, *colour*, *centre*,
    *initialise* — in its prose, its docstrings, its commit messages and every new
    public name: `xrdroot.maths`, `MathsCore`, `MathsMore`. ROOT's spelling
    (`ROOT::Math`, `libMathCore`) is quoted as it is, and the American names
    `xrdroot.math`, `xrdroot.mathcore` and `xrdroot.mathmore` exist only as shims
    that re-export the same objects. The rule, with the table of what to write and
    what never to write: [Spell it maths, never
    math](rules/spell-it-maths-never-math-and-everything-else-british.md).

## The stack

| Package | What it is |
| --- | --- |
| [`xrdclient`](https://github.com/rob-c/xrdclient) | the XRootD protocol, files, copies, authentication |
| `xrdroot` | this package: the ROOT file format |
| [`xrdml`](https://github.com/rob-c/xrdml) | trees to tensors, a URL to a training loop |
| [`xrddatasets`](https://github.com/rob-c/xrddatasets) | open data converted to ROOT, and the site that serves it |
