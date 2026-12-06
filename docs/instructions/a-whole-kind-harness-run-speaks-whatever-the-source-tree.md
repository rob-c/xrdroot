---
title: "A whole-kind harness run speaks whatever the source tree says at each test"
kind: "instruction"
summary: "Never edit the source tree while a whole-kind rootsuite run is going; each test imports the tree live, so a mid-run edit leaves the run on two versions and its figures are not quotable as at-the-tip."
tags: [rootsuite, harness, coverage, round-discipline]
created: "2026-12-06T09:47:18.967Z"
updated: "2026-12-06T09:47:18.967Z"
---
A whole-kind rootsuite run imports the source tree live: each test's subprocess resolves `--xrdroot-src`'s modules at its own import time, so editing the tree mid-run leaves the run speaking two versions. Round 215 launched its io run before a maintainability refactor landed and the run finished on the new code — a set-diff against the base could not be trusted as "at the tip", and the round had to pay for both runs twice. Finish the code first, then launch the runs; if a refactor arrives while one runs, let it finish and re-run at the tip before quoting the figures.

## What happens

Each rootsuite test runs in its own process, importing xrdroot from the path `--xrdroot-src` names — the live files, not a frozen copy. A test that ran before an edit and one that ran after it exercised different code, so the run's `results.json` describes neither version. The set-diff can even look right (round 215's moved exactly the two expected rows), but the figures are not quotable as "at the tip", and the round's record needs them to be.

## What to do

Sequence a round as: fix code, run the static gates, then launch the whole-kind runs, and leave the tree alone until they finish. If a refactor must land while a run is in flight, let the run finish for its early signal, then re-run at the final tip before quoting. Base runs are exempt from edits only because they are pinned to a detached worktree at the base commit — launch them from there, never from the round's own tree.

```text
round flow
    fix code ──► static gates ──► harness runs (io whole, tree whole, family)
                      │                        │
                      └── an edit here ────────┴──► the run straddles two versions
                                                       ──► re-run at the tip
```
