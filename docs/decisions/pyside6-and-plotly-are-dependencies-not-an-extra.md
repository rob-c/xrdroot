---
title: "PySide6 and plotly are dependencies of xrdroot, not an extra"
kind: "decision"
summary: "PySide6 and plotly moved into [project].dependencies: the gui and plotly extras are gone, geom keeps pyvista, gui's component declares them hard, and the refusal names a broken install."
tags: [dependencies, pyside6, plotly, extras, gui]
created: "2026-11-30T14:33:49.301Z"
updated: "2026-11-30T14:33:49.301Z"
---
`PySide6` and `plotly` are **dependencies of xrdroot**, not an extra: `pip install -e .` now installs both, the `gui` extra is gone, the `plotly` extra is gone with plotly promoted, and `geom` keeps only `pyvista`. An install that cannot draw is a broken install, and the refusal says so.

```bash
grep -n -E "PySide6|gui = |plotly = |geom = " pyproject.toml
# 30:  "PySide6>=6.5",        <- [project].dependencies
# 31:  "plotly>=5.11",
# 68:geom = ["pyvista>=0.43"] <- the only thing left of the old plotting extras
pip install -e ".[dev]"        # draws out of the box
python -c "import xrdroot.gui as G; print(G.backends())"   # ['qt', 'html']
```

```mermaid
flowchart LR
    A["[project].dependencies"] --> B["xrdclient, numpy, PySide6, plotly"]
    C["[project.optional-dependencies]"] --> D["plot, geom, numba, bokeh, hep, lz4, zstd, fit, tmva ..."]
    C --> E["no gui extra, no plotly extra"]
    B --> F["xrdroot.gui always has a backend"]
    F --> G["refusal only on a broken install: pip install --force-reinstall xrdroot"]
```

## What changed, and what stays lazy

`dependencies` gains the two names with a comment saying why; `[tool.xrdroot.components.ownership.gui]` declares `hard = ["PySide6", "plotly"]` instead of `optional`; `plotly = ["plotly>=5.11"]` is deleted and `geom = ["pyvista>=0.43"]`; the `gui` extra is deleted.

**Import laziness is unchanged.** `xrdroot/gui/*` imports Qt and plotly inside `render`, `render_3d` and `available`, so `import xrdroot` pays nothing for a GUI existing. Being a dependency is about what `pip install` fetches, not about what `import` loads — and `available()` still asks `importlib.util.find_spec`, which is what makes a broken install visible instead of a `ModuleNotFoundError` from deep inside a fixture.

## The trap that cost a rerun

`str.replace` on a file it also rewrites: the first attempt inserted the dependency block, then died on a later pattern, leaving the block in place; the second run inserted it again, producing a duplicated `PySide6`/`plotly` pair in `dependencies`. Check `t.count(block)` before replacing, or assert the old text is gone afterwards. `grep -c "PySide6" pyproject.toml` should read **1** per occurrence, not 2.
