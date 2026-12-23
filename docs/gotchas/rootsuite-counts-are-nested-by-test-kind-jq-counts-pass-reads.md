---
title: "rootsuite counts are nested by test kind — jq .counts.PASS reads null"
kind: "gotcha"
summary: "rootsuite results.json nests counts per test kind (.counts.gtest.PASS, not .counts.PASS), the ratchet needs whole-suite results, and a shared engine under edit is probed with a one-line translate before trusting any lane's failures."
tags: [rootsuite, results-json, jq, ratchet, campaign, worktree, pycxx, probe]
created: "2026-12-19T15:22:11.659Z"
updated: "2026-12-19T15:22:11.659Z"
---
A rootsuite `results.json` nests its status counts per test kind: the counter
object is `counts.gtest` (or `counts.roottest`, `counts.test`, …), so the
obvious jq — `.counts.PASS` — returns `null` and a progress sweep silently
reads "no results" for every run directory. Ask for the kind you ran, or take
the first kind key when sweeping directories that hold single-kind runs.

```text
results.json
├── counts                <- nested BY KIND, the trap
│   └── gtest: { PASS: 45, FAIL: 67, UNSUPPORTED: 20, TIMEOUT: 4 }
├── tests[]               <- flat array, the per-test truth
│   ├── { id, status: "PASS", command, ... }
│   └── ...
└── schema: "rootsuite/1"

jq '.counts.PASS'          -> null   (wrong level)
jq '.counts.gtest.PASS'    -> 45
jq '.tests[].status'       -> the statuses to count yourself
```

```bash
# right: take the kind's counter when sweeping run directories
jq -r '.counts | to_entries[0].value |
        "\(.PASS // 0)P \(.FAIL // 0)F \(.UNSUPPORTED // 0)U \(.TIMEOUT // 0)T"' RUN/results.json
jq -r '.tests[] | select(.status=="PASS") | .id' RUN/results.json
```

The ratchet has the same shape trap from the other side: it compares the whole
committed baseline against the results file, so running it on a single-suite
subset reports thousands of "PASS -> MISSING" regressions for tests that were
never run (a tree-only run reported 1711). For a campaign over one suite, the
honest floor check is the subset comparison: baseline PASSes of that suite ⊆
run PASSes.

## Reading a campaign's live progress from its lanes' outputs

Workers told to rerun their tests with `--out /tmp/<campaign>-<lane>` leave a
fresh `results.json` per rerun; a read-only sweep of those directories (mtime
plus the corrected jq) shows which lanes have flipped tests to PASS without
touching any worktree a running lane owns. A results.json older than the lane's
last commit means its verification is stale.

## Probing a shared engine mid-campaign

When several lanes verify by running translated C++ while other lanes edit the
translator in place (pycxx on the kit path), a half-edited engine can make
every lane see phantom failures. A one-line probe before trusting any lane's
"it still fails" claim: `PYTHONPATH=<engine>/src python -c "import pycxx;
pycxx.translate('#include <vector>\\nint main(){}')"`. This run it took 298
bytes emitted, engine healthy, no contamination.
