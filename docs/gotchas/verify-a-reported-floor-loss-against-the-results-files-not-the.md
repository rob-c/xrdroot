---
title: "Verify a reported floor loss against the results files, not the comm"
kind: "gotcha"
summary: "A comm-based floor check reported a phantom PASS loss — verify any reported regression with a direct jq read of both results files before believing the comparison or spending a lane on it."
tags: [ratchet, floor-check, comm, jq, phantom-regression, verification]
created: "2026-12-20T19:09:02.360Z"
updated: "2026-12-20T19:09:02.360Z"
---
A floor check with `comm` and process substitution reported two tests "lost"
between runs — yet a direct `jq` read of both results files proved both tests
were TIMEOUT in *each* run, in neither PASS list. The phantom lines were a
shell artefact, not a regression; acting on them would have sent a lane
chasing a loss that never happened. The ratchet's job is to catch real
regressions, and its results must be as verifiable as the code it protects:
when the floor check says a PASS was lost, ask the source data before
believing the comparison.

```bash
# the floor check that reported a phantom loss
comm -23 <(jq -r '.tests[] | select(.status=="PASS") | .id' A.json | sort) B-pass.txt

# the verification that settles it — one test, both runs, straight from the data
jq -r '.tests[] | select(.id | test("the-reported-id")) | "\(.status) \(.id)"' A.json B.json
```

## The rule

Treat a reported floor loss the way a lane treats a failing test: reproduce
it against the primary evidence (the results files) before responding. A
`comm` over process substitutions can echo lines a stray earlier command
left in the pipeline; `jq` against the `.tests[]` array cannot. The same
discipline applies in both directions — a "gained" line that is not in the
new run's PASS set is as phantom as a "lost" one. The floor is the campaign's
ratchet; a ratchet that cries wolf spends lane-hours on nothing.
