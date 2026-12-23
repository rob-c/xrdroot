---
title: "A PASS floor needs durations too; trust the lane that reverts itself"
kind: "discovery"
summary: "Wave 4 (82→84) slid two floor tests over the 300 s cap — a PASS ratchet needs durations, not just ids; and lane y2's oracle-measured self-reverts are the discipline to copy when bisecting."
tags: [campaign, perf-regression, ratchet, durations, oracle, self-revert, bisect, gtree]
created: "2026-12-20T00:09:41.734Z"
updated: "2026-12-20T00:09:41.734Z"
---
Wave 4 (7 lanes, 3 summaries, 4 cut off) took the suite 82 → 84 PASS and
broke two floor tests the other way: they still pass their assertions, but
**slower** — `testBulkApi` (197 s in run5) and `ntuple_limits` now time out,
and a perf commit itself is among the suspects. A PASS floor measured only
by status is blind to a test sliding toward the cap; the ratchet needs
durations too.

```text
the two faces of "no PASS lost"
status  : floor5.txt ids ⊆ rerun PASS ids            (held this wave)
seconds : each PASS's runtime vs the last run        (two slid: 197 s → 300+)
```

## The lane that measured itself wrong — the pattern to copy

Lane y2's report shows the discipline at its best: two of its own committed
ideas — a `GetColumnType` probe that ran user code, and a C++-reserved-word
column check — were *measured wrong against the ROOT 6.40.04 oracle*
(`Define("class")` is allowed; ROOT's own `dataframe_cache` defines
`"float"`), and it reverted both, leaving engine tests that pin the
behaviour. A lane that reverts its own work when the oracle disagrees is the
campaign working as designed: the oracle is the reference, not the lane's
intent. When bisecting a regression, read the lane reports for exactly these
self-reverts first — they mark where a measured-behaviour boundary sits.

## What the wake-turn did about the slow regressions

The performance regressions went to wave 5's first lane with the bisect
recipe: the 21 commits of the wave, per-test timing via `rootsuite --only`,
fix the slowdown or revert the offending commit with the reason. A
`comm` on PASS ids catches the status flip; a jq on `.tests[].seconds`
(or the run.log's timed lines) catches the slide before it becomes a
timeout. Freeze both in the floor: the ids *and* their durations.
