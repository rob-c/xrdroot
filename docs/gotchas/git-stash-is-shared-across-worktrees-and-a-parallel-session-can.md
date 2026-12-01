---
title: "git stash is shared across worktrees, and a parallel session can take yours"
kind: "gotcha"
summary: "git stash is one stack shared by all worktrees - a parallel session's stash can be popped into yours. Measure bases in a second worktree, never with stash."
tags: [git, worktree, stash, parallel-sessions, measurement]
created: "2026-11-30T22:55:32.726Z"
updated: "2026-11-30T22:55:32.726Z"
---
`git stash` is a single stack shared by every worktree of a repository, and this repository has several sessions working in parallel worktrees at once. A round that stashes its changes to measure the base, runs a long gate, and then pops "its" stash can pop another session's stash instead - applying a stranger's change to the round's tree and leaving the round's own changes in the stack. Tonight this both silently corrupted a measurement (the "mine" run executed at the base) and destroyed another session's work when the wrong stash was popped and its file checked out; the work was recovered from the printed "Dropped stash@{0} (sha)" line, which keeps the object alive, and re-stashed with a message naming where it came from.

Two nights later the same shared stack bit the other way round: a stash made in a round worktree was popped with the shell standing in the **session checkout**, because a backgrounded `cd X && … &` chain leaves the foreground shell in the directory it was in before the chain, and the pop restored the round's whole uncommitted state into another session's live tree. The recovery there was measured, not guessed: `git status` and `git diff` in both trees, the four clobbered files copied back to the worktree they came from, `git checkout --` on the session tree's copies, stray untracked files removed by name, and the affected tests re-run before anything was committed.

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

The pop can also land in the wrong **tree**: `cd X && A && B &` runs the whole chain in the background, and any command after `;` starts in the directory the shell was in before the chain - so after a bash call that ends in a worktree, the next call starts back in the session checkout, and a `git stash pop` typed there restores a round's work into a session that never asked for it.

## What to do

Never `git stash` in this repository: copy files between checkouts by name (`cp` the modified files plus any new fixtures), and verify with `git status --short` in *both* trees before and after any such move. To measure the base of a comparison, add a second worktree at the base commit (`git worktree add -d DIR <sha>`) and run the measurement there. If a wrong pop has already happened, the dropped-stash shas printed by `git stash pop` and `git stash drop` keep their objects alive for weeks: `git stash apply <sha>` recovers the destroyed change, and re-stashing it with a message that names its owner lets the other session find it. If a pop has landed in the wrong tree, measure before touching anything: `git status` and `git diff` in both trees, copy the foreign entries back to the checkout they came from, `git checkout --` the clobbered files, remove stray untracked files by name, and re-run the affected tests before committing.
