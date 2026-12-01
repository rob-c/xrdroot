---
title: "The window writes gStyle through the display.style provider"
kind: "instruction"
summary: "Stat box and Title menu items write through the display.style provider (plugins.py entry + pyproject extensions line), so the graphics leaf reaches gStyle without an import edge; the gate checks both lines."
tags: [gui, gstyle, providers, plugins, components, window, stat-box, optstat]
created: "2026-12-01T09:22:36.090Z"
updated: "2026-12-01T09:22:36.090Z"
---
"An editor that writes back through gStyle/TStyle" — the last phrase in the rendering plan that had no code behind it — is now the window's Stat box and Title menu items. The pad edits (SetLogy, SetUxmin) were never enough for these two, because the stat box and the drawn title belong to `gStyle`, not to the pad: a session toggles them with `gStyle->SetOptStat(0)`, and `pyroot/graphics/decorations.py` reads gStyle live at paint time. The window, a graphics leaf, cannot import pyroot — so the write-back goes through the project's provider table, the sanctioned upward channel.

```text
gui/window.py  set_opt("stat", False)
      │  OPTIONS = {"stat": ("SetOptStat", 1111), "title": ("SetOptTitle", 1)}
      ▼
xrdroot.plugins.require("display.style")()      # declared dispatch, no import edge
      ▼
pyroot/graphics/style.current_style()           # _CURRENT[0], what gStyle stands for
      ▼
gStyle.SetOptStat(0) ──► decorate._stats pops the box ──► the next refresh re-renders
```

## A provider entry is two lines, and the gate checks both

`xrdroot.plugins.PROVIDERS` gains `("display.style", "default"): ("pyroot", "xrdroot.pyroot.graphics.style", "current_style")` — and `pyproject.toml`'s `[tool.xrdroot.components] extensions` list gains `{ caller = "xrdroot.gui.window", point = "display.style", provider = "pyroot", target = "xrdroot.pyroot.graphics.style:current_style" }`. Miss the second and `tools/components.py check` reports `core -> xrdroot.pyroot.graphics.style:current_style [provider-undeclared]` twice — once for the table entry, once for the lookup call. Upward dispatch is separately reviewed precisely because it never grants a direct import edge; the pyproject line is the review.

## The tests pin the round trip

`tests/test_gui_and_html.py`: the provider resolves to the session's own style (`repr(ROOT.gStyle) == repr(current_style())` — gStyle is a `_Current` proxy, so identity must be compared through the repr); the window's toggles move `ROOT.gStyle.GetOptStat()` to 0 and back (restored in the same test, since gStyle is session-global); and `test_turning_the_stat_box_off_changes_the_picture` saves both renders and requires `compare_images < 1.0` — the edit must reach the pixels, not just the style dictionary.
