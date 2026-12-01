---
title: "Ratcheting one tutorial group needs a scoped baseline"
kind: "instruction"
summary: "The tutorials ratchet flags every baseline tutorial missing from a group-only run; ratchet a group against a prefix-filtered baseline."
tags: [tutorials, ratchet, baseline, harness]
created: "2026-12-01T11:56:10.431Z"
updated: "2026-12-01T11:56:10.431Z"
---
The tutorials ratchet (`python -m tools.tutorials ratchet RUN_DIR/results.json`) compares the committed baseline against the run's results.json *whole*: a tutorial that is in the baseline but not in the results is reported as `PASS -> MISSING: not in results`, a regression. A group-only run (`--only roofit`) therefore reports hundreds of phantom regressions — every tutorial outside the group.

## What to do

Build a scoped baseline first and pass it with `--baseline`; the baseline file is a flat `{tutorial path: status}` mapping, so the filter is a key prefix:

```bash
.venv/bin/python - <<'EOF'
import json
base = json.load(open("tools/tutorials/baseline.json"))
scoped = {k: v for k, v in base.items() if k.startswith("roofit/")}
json.dump(scoped, open("/tmp/baseline_roofit.json", "w"), indent=1, sort_keys=True)
EOF
PYTHONPATH=src .venv/bin/python -m tools.tutorials ratchet RUN_DIR/results.json --baseline /tmp/baseline_roofit.json
```

## What stays the same

The full-baseline ratchet remains the commit-time check for a whole-suite run; the scoped form only answers "was a PASS inside this group lost".

```mermaid
flowchart LR
    A[tools/tutorials/baseline.json] -->|prefix filter| B[scoped baseline]
    C[group results.json] --> D[ratchet --baseline scoped]
    B --> D
    D --> E{regressions?}
    E -- 0 --> F[no PASS lost in this group]
    E -- any --> G[fix before committing]
```
