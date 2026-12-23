---
title: "A timed-out worker run is revived from its worktree, not restarted"
kind: "gotcha"
summary: "A timed-out subagent run is revived with subagent action \"resume\" from its persisted session after inspecting its git worktree — the worktree holds the real progress, and a replacement would clobber it."
tags: [subagents, timeout, revive, worktrees, pycxx, resume-first]
created: "2026-12-19T01:34:39.486Z"
updated: "2026-12-19T01:34:39.486Z"
---
A worker run that times out is not lost work: the 30-minute deadline killed both retry runs, but each one's git worktree held real committed progress — streams had two landed commits plus its granted one-liners uncommitted, stdlib-cmath two commits plus its wiring test. The durable record of a subagent's work is the worktree and the persisted child session, not the run's status line.

## The revive protocol

```bash
git -C /tmp/pycxx-w-<area> log --oneline -2   # what actually landed
git -C /tmp/pycxx-w-<area> status -s          # what is written but uncommitted
```

1. Inspect the worktree first — a "failed" run is usually a run that ran out of clock, not one that stopped making progress.
2. Revive, don't replace: `subagent({ action: "resume", id: "<run id>", message: ... })` continues the persisted child session; a fresh launch would redo and possibly clobber the uncommitted work.
3. The resume message names the exact state — branch, HEAD hash, the uncommitted files and what each was for — so the revived worker verifies and finishes instead of re-probing.
4. The revived run detaches with its own wake; the parent does not poll.

The two revives here (streams → `79c8194e`, stdlib-cmath → `b3439626`) picked up exactly where the sessions left off.
