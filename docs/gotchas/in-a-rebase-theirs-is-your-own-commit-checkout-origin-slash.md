---
title: "In a rebase, --theirs is your own commit"
kind: "gotcha"
summary: "In a rebase, `git checkout --theirs` takes YOUR replayed commit, not the new base. Take upstream's side by ref (`git checkout origin/main -- FILE`); the stash-diff gate catches a wrong-side resolution."
tags: [git, rebase, conflicts, ours-theirs]
created: "2026-12-01T22:55:58.781Z"
updated: "2026-12-01T22:55:58.781Z"
---
During a rebase, `git checkout --theirs FILE` takes the commit being REPLAYED (yours), not the new base — the merge meanings of ours/theirs are inverted in rebases. In the tutorials campaign this silently kept a stale own design over upstream's current one; the only clue was an upstream-fixed test still failing on the rebased branch, and `git diff origin/main HEAD` showing my side's old docstring on the `-`/`+` swap.

## The rule

When a rebase conflict should take upstream's version, use `git checkout origin/main -- FILE` (name the side explicitly by ref), never `--theirs`. To verify after the fact that a whole design was taken, read `git diff origin/main HEAD -- FILE` and check the `-` side (origin/main) is the design you intended to keep.

## How the mistake was caught

The full-suite failure-set diff against upstream's own run at the same commit is what surfaced it: one test upstream had fixed (the lazy-TRint gApplication one) still failed on the rebased branch. A conflict resolution is a semantic change the marked-conflict machinery does not review — the stash-diff gate is the review.
