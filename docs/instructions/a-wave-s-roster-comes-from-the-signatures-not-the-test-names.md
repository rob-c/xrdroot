---
title: "A wave's roster comes from the signatures, not the test names"
kind: "instruction"
summary: "How a wave's residue roster is built from results.json — jq for floor and counts, rg per front for failure signatures, lanes assigned by the root cause the signatures reveal."
tags: [wave-loop, roster, rootsuite, jq, results-json, campaign, rntuple]
created: "2026-12-22T02:22:44.466Z"
updated: "2026-12-22T02:22:44.466Z"
---
Rostering by root cause is what makes a wave's lanes land disjoint fixes instead of duplicating them. The roster is built from the fresh measurement's `results.json`, not from memory, in three steps: freeze the floor, extract the residue with case counts, then read each front's failure signature before assigning it to a lane.

## The commands

Freeze the floor and count the residue from a run's `results.json` (`.tests` is an *array*):

```bash
jq -r '.tests[] | select(.status != "PASS") | "\(.status)\t\(.id)\t\(.cases.passed // "-")/\((.cases.passed // 0) + (.cases.failed // 0))"' RUN_DIR/results.json | sort -t$'\t' -k2
jq -r '.tests[] | select(.status == "PASS") | .id' RUN_DIR/results.json | sort > /tmp/gtree-probe/floor-rn<N>.txt
```

Then, per failing front, the failure signature — what the cases actually die on, counted:

```bash
R=RUN_DIR/logs/gtest/tree/ntuple
rg -A 2 "Failure$" $R/<test>/run.log | rg -v "^--|Failure$" | sort | uniq -c | sort -rn | head -5
rg -o "status: UNSUPPORTED.*" $R/<test>/run.log | sort | uniq -c
```

## What the signatures are for

A front whose failures concentrate on one missing name is one implementation, not N cases — RN2's roster found `ROOT::Internal::RNTupleFileWriter` behind 10 of minifile's 19 cases, `SetEmulateUnknownTypes` behind 6 of emulated's 8, and one `ROOT has RSimpleField` refusal blocking two whole UNSUPPORTED tests (packing and compat). Lane assignment follows the signature, not the test name: the fronts sharing a root cause go to one lane, and that lane's brief quotes the counts so it fixes the unlock first.

```mermaid
flowchart LR
    F[fresh results.json] --> P[floor: PASS ids frozen]
    F --> RS[residue + case counts]
    RS --> S[rg the run.log per front: Failure lines, counted]
    S --> U[one missing name = one implementation]
    U --> L[lanes assigned by root cause, ownership disjoint]
```

The residue roster and the lane brief live under `/tmp/gtree-probe/` (`residue-rn<N>.txt`, `BRIEF-RN<N>.md`, `floor-rn<N>.txt`, `reports/rn-r<N>.md`) — transient campaign state, superseded each wave; the committed record is the wave's commits plus the docs.
