---
title: "Two sessions rewrote the same modules; a hunk merge cannot land them"
kind: "gotcha"
summary: "When main is 256 commits ahead and both sides rewrote the same modules, `-X ours`, `rebase` and per-file `merge-file` all leave a tree neither side's tests pass; decide the base per file and re-apply the other side's additions by hand."
tags: [git, merge, workflow, cppstd, pycxx]
created: "2026-11-29T13:19:26.499Z"
updated: "2026-11-29T13:19:26.499Z"
---
`origin/main` was **256 commits ahead** when this session's eight commits were ready, and the two branches had each rewritten the same modules: `cppstd/{random,objects,containers,cells}.py`, `pycxx/emit_*.py`, `pycint/dialect.py`, `pyroot/core/{rmath,strings}.py`, `rdf/actions.py`. A `git merge -X ours`, a `git rebase`, and a per-file `git merge-file` union were each tried; all three left a tree that neither side's tests pass, because both sides *deleted the functions the other added* in the same regions.

```text
$ git fetch origin && git rev-list --count HEAD..origin/main
256
$ git diff --name-only $(git merge-base HEAD origin/main) origin/main | wc -l
284          # and 108 of those paths also changed here: 84 identical, 24 differing
$ git merge -X ours origin/main && mypy
src/xrdroot/pyroot/core/rmath.py:818: error: Name "_linear" is not defined
$ git merge-file ours base theirs   # per file: 0-3 conflict hunks, but a clean merge still drops one side's deletions
```

## What each file actually needs

Not a merge tool's output: a **per-file union decided by hand**. For every one of the 24 files, one side's version is the base (whichever is larger and self-consistent), and the *other* side's additions are re-applied as code: `random.py` wanted this branch's engines plus main's `min`/`max`/`reset` and its "wider than the engine" refusal; `containers.py` wanted this branch's containers plus main's one `uniform_int_distribution` line; `emit_calls.py` wanted this branch's file plus main's `_named_symbol_call`, `_own_member_call` and `_rest_of_a_stream`. The residue is always the same shape: a helper one side renamed or deleted and the other still calls (`_linear`, `text_char`, `ARITHMETIC_WRAPS`, `KnownCall`).

## The order that avoids the mess

Rebase *before* the first commit of a session (`git fetch origin; git log --oneline HEAD..origin/main`), and when a function exists on both sides, decide which is the base **per file**, never per hunk. Working branches: `backup/core-primitives-local` (this session's eight commits) and `merge-core` (the union so far) are both on `origin`; `main` was left untouched.
