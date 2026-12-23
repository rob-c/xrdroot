---
title: "tools/rootsuite/baseline.json is a flat id→status map; jq to_entries gives area-wise gap tallies"
kind: "discovery"
summary: "baseline.json is a flat id→status map (unlike results.json); jq to_entries gives per-area gap tallies, minding roottest's third-segment area."
tags: [rootsuite, baseline, jq, results-json, gap-analysis]
created: "2026-12-21T03:03:29.875Z"
updated: "2026-12-21T03:03:29.875Z"
---
`tools/rootsuite/baseline.json` is a flat map of test id to status string — `{"gtest/bindings/tpython/testTPython": "PASS", …}` — unlike a run's `results.json`, which nests under `.tests[]` with objects and keeps totals in `.counts.<kind>.<STATUS>`. So the baseline needs no unpacking: `jq -r 'to_entries[] | .key + " " + .value'` gives every id with its status, and area-wise aggregation is one pipe. To count non-PASSes by area, note that `roottest/` ids have the area at the *third* path segment (`roottest/root/io/...`), while `gtest/` and `other/` have it at the second: `jq -r 'to_entries[] | select(.value!="PASS") | .key' tools/rootsuite/baseline.json | sed 's|/[^/]*$||' | sort | uniq -c | sort -rn` — stripping the final path component and counting directories is the robust form; an awk `split` on the second field silently lumps all `roottest/` into one bucket because of the extra `root/` segment.

```text
tools/rootsuite/baseline.json          RUN_DIR/results.json
┌────────────────────────────┐         ┌─────────────────────────────┐
│ "gtest/tree/x": "PASS"      │         │ .tests[] → {id, status,     │
│ "roottest/root/io/y": "FAIL"│         │   cases.passed, runtime, …} │
│  … one entry per test,      │         │ .counts.gtest.PASS → 98     │
│  value = status string only  │         │  (nested per kind)          │
└────────────┬───────────────┘         └──────────────┬──────────────┘
             │ jq 'to_entries[]'                      │ jq '.tests[] | select(…)'
             ▼                                        ▼
   id → area (strip last path        status + id + cases.passed
   component; roottest's area        for ranking near-finished
   is the THIRD segment)             failing binaries
```

## The recipes

Whole-suite status tally: `jq -r 'to_entries | map(.value) | group_by(.) | map("\(.[0]): \(length)")[]' tools/rootsuite/baseline.json` (as of the December measurement: 1852 PASS / 528 FAIL / 132 DIFF / 293 UNSUPPORTED / 11 SKIP / 4 TIMEOUT of 2820). Per-run tallies for one kind: `jq -r '.counts.gtest | to_entries[] | "\(.key): \(.value)"' RUN_DIR/results.json`. Residue of a run with case counts: `jq -r '.tests[] | select((.id|startswith("gtest/tree/")) and .status!="PASS") | "\(.status)\t\(.id)\t\(.cases.passed // "-")"' RUN_DIR/results.json` — `cases.passed` is how many GoogleTest cases inside a failing binary already pass, which ranks what is nearly finished. The tutorials baseline has the same flat shape but with PINNED and ORACLE-FAIL as extra statuses.
