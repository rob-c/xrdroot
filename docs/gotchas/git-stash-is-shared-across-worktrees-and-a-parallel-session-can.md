---
title: "git stash is shared across worktrees, and a parallel session can take yours"
kind: "gotcha"
summary: "git stash is one stack shared by all worktrees - a parallel session's stash can be popped into yours. Measure bases in a second worktree, never with stash."
tags: [git, worktree, stash, parallel-sessions, measurement]
created: "2026-11-30T22:55:32.726Z"
updated: "2026-11-30T22:55:32.726Z"
---
`git stash` is a single stack shared by every worktree of a repository, and this repository has several sessions working in parallel worktrees at once. A round that stashes its changes to measure the base, runs a long gate, and then pops "its" stash can pop another session's stash instead - applying a stranger's change to the round's tree and leaving the round's own changes in the stack. Tonight this both silently corrupted a measurement (the "mine" run executed at the base) and destroyed another session's work when the wrong stash was popped and its file checked out; the work was recovered from the printed "Dropped stash@{0} (sha)" line, which keeps the object alive, and re-stashed with a message naming where it came from.

```mermaid
flowchart LR
    A["round stashes its 4 files"] --> B["4-minute base run"]
    B --> C["another session pushes its own stash"]
    C --> D["round pops stash@0"]
    D --> E["the other session's change lands in the round's tree"]
    E --> F["round's own changes still buried in the stack"]
```

## What happens

The stash list is repository state, not worktree state. Two sessions in two worktrees share one `refs/stash` stack, so `git stash` from either session pushes onto the same stack, and `git stash pop` takes whichever entry is on top - the other session's, if they stashed between your push and your pop. The failure is silent: the pop succeeds, the tree just holds someone else's change, and the next measurement runs the wrong code.

## What to do

To measure the base of a comparison, never stash: add a second worktree at the base commit (`git worktree add -d DIR <sha>`) and run the measurement there. If a wrong pop has already happened, the dropped-stash shas printed by `git stash pop` and `git stash drop` keep their objects alive for weeks: `git stash apply <sha>` recovers the destroyed change, and re-stashing it with a message that names its owner lets the other session find it.
