---
title: "Landing verified commits beside a loop that pushes every minute"
kind: "instruction"
summary: "Landing beside the Ralph loop: origin's versions win for shared files, verify against a pure-origin worktree, and fetch-merge-push in one command — there is no quiet window to wait for."
tags: [git, merge, concurrent-writer, landing, push, worktree]
created: "2026-12-01T14:55:12.020Z"
updated: "2026-12-01T14:55:12.020Z"
---
This checkout runs beside a Ralph loop that lands to origin/main continuously — a push every minute or two at full speed. A second session with its own verified commits cannot wait for a quiet moment (there is none) and cannot win a slow verify-then-push cycle: every gate run takes minutes, and by the time it finishes, origin has moved and the push is rejected as a non-fast-forward.

What lands is a merge of two lines that developed the same rounds in parallel, and the resolution has a policy that keeps it tractable.

## The merge policy

- **Origin's version wins for every file both lines touched** — the engines, the fitters, the gui, the tests. The loop's line is the continuously landed, CI-run one; the other line's copies of those files are its own earlier uncommitted work, stale beside it.
- **The other line's additions survive where origin never touched the file** — git's auto-merge keeps them. Verify with `git diff origin/main --stat` after the merge: every difference must be an intended addition, and the insertions-only shape is the sign it is.
- **Hybrids are the danger**: an auto-merge that combines both lines' changes to one file breaks both contracts. Find them by running the failing tests against *pure origin* in a worktree (`git worktree add --detach /tmp/xrdorigin origin/main`): a failure that reproduces there is inherited, not yours; the rest is your damage, and the fix is `git checkout origin/main -- <file>` for that whole area.

## The push procedure

Fetch, stash the other session's in-flight files, merge, pop, push — one shell command, no verification between merge and push (the push only races the next two minutes):

```bash
rm -f <untracked files the merge brings>   # origin now owns their content
git fetch origin -q && git stash -q && git merge origin/main --no-edit -q \
  && git stash pop -q && git push origin main
```

If the push is still rejected, origin moved mid-command: run the same line again. Untracked local files that origin has since committed abort the merge with "would be overwritten" — delete the local copy and retry.

## What to expect afterwards

The loop keeps working: its in-flight edits stay uncommitted in the shared checkout, and its next commits land on top of yours. The tutorials ratchet may report regressions the loop's own line carries (stdout drift it never ratcheted — the tutorials are not in CI's gate list); classify each against pure origin before treating it as yours.

```mermaid
flowchart TD
    A[verified local commits] --> B[merge origin/main]
    B --> C{"git diff origin/main --stat:<br/>only intended additions?"}
    C -- no --> D[checkout origin/main -- the hybrid area]
    D --> B
    C -- yes --> E[push, one command, no pause]
    E -- rejected --> F[origin moved again] --> B
    E -- accepted --> G[landed]
    H[failing test] --> I{reproduces on pure-origin worktree?}
    I -- yes --> J[inherited - the loop's line owns it]
    I -- no --> D
```
