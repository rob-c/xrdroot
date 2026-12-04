---
title: "Merging the shared main into origin/main, and what the campaign merge still costs"
kind: "gotcha"
summary: "Local main is merged with origin/main and pushed green; merging tutor-campaign on top conflicts in 34 files, so measure per file whether the campaign's lines are already upstream before choosing a side."
tags: [git, merge, main, tutor-campaign, player.py, minuit2, gates]
created: "2026-12-03T13:20:42.462Z"
updated: "2026-12-04T00:46:48.288Z"
---
The shared checkout's local `main` (117 unpushed commits) is now merged with `origin/main` and pushed (`6438f63e`), with every gate green. Merging the `tutor-campaign` branch on top is a different problem: 34 conflicted files, and a per-file measurement shows where the campaign's work is already upstream and where it is unique.

```mermaid
graph LR
  L["local main, 117 commits"] --> P["origin/main 6438f63e: merged, gates green"]
  O["origin/main, 27+ commits"] --> P
  C["tutor-campaign, 65 commits"] --> Q["34 conflicted files"]
  P --> Q
```

## What landed, and how

The four textual conflicts between the two `main` lines were resolved by union (`pyproject.toml` module lists, `pyroot/trees/core.py` imports, `pyroot/trees/tree.py` = origin's `_copy_to_fill()` with main's `_selection_aliases()`, `pyroot/trees/player.py` = origin's file with main's `_row_widths`/`_flat`/`GetMinimum`/`GetMaximum`/`_extreme`/`_leaf` grafted in and main's session aliases passed in `_evaluated`/`_draw_list`/`Scan`). Two behavioural clashes needed a decision, not a merge: Minuit status 1 is `HasMadePosDefCovar()` and ROOT draws it, so `gui/bench/_fits.py` accepts 0 and 1; and a friend alias must match at the start of a dotted name, so a proxy script called `there.C` is not a friend called `there` (`pyroot/trees/friends.py`).

Gates at the push: `pytest -n 2` minus the three files this box cannot run in one invocation → 18,360 passed, and those three (44, 28, 18 tests) passed serially; ruff, mypy strict (the 3 errors in `pyrntuple`/`pyntuple` are pre-existing on `origin/main`, verified in a clean worktree), components, maintainability, `mkdocs --strict`.

## Merging the campaign, measured

`git merge tutor-campaign` on the new main conflicts in 34 files. For each, count the campaign's added lines that also appear in main's version (`git diff -U0 <base> tutor-campaign -- FILE` against `git show HEAD:FILE`): the documentation and `tests/test_pyroot_files.py` (56/57) and `test_pyroot_macro.py` (82/88) are already upstream, so main's side wins there; `pyproject.toml`, `cppstd/strings.py`, `function/rootmath.py`, `geom/gdml.py`, `trees/store.py`, `trees/tree.py`, `tests/test_tree_draw.py` have nothing of the campaign in main and are the campaign's alone; and the campaign's own subsystems — `wtree.py` (229 added lines, 36 upstream), `treedraw.py` (216/54), `ntuple/model.py` (82/21), `splines.py` (206/30) — need a hunk-level union with main's newer `TTreeIndex`, attribute-set, token, importer and proxygen work.
