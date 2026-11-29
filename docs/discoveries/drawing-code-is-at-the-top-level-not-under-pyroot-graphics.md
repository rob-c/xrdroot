---
title: "The drawing code is at the top level, not under pyroot/graphics"
kind: "discovery"
summary: "drawable.py, draw.py and hist.py live at src/xrdroot's top level, not under pyroot/graphics — so a painter hook in pyroot/graphics/drawn.py never runs for a histogram."
tags: [drawing, canvas, layout, painter, riprep]
created: "2026-11-29T22:07:55.046Z"
updated: "2026-11-29T22:07:55.046Z"
---
The drawing machinery sits at the **top level** of `src/xrdroot` (`drawable.py`, `draw.py`, `hist.py`), not inside `pyroot/graphics/` — so a hook added to `pyroot/graphics/drawn.py` never runs for a histogram, and searching only under `pyroot/` misses the code that draws.

```bash
ls src/xrdroot/drawable.py src/xrdroot/draw.py src/xrdroot/hist.py        # all three exist at the top level
busybox grep -rln "TH1F" src/xrdroot/*.py | head                          # drawable.py, distribution.py, ...
busybox grep -n "def Draw" src/xrdroot/drawable.py                        # the primitive Draw to hook
```

```mermaid
flowchart LR
    A["pyroot/graphics/drawn.py"] --> B["Drawn.Draw — pyroot-side fallback"]
    C["src/xrdroot/drawable.py"] --> D["the drawable primitive that a histogram uses"]
    E["src/xrdroot/draw.py"] --> F["draw_hook implementation"]
    B -.->|"hook added here: never runs for TH1F"| G["dead branch, all tests still green"]
    D -->|"hook belongs here"| G
```

## Why the search matters more than the patch

Three attempts landed in the wrong class tonight. The pattern each time: the change compiled, every guard test passed, and the new branch stayed **uncovered** — which the coverage report showed, and nothing else did. Searching `src/xrdroot`'s top level rather than `src/xrdroot/pyroot/graphics` is what finally named `drawable.py`.

## Caveat on the tooling

`rg` piped into `head` truncated the match text in this session's output (`def Draw` arrived as `n(`), so `busybox grep -n "def Draw" FILE` is the reliable form for reading a method's location. Use `busybox grep`, then open the file with the read tool.
