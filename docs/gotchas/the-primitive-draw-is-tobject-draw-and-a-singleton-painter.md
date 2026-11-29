---
title: "The primitive Draw is TObject.Draw, and a singleton painter breaks it"
kind: "gotcha"
summary: "TH1F.Draw is TObject.Draw at pyroot/core/objects.py:423, and routing it through a singleton THistPainter fails 6 pad tests under -n 4 while the guard files stay green."
tags: [painting, tobject, painter, canvas, gotcha]
created: "2026-11-29T22:38:48.234Z"
updated: "2026-11-29T22:38:48.234Z"
---
A histogram's `Draw` is **`TObject.Draw`** at `src/xrdroot/pyroot/core/objects.py:423`, and a painter registered as a **singleton instance** breaks the suite the moment that method routes through it: the guard files stay green while six pad-drawing tests fail under `-n 4`, because the painter keeps the primitive it was last handed.

```bash
python -c "
import xrdroot.pyroot as R
print(R.TH1F.Draw.__qualname__, '|', R.TH1F.Draw.__module__)
"          # TObject.Draw | xrdroot.pyroot.core.objects   <- the seam, not pyroot/graphics/drawn.py
busybox grep -n "    def Draw" -A3 src/xrdroot/pyroot/core/objects.py | head   # the hook call to guard
```

```mermaid
flowchart LR
    A["TH1F.Draw"] --> B["TObject.Draw, objects.py:423"]
    B --> C{"painter_for(self)"}
    C -->|"registered"| D["THistPainter.paint -> draw_hook"]
    C -->|"none"| E["hooks.draw_hook"]
    D --> F{"painter stores self.hist?"}
    F -->|"yes, singleton"| G["6 pad tests fail under -n 4"]
    F -->|"no, stateless"| H["same pixels as the fallback"]
```

## The three dead ends, so nobody repeats them

| file | why it is not the seam |
|---|---|
| `pyroot/graphics/drawn.py:192` | `Drawn.Draw` — a fallback for drawn primitives; a histogram never reaches it (branch stayed uncovered, all tests green) |
| `src/xrdroot/drawable.py` | `TTree::Draw` — a tree's expressions, nothing to do with a pad |
| `src/xrdroot/draw.py` | the hook's implementation, not the method a macro calls |

## The failure mode worth recognising

The hook worked in isolation — `tests/test_pyroot_painters.py` 6 passed, `tests/test_pyroot_painting.py` 20 passed — and the full parallel suite gave **6 failed / 15 391 passed**, first at `test_pyroot_painting.py::test_a_histogram_drawn_sames_in_a_pad_with_no_frame_still_has_its_stats_box`. A per-test run cannot see this class of bug: the painter is registered once at import (`register(name, THistPainter())`), so it carries `self.hist` from one draw into the next. Make `paint()` stateless, or register a factory, before rerouting `TObject.Draw`.
