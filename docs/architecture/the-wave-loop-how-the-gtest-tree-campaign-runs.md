---
title: "The wave loop: how the gtest/tree campaign runs"
kind: "architecture"
summary: "The campaign machine: freeze the floor, roster by root cause, run lanes, harvest the worktrees not the summaries, triage the leavings, merge with smoke tests, zombie check, full rerun with the duration ratchet — the map to each rule's full doc."
tags: [campaign, wave-loop, architecture, ratchet, lanes, harvest, triage, gtree]
created: "2026-12-20T16:56:33.547Z"
updated: "2026-12-20T16:56:33.547Z"
---
The gtest/tree campaign has settled into a repeatable machine that any fresh
clone can run: each wave is a fixed loop of brief → lanes → harvest → triage
→ measure → floor → next wave. It has taken the suite 45 → 91 PASS of 136
across eight waves (~200 lane-commits, three engine repositories) with every
regression caught by the ratchet and every cut-off lane's work recovered.
The rules below are the machine; each is recorded in full elsewhere in
docs/, this is the map.

```mermaid
flowchart TD
    A[freeze floor: PASS ids + durations] --> B[roster the residue by root cause,\n6-11 lanes, ownership disjoint]
    B --> C[lanes run: failing-test-first,\nreports kept current,\nexplicit pathspecs]
    C -->|budget cuts some lanes| D[harvest: reports + branches + commits,\nNEVER the NULL summaries]
    D --> E[triage the leavings: dirty files,\nstashes, untracked tests -\neach assigned to its owner]
    E --> F[merge; smoke-import every resolution;\nengine suite + merged-file tests]
    F --> G[zombie check:\nps aux | rg 'xrdroot run']
    G --> H[full rerun; floor check:\nstatus AND durations]
    H -->|PASSes remain| A
    H -->|136/136| I[done]
```

## The pieces and where their rules live

- **The kit** — a worktree run resolves its engines from siblings: build the
  kit first or every test dies on stale site-packages
  (`docs/discoveries/a-rootsuite-worktree-needs-an-engine-kit-beside-it.md`).
- **The lanes** — one hour each, briefs carry the floor and the prior-art
  reports; a timed-out lane delivers WIP, not failure: triage its worktree
  (`docs/discoveries/a-timed-out-lane-is-not-a-failed-lane-harvest-its-work-in.md`).
- **The harvest** — poll repositories, not summaries; smoke-import every
  conflict resolution; run every merged file's tests
  (`docs/discoveries/integrating-a-lane-campaign-unmerged-paths-twin-features-and.md`,
  `docs/discoveries/smoke-import-every-merge-resolution-nothing-that-raises-belongs.md`).
- **The ratchet** — PASS ids *and* durations, frozen after every wave; a
  packaged patch needs its neighbours rerun
  (`docs/discoveries/a-pass-floor-needs-durations-too-trust-the-lane-that-reverts.md`,
  `docs/gotchas/a-packaged-patch-needs-its-neighbours-rerun-not-just-its-own.md`).
- **The box** — check for orphaned lane processes before measuring
  (`docs/gotchas/a-dead-lane-leaves-zombie-test-processes-check-the-table-before.md`).

## The convergence shape

Late waves need fewer lanes (16 → 11 → 9 → 7 → 6) and go deeper per test:
the first waves unblocked parse refusals wholesale; the last ones build
single features (multi-representation columns, a tool port) verified against
the ROOT 6.40.04 oracle. Expect ~1-3 PASS flips per lane-hour at this depth,
and re-verify a lane's "measured to N/M" patches on the shared tree — the
lane measured them against its own working state.
