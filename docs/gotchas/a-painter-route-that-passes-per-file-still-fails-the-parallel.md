---
title: "A painter route that passes per file still fails the parallel gate"
kind: "gotcha"
summary: "Routing TObject.Draw through a painter gives 25 passed per file and 5 failed in the -n 4 gate; statelessness and the hooks binding were fixed and neither was the cause — the difference is pad state."
tags: [painting, tobject, canvas, parallel, gotcha]
created: "2026-11-29T23:26:50.721Z"
updated: "2026-11-29T23:26:50.721Z"
---
Routing `TObject.Draw` (`src/xrdroot/pyroot/core/objects.py:423`) through a painter passes every file on its own and still fails the full gate with five pad-drawing tests, and neither the painter's stored state nor a stale `draw_hook` binding is the cause — both were fixed and the failures survived, so the difference is **pad state** left by drawing through a different entry point.

```bash
python -c "import xrdroot.pyroot as R; print(R.TH1F.Draw.__qualname__, R.TH1F.Draw.__module__)"
# TObject.Draw | xrdroot.pyroot.core.objects     <- the seam
pytest -q tests/test_pyroot_painting.py tests/test_pyroot_painters.py        # 25 passed
pytest -q -n 4 --cov=xrdroot tests/test_pyroot_painting.py                  # the same tests, in the gate's shape
pytest -q -p no:randomly -n 0 tests/test_pyroot_painting.py -k stats_box    # what to run next
```

```mermaid
flowchart TD
    A["TObject.Draw"] --> B{"painter_for(self)"}
    B -->|registered| C["THistPainter.paint -> hooks.draw_hook"]
    B -->|none| D["hooks.draw_hook"]
    C --> E["per-file: 25 passed"]
    C --> F["gate -n 4: 5 failed on pad/stats-box tests"]
    F --> G["not the singleton (made stateless)"]
    F --> H["not the binding (switched to hooks module)"]
    G --> I["remaining: pad state differs between the two routes"]
    H --> I
```

## What was eliminated, in order

| hypothesis | fix tried | result |
|---|---|---|
| the painter stores `self.hist` between draws | `paint()` made stateless | per-file green, gate still 5 failed |
| `painters.py` captured `draw_hook` at import while graphics rebinds it | call `hooks.draw_hook` instead | per-file green, gate still 5 failed |

Both were real defects worth fixing, and neither moved the gate — which is why the next run must compare a histogram drawn through the painter with one drawn through the hook, on the stats-box case: `test_a_histogram_drawn_sames_in_a_pad_with_no_frame_still_has_its_stats_box` names the attribute that differs.

## Why nothing was committed

The tree is clean at `3dff867e`. A change that turns a green gate into five failures must not land because two files happen to pass on their own; the entry point is the library's most-travelled method and the pad tests are what prove it.
