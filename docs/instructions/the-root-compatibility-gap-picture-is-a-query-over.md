---
title: "The compatibility gap picture is a query over the baselines, not a memory"
kind: "instruction"
summary: "Read the missing-versus-ROOT picture straight from the committed baselines with three jq commands — never from memory."
tags: [baseline, jq, rootsuite, tutorials, compatibility, gap-analysis]
created: "2026-12-19T14:38:43.127Z"
updated: "2026-12-19T14:38:43.127Z"
---
The answer to "what is xrdroot still missing versus ROOT" is not a matter of opinion — it is a query over the committed baselines, and any fresh clone can reproduce it in three commands. The picture this produced at the time of writing: rootsuite 1852 PASS / 528 FAIL / 132 DIFF / 293 UNSUPPORTED / 11 SKIP / 4 TIMEOUT; tutorials 803 PASS / 8 DIFF / 324 SKIP against the ROOT oracle; gtest failures by module — tree 83, roofit 23, hist 9, tmva 8, math 8, core 8, net 7, io 5, graf2d 5, geom 4 — and roottest carries 469 of the FAILs.

## The commands

```bash
# the totals, from the committed suite baseline
jq -r '.[]' tools/rootsuite/baseline.json | sort | uniq -c | sort -rn

# failures and output differences, grouped by suite kind
jq -r 'to_entries[] | select(.value == "FAIL" or .value == "DIFF") | .key' \
    tools/rootsuite/baseline.json | awk -F/ '{print $1}' | sort | uniq -c | sort -rn

# the gtest failures by module
jq -r 'to_entries[] | select(.value == "FAIL" or .value == "DIFF") | .key' \
    tools/rootsuite/baseline.json | awk -F/ '$1=="gtest" {print $2}' | sort | uniq -c | sort -rn
```

The baseline files are flat `{"test-name": "STATUS"}` maps, so every question about where the gaps are is a `jq` select over them. The tutorial baseline has the same shape. The numbers move only when a real run updates a baseline in the same commit as the improvement it records — so the query is the state of the project, not a snapshot of opinion. AGENTS.md's "What remains, in priority order" is the prose reading of these numbers.
