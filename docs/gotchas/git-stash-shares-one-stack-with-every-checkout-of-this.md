---
title: "git stash shares one stack with every checkout of this repository"
kind: "gotcha"
summary: "Never `git stash` in this repository: the stack is shared with the session checkout, and a pop in the wrong directory (a backgrounded `cd` chain leaves the shell where it was) restores foreign work into another session's tree."
tags: [git, worktree, stash, shared-checkout, bash, recovery]
created: "2026-12-01T12:25:37.929Z"
updated: "2026-12-01T12:25:37.929Z"
---
A `git stash` made anywhere in the repository shares one stack with every other checkout of it - including the session checkout another session works in - and a `git stash pop` run with the wrong working directory restores another round's work into that session's tree. In round 197 a stash made in a round worktree was popped after a `busybox_job`/`&`-backgrounded `cd X && …` chain, so the foreground command ran in the directory the shell held before the chain, and the pop landed in `/Users/rcurrie/src/xrdroot` itself, overwriting four files of live work belonging to a different session.

## What happens

Two traps compose into this one, and either alone is enough to lose work. First, the stash stack is shared: `git stash` stores its entries in `refs/stash`, which is per *repository*, not per worktree, so any checkout can pop any session's entry and `git stash list` looks identical from all of them. Second, a backgrounded chain does not move the foreground shell: `cd X && A && B &` runs the whole chain in the background, and any command after `;` starts in the directory the shell was in *before* the chain. After a bash call that ends in a worktree, the next bash call starts back in the session checkout - and `cd` never carries between calls.

```text
round worktree                     session checkout (another session)
$ git stash push -m wip   ──┐
   (refs/stash is ONE       │  pop lands here if the shell's
    stack for the whole  ───┼─ directory is the session's
    repository)          ───┘  -> four files of foreign work
                                  overwrite live edits
```

## What to do

Never `git stash` in this repository: the loop's rule is to copy files between checkouts by name instead (`cp` the modified files plus any new fixtures), and to verify with `git status --short` in *both* trees before and after any such move. The recovery, if it happens anyway, is measured, not guessed: `git status` and `git diff` in both trees, copy the foreign entries back to the worktree they came from, `git checkout --` the clobbered files in the session tree, remove any stray untracked files by name, and rerun the affected tests before committing anything.
