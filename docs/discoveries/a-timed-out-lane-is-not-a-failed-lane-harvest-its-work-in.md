---
title: "A timed-out lane is not a failed lane — harvest its work-in-progress"
kind: "discovery"
summary: "Nine of eleven wave-2 lanes timed out yet landed their work: a timed-out lane delivers commits, partial reports and dirty work-in-progress — triage the worktrees, never trust the NULL summaries, and freeze a PASS floor each wave (54 → 69 PASS, zero regressions)."
tags: [campaign, timeouts, triage, wip, worktree, floor, gtree, lanes]
created: "2026-12-19T19:40:35.016Z"
updated: "2026-12-19T19:40:35.016Z"
---
Wave 2 of the gtest/tree campaign (11 lanes, one hour each) took the suite
from 54 to **69 PASS** with zero regressions, and left the campaign's most
useful operational finding: nine of eleven lanes hit their budget mid-flight
and returned NULL results — yet almost all of them had already landed their
commits, written partial reports, and left their in-progress work sitting in
the worktrees. A timed-out lane is not a failed lane; it is a lane whose
deliverables arrive as work-in-progress instead of a summary.

```text
wave 2's harvest, from 11 lanes of which 9 timed out
  returned summaries: 2 (w1, w5)          reports on disk: 6
  commits on fix/gtree: 27                pycxx gtree-wave2: 1 commit
  pyrdf clone created (v2.2.1 + 1)        uncommitted WIP: 6 xrdroot files,
                                          6 pycxx files (staged + dirty)
  suite: 54 -> 69 PASS, floor3 = 69 ids, all 7 must-restore PASS
```

## What to do with a timed-out lane's leavings

- **Triage, don't discard.** Each dirty or staged file belongs to a named
  lane's ownership: the diff, the tests of the files it touches, and a
  keep-or-discard decision — the same evidence discipline as a delivered
  commit, minus the summary. Wave 3 gives each WIP file to the lane that owns
  that area as its first duty.
- **The NULL result says nothing about the work.** The workflow result array
  showed nine nulls; the repositories showed 27 commits. Poll the worktrees
  (`git log --oneline <tip>..<branch>`, `git status --porcelain`), not the
  summaries, for what a lane actually did.
- **Budget the next wave on the same clock anyway.** Two of eleven lanes
  finished within the hour; the rest still moved their tests most of the way
  (testBulkApi: TIMEOUT → PASS; the 7 regressed PASSes restored; ntuple_zip
  flipped to PASS from a lane that never reported). The one-hour lane budget
  buys progress, not completion — plan the wave loop as harvest → triage →
  next wave, and freeze a floor at every step so none of it is lost.

The per-wave cadence that worked: harvest the reports and branches, clear
unmerged paths, run every merged file's repo tests, freeze the PASS floor,
rerun the whole 136, and roster the residue by root cause. Wave 3
(gtree-wave3, 9 lanes) runs it over the remaining 67.
