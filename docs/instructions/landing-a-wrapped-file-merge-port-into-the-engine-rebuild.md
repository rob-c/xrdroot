---
title: "Landing a wrapped-file merge: port into the engine, rebuild wrappers from the AST"
kind: "instruction"
summary: "How to merge a line that improved files another line wrapped: keep the wrappers, port the diffs into the engines, rebuild wrapper re-exports from the engine AST-diff - never from dir()"
tags: [merge, engines, wrappers, landing, git, pycxx, pyrntuple]
created: "2026-12-04T00:24:00.668Z"
updated: "2026-12-04T00:24:00.668Z"
---
When another line of work has kept improving the same files that a later
extraction wrapped — the engine breakout happens in one clone while the
writer rounds grind on in another — a merge of the two must keep the
wrappers and **port the other line's changes into the engines**, and the
discriminator for what a wrapper re-exports is AST-defined names, not
`dir()`.

```text
their origin/main ── improved src/xrdroot/pycxx/*, src/pyntuple/*, writer
my local main      ── wrapped those same files over pycxx/pycppstd/pyrntuple
        │ merge
        ▼
keep MY wrapper ── port their diff into the ENGINE file ── rebuild the
                   (git diff base theirs |                 wrapper's list:
                    git apply, rejects = import            AST-defined then,
                    hunks, hand-fix in the                 AST-defined now
                    engine's as-import style)
```

## The procedure that worked

1. `git checkout --ours` every wrapper-vs-in-place conflict, then port:
   `git diff $(git merge-base) origin/main -- <host file>` rewritten to the
   engine path and `git apply --reject`. The rejects are always the import
   hunks — apply them by hand in the engine's `X as X` re-export style.
2. Rebuild every wrapper's re-export list as: its state in the
   last-known-good commit, plus names the engine newly defines, minus names
   the engine no longer defines — **both sides computed from the AST of the
   engine file at the two revisions** (top-level functions, classes,
   assignments). One Python script did all 92 wrappers in one pass.
3. A brand-new module on their side (contraction) becomes an engine module
   verbatim if it has no upward imports, with a fresh wrapper generated
   from the same AST-defined names.

## The two scripts that fought, and why the second was wrong

A first pass added AST-defined names to wrappers; a second "cleanup" pass
pruned wrapper re-exports of names not AST-defined in the engine — which
gutted every wrapper whose engine is itself a star-wrapper (runtime
`cstdio`, `streams` — nothing is AST-defined there, so every re-export
looked stale) and stripped the engines' imported names from ordinary
wrappers. A `dir()`-based restorer then re-added import-only names and
private aliases (`from .strings import npos as _npos`) that the wrappers
must never list. The recovery was step 2 above, run from the known-good
commit: `git show <good>:wrapper` as the base, adjusted only by the
engine's AST-diff. `dir()` cannot distinguish a module's own names from
the ones it imports; the AST can.

## Two semantic traps in the same merge

- The char-leaf first-character code and the jagged row widths both lived
  in `player.py`'s value path: the merged `_flat` keeps the Jagged branch
  and folds their string handling into the plain branch.
- Minuit status 1 ("covariance made positive definite") is a settled fit:
  the workbench gate that read `status != 0` as "did not settle" broke the
  moment the new MIGRAD reported the honest status; accept 0 and 1, refuse
  from 2 (`gui/bench/_fits.py::_doubted`).

## And the landing discipline

The remote may move while a long suite runs: the first push was rejected
with six new commits sitting on origin. Land in a loop — fetch, merge
(same pattern, usually a two-file delta), quick gates, push — and check
`git rev-list --count origin/main..HEAD` is zero before watching CI.
