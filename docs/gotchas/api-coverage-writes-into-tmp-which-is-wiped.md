---
title: "api-coverage writes into /tmp, which is wiped"
kind: "gotcha"
summary: "`python -m tools.tutorials api-coverage` writes to /tmp/harness/api/, so copy it to ~/.cache before quoting; and re-check names like gVirtualX, which is already implemented."
tags: [api-coverage, tmp, roadmap, instrumentation]
created: "2026-11-29T17:04:17.245Z"
updated: "2026-11-29T17:04:17.245Z"
---
The API-coverage report writes itself to `/tmp/harness/api/api-coverage.md`, which the project's own rule says is wiped mid-session — so copy it out or re-derive the numbers before quoting them, and never use an older "missing classes" list as a worklist without re-measuring the names it contains.

```bash
python -m tools.tutorials api-coverage            # ~21 s, writes to /tmp/harness/api/api-coverage.md
rg -n '^\| *(Core|RooFit|RooFitCore|TMVA|Hist|RIO|Geom)' /tmp/harness/api/api-coverage.md
mkdir -p ~/.cache/xrdroot-runs/api && cp /tmp/harness/api/api-coverage.md ~/.cache/xrdroot-runs/api/
```

```mermaid
flowchart LR
    A["api-coverage"] --> B["/tmp/harness/api/api-coverage.md"]
    B -->|"/tmp is wiped"| C["copy to ~/.cache/xrdroot-runs/api/"]
    B --> D["per-library present / refused / missing"]
    D --> E["stale name? re-check before implementing: gVirtualX was already present"]
```

## The numbers this run measured

| library | classes present / refused / missing |
|---|---|
| Core | 98 / 0 / 207 |
| RooFit | 27 / 0 / 98 |
| RooFitCore | 77 / 0 / 210 |
| RooFitHS3, RooFitMore | 2 / 0 / 8 · 2 / 0 / 4 |
| TMVA | 18 / 0 / 189 |
| TMVAUtils, TMVAGui | 2 / 0 / 3 · 0 / 0 / 5 |

Totals as the architecture doc states them: 4086 classes, 978 present, 258 refused, 2850 missing.

## Why a name list is not a worklist

Checked one entry from an older note before coding: `rg -n 'gVirtualX' src/xrdroot/pyroot/graphics/virtualx.py` shows `TVirtualX` and `gVirtualX` already implemented and exported (`graphics/__init__.py:49`). Any "missing classes" list older than the last coverage run has to be re-measured name by name, and each class needs the doc's three criteria — write, read, populate — as three tests before it counts as done.
