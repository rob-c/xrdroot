---
title: "Integrating a lane campaign: unmerged paths, twin features and the PASS floor"
kind: "discovery"
summary: "Wave-1 integration of 16 lanes' 5 branches: check for unmerged paths first, run every merged file's repo tests (a lane committed tree.py reading a field its own commit never added), and freeze a PASS floor after every wave — cross-lane churn in shared files cost 7 PASSes."
tags: [campaign, merge, gtree, worktree, regression, floor, ratchet, lanes]
created: "2026-12-19T17:30:28.534Z"
updated: "2026-12-19T17:30:28.534Z"
---
Wave 1 of the gtest/tree campaign (16 lanes, ~731M tokens) landed ~60 commits
and took the suite from 45 to 54 PASS, halving the refusals. The integration
afterwards — merging 5 branches across two repositories — found four things
worth writing down for the next campaign.

```text
the merge forest after wave 1
┌─ xrdroot  fix/gtree  ◄── fix/gtree-l08 (3) ◄── fix/gtree-l16 (8) ◄── fix/gtree-l14 (5)
│                         + one uncommitted WIP (the parent-lane registry wiring,
│                           left at budget end: landed as 181278b3 after its tests passed)
└─ pycxx    ios-base-state ◄── lane 11/12 commits ◄── l16-translator-fixes (3+1)
                              ◄── feat/platform-model (2, a separate commission)
kit: /tmp/xr-gtree/pyrootfile is a REAL CLONE now (lane 13 moved its repo in,
     branch lane13-pages) — pip-installed engines can be replaced this way
```

## What bit during integration

- **A botched merge left the shared worktree uncommittable.** An earlier merge
  left unmerged paths (`pyrntuple/src/...` — an engine renamed out of
  existence) and 5,958 lines of conflict markers in `winfo.py`. Lanes worked
  around it; some by moving to their own worktrees, which is why the branch
  list grew. Check `git status` for unmerged paths before blaming a lane.
- **Two lanes implemented the same feature independently.** `TIOFeatures`
  exists twice — lane 14's `f62a09dc` and lane 15's `c58423d6` — with the same
  values, different docstrings and helper names. The merge conflict was
  resolved to the version the already-merged tests assert; the loser's API
  surface (string feature names, `_complain`) was discarded. Next time: one
  lane's roster should name a feature once.
- **A field referenced but never added.** `tree.py` read `leaf.letter` while
  its own leaflist commit added only `recipe` — a lane's edit that another
  lane's wholesale `git add` swept away, or a file simply committed
  incomplete. The 24 test failures it caused surfaced only at merge time:
  **run the repo tests of every merged file before pushing the merged
  branch**, not just the lane's own reruns.
- **Wave 1 lost 7 PASSes to cross-lane churn** — all in `frame.py`, which
  four lanes' features passed through (eager Cache, PassAsVec, progress bar,
  graph titles). The floor check (`floor2.txt`, 54 ids, `comm` against the
  rerun's PASS list) is what caught them; a regression lane now owns
  restoring them. **Freeze the floor after every wave and check it against
  every full rerun.**

## What worked, unchanged

The per-lane discipline held: lanes that committed with explicit pathspecs on
their own branches (`fix/gtree-l14`, `fix/gtree-l16`) merged cleanly; the one
lane whose edit was swept into another's commit is the one that caused the
merge-time breakage. Wave 2 (11 lanes, run `gtree-wave2`) keeps the same
brief with the regression discipline added and the engine-clone pattern
(lane 13's pyrootfile, now pyrdf) generalised to any pip-installed engine.
