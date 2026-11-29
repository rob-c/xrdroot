---
title: "Every tutorial is four buckets, and the largest is the harness"
kind: "architecture"
summary: "The last complete run has 555 PASS and 634 not-PASS in four buckets: 323 SKIP (harness), 130 DIFF (fidelity), 88 UNSUPPORTED (one name each), 78 FAIL — 261 causes, largest 7."
tags: [tutorials, roadmap, diff, unsupported, skip]
created: "2026-11-29T02:33:49.021Z"
updated: "2026-11-29T02:33:49.021Z"
---
Getting *every* ROOT tutorial running is not one gap but four buckets with different owners, and the biggest is not in xrdroot at all. Measured on the last complete run (1189 tutorials): **555 PASS, 323 SKIP, 130 DIFF, 88 UNSUPPORTED, 78 FAIL, 5 ORACLE-FAIL, 10 FLAKY** — 634 not-PASS spread over **261 distinct causes**, the largest single group being 7.

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 10 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out RUN_DIR
python ~/.cache/xrdroot-runs/why.py RUN_DIR/results.json      # non-PASS grouped by cause
```

```mermaid
flowchart TB
    A["634 not PASS"] --> B["323 SKIP: the harness cannot express the test"]
    A --> C["130 DIFF: ran, output differs"]
    A --> D["88 UNSUPPORTED: xrdroot refused"]
    A --> E["78 FAIL: ran, then broke"]
    A --> F["15 ORACLE-FAIL / FLAKY: ROOT's own run is not repeatable"]
```

## What each bucket needs

| bucket | count | owner and remedy |
|---|---|---|
| **SKIP** | 323 | the harness: GUI/compiled/dictionary tests it cannot drive. Not an xrdroot gap; it needs the harness to express the test (or a scope label) |
| **DIFF** | 130 | fidelity: ROOT's own informational lines (RooFit `INFO:` chatter, `Total = N bytes`, `NCalls`, `Minimizer is …`), plot pixels, and float formatting. Worked one cause at a time - the same fix usually clears a pair (.C and .py) |
| **UNSUPPORTED** | 88 → 87 causes | a missing name per tutorial, mostly one-off. Implement, or scope-label the genuinely external (GUI, `libEGPythia8`, ZeroMQ) |
| **FAIL** | 78 | real bugs once reached; the biggest single families were timeouts and remote-data fetches, not wrong physics |
| **ORACLE-FAIL/FLAKY** | 15 | nothing to fix: ROOT's own run differs from itself |

## What this session took out of them

Per area, measured: `analysis/dataframe` 75 tutorials → **50 PASS** (6 UNSUPPORTED at the start, 2 now: both `df106`, which also needs `gInterpreter`); `legacy/spectrum` → **30 PASS, 0 UNSUPPORTED**; `math/fit` → **24 PASS, 0 UNSUPPORTED** after `ROB`; `visualisation/geom` → 4 PASS, 3 UNSUPPORTED (two real, one GUI).

## The order that pays

1. **DIFF families**, largest first — one cause clears several tutorials and costs a printer, not a subsystem.
2. **UNSUPPORTED one-offs**, each a named class or method.
3. **FAIL**, after the reachable ones are counted.
4. **SKIP** last, and only by deciding what the harness should be able to express.
