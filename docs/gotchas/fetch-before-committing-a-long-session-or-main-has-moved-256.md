---
title: "Fetch before committing: main moved 256 commits and -X ours broke the merge"
kind: "gotcha"
summary: "`origin/main` can advance by hundreds of commits while a session works; fetch first, and never resolve the resulting divergence with `git merge -X ours`, which mixes hunks and leaves both sides' references dangling."
tags: [git, merge, workflow, ci]
created: "2026-11-29T12:56:32.819Z"
updated: "2026-11-29T12:56:32.819Z"
---
`origin/main` had advanced by **256 commits** while this session worked (base `a4db7be3`, ours 8, theirs 256), touching the same modules: `cppstd/random.py`, `cppstd/objects.py`, `cppstd/containers.py`, the translator's emitters, `pyroot/core/rmath.py`, and three test files. Pushing was refused ("tip of your current branch is behind"), and `git rebase origin/main` conflicted in `cppstd/cells.py` and `cppstd/random.py` before the other 22 overlapping files even came up.

```text
$ git fetch origin && git rev-list --count HEAD..origin/main
256
$ git diff --name-only HEAD~6..HEAD | sort > ours; git diff --name-only HEAD...origin/main | sort > theirs
$ comm -12 ours theirs | wc -l
108      # overlapping paths; 84 of them byte-identical, 24 differ
$ git merge -X ours origin/main && mypy
src/xrdroot/pyroot/core/rmath.py:818: error: Name "_linear" is not defined
Found 8 errors in 3 files          # -X ours mixes hunks and leaves both sides' references
```

## What to do before a session's first commit

`git fetch origin && git log --oneline HEAD..origin/main` **before** staging anything. If it is non-empty, decide the integration first: a long session's own commits are then rebased onto a base that already contains the other session's work, and the overlap is visible while the code is still in one piece.

## Why `-X ours` is not the answer

`-X ours` resolves *conflicting hunks* by keeping our side, but a file where both sides changed adjacent regions still takes their non-conflicting hunks — so `pyroot/core/rmath.py` came out with a call to `_linear`, a helper only their version had removed. `mypy` found it in seconds; `pytest` would have found more. A correct integration here is per-file: take one side's file whole, then re-apply the other side's *additions* by diffing the two versions, and re-run the gates before pushing.

## The state that was left

The eight local commits stayed on local `main` and were pushed as `backup/core-primitives-local` (now `origin/backup/core-primitives-local`) so the work is safe off-machine; `origin/main` was not touched. `git push origin main` still needs the per-file merge above.
