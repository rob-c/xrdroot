---
title: "Edit one line of the graphics __all__ list, never regenerate it"
kind: "gotcha"
summary: "pyroot/graphics/__init__.py:51 holds one multi-line __all__ with comments; add a class name as a single line there — a regex rewrite breaks the file and the class stays invisible to ROOT."
tags: [graphics, exports, pyroot, tpaletteaxis, mistake]
created: "2026-11-29T18:44:37.896Z"
updated: "2026-11-29T18:44:37.896Z"
---
`src/xrdroot/pyroot/graphics/__init__.py`'s `__all__` is a single multi-line list with per-group comments (starting at line 51), and rewriting it with a regex destroys the file; a new graphics class reaches `ROOT` only when its name is added inside that list, one line, by hand. `TPaletteAxis` was fully written this session and still failed to appear because of this list alone.

```bash
sed -n '48,56p' src/xrdroot/pyroot/graphics/__init__.py   # the import line and the __all__ list
python -c "import xrdroot.pyroot as R; print(R.TPaletteAxis)"
# AttributeError: ROOT has TPaletteAxis; xrdroot.pyroot does not yet   <- the name is not in __all__
pytest -q tests/ --no-header -x -k palette
```

```mermaid
flowchart LR
    A["class TPaletteAxis in text.py"] --> B["from .text import ... TPaletteAxis"]
    B --> C{"name inside __all__ at graphics/__init__.py:51?"}
    C -->|no| D["ROOT.TPaletteAxis raises: does not yet"]
    C -->|yes| E["reachable from the ROOT namespace"]
```

## What went wrong, twice

| attempt | result |
|---|---|
| regex over `__all__` to append an entry | flattened the list, dropped the comments, then `SyntaxError: '[' was never closed` at `graphics/__init__.py:51` |
| anchor replacement on `'__all__ = ["TVirtualX"'` | anchor did not match the real list head, so the import was added and the export was not — `AttributeError: ROOT has TPaletteAxis; xrdroot.pyroot does not yet` |

The rule: **edit one line of that list; never regenerate it.** `git checkout -- src/xrdroot/pyroot/graphics/__init__.py` restored it both times, and the tree is clean at `c18d3ae7`.

## The class itself is settled and works

`TPaletteAxis(TGaxis)` takes ROOT's own arguments (`new TPaletteAxis(4.05, -15, 4.5, 15, h)` in `tutorials/hist/hist022_TH2_palette.C`), answers `GetHistogram`, `SetHistogram` (re-graduating over the new histogram), `GetHmin`/`GetHmax`, and gets its range from `hist.GetMinimum()`/`GetMaximum()` through a `_z_range` helper that widens a degenerate range. Only the export line is missing.
