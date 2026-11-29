---
title: "Grep a file's classes before overwriting it"
kind: "gotcha"
summary: "widgets.py already held TButton/TGroupButton/TBrowser, so `cat >` on it deleted them and made ROOT.TButton vanish — grep the classes first, then replace only TControlBar/TSlider."
tags: [editing, widgets, pyroot, exports, mistake]
created: "2026-11-29T15:32:32.196Z"
updated: "2026-11-29T15:32:32.196Z"
---
`src/xrdroot/pyroot/graphics/widgets.py` already holds `TButton`, `TGroupButton` and `TBrowser` next to the refusing `TControlBar`/`TSlider`, so rewriting it to add recording widgets **deletes those three classes** — and the symptom is not "widgets broke", it is `ROOT.TButton` and `ROOT.TBrowser` disappearing from the namespace, which reads like an export/`__all__` problem and is not.

```bash
grep -n "^class \|^__all__" src/xrdroot/pyroot/graphics/widgets.py
# 25:__all__ = ["TButton", "TControlBar", "TSlider", "TGroupButton", "TBrowser"]
# 31:class TButton(TPad):   … 69:class TControlBar:  76:class TSlider:  83:class TGroupButton(TButton):  89:class TBrowser:
```

```mermaid
flowchart LR
    A["rewrite widgets.py wholesale"] --> B["TButton / TGroupButton / TBrowser deleted"]
    B --> C["hasattr(R,'TButton') False"]
    C --> D["looks like an export bug"]
    D --> E["wrong fix: fiddle with graphics/__init__.py"]
    A -->|"grep the classes first, then replace only TControlBar/TSlider"| F["True True True True, 130 passed"]
```

## The rule

`cat > FILE` on a path without reading it is a delete with extra steps. `grep -n "^class " FILE` costs one command and tells you what else lives there. Here the whole four-revert detour — two falsified theories about `__all__` splicing and about dynamic registration — came from one unread overwrite.

## The landed change, for reference

`TControlBar` records `(label, action, hint)` per `AddButton` with `AddSeparator`/`Show`/`Hide`/`Draw` as no-ops; `TSlider` keeps its frame and `SetRange`/`GetRange`/`GetPosition`/`GetMinimum`/`GetMaximum`/`SetFillColor`/`GetFillColor`, with `Draw` a no-op (commit `3a32ab9d`). Remove `_interactive` when the last refusal goes: nothing called it afterwards, and an uncalled helper fails the 100 % branch gate. Guard: `pytest -q tests/test_pyroot_views3d.py tests/test_canvas_draw.py` at **131 passed** before the change, **130 passed, 1 skipped** after (the empty parametrisation skips).
