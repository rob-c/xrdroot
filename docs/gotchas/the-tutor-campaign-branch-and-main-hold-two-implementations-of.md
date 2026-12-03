---
title: "Two diverged lines in this repo need hunk-level integration, not a merge strategy"
kind: "gotcha"
summary: "Two diverged line pairs need hunk-level integration, not a merge flag: strategy flags fail 20–27 tests and a union of player.py leaves two behavioural clashes."
tags: [git, merge, tutor-campaign, player.py, minuit2, branching, gates]
created: "2026-12-03T13:20:42.462Z"
updated: "2026-12-03T22:56:09.635Z"
---
Two lines of work have diverged in this repository, and each pair needs a hunk-level integration rather than a merge strategy flag: `origin/tutor-campaign` against `origin/main`, and the shared checkout's local `main` (117 unpushed commits) against `origin/main`. Both pairs rewrote the same tree-drawing internals independently, so `--ours` and `--theirs` each break a different set of tests.

```mermaid
graph LR
  B["812057ff (campaign base)"] --> C["tutor-campaign: own tree/ntuple internals"]
  B --> M["origin/main: own tree/ntuple internals"]
  C --> X["22 conflicted files, ~51 hunks"]
  M --> X
  L["local main, 117 commits"] --> Y["4 conflicts: pyproject, trees/core, trees/player, trees/tree"]
  O["origin/main, 27 commits"] --> Y
```

## Measured, on 2026-12-03

`git merge tutor-campaign --no-edit` on `origin/main`: 22 conflicted files. Resolving them with `--ours` everywhere leaves 20 failing tests; `--theirs` elsewhere drops main's `TTreeIndex`, attribute-set, token and `RNTupleImporter` work. The campaign's unique fixes are absent from `origin/main` — `git grep -l _character_joined origin/main` finds nothing, nor `TDatime._from_text`, `TSpline3`, `LEADING_ORIGIN`, `RooHistConstraint.selfNormalized`, `RooMCStudy.constraint_terms`.

Merging local `main` into `origin/main` is smaller but the same shape: four textual conflicts (`pyproject.toml`, `pyroot/trees/{core,player,tree}.py`) that union cleanly, and then **two behavioural clashes** the text cannot show. `src/xrdroot/pyroot/trees/player.py` carries two shapes of `_evaluated`/`_joined_values` — main's with `_row_widths` for element-wise cuts, origin's with `_view(f"{text} {selection}")` for a shorter indexed friend; taking either side whole fails the other's tests (main's fails 20, origin's fails 27), and the union of both passes all but two. One of those two is `tests/test_gui_bench_workbench.py`, where main's workbench refuses its Gaussian ("the fit did not settle on an answer") while the same fit settles through origin's plain `TF1.Fit` path: main's `gui/bench` recipe meets origin's newer Minuit2 plumbing.

## How to land them

Run the merge in a scratch worktree (`git worktree add /tmp/xrd-land -b <name> main`), never in the shared checkout, which carries a dirty tree from other sessions. Resolve the four textual conflicts by union, then run `pytest -q -n 2 --ignore=tests/test_tmva_learn_networks.py --ignore=tests/test_pyroot_glviewer.py --ignore=tests/test_gui_glviewer_view.py`; the two behavioural clashes above are what remains, and each is a design decision for whoever owns `player.py` (one `_evaluated` shape with both features) and the GUI fit recipe. Push nothing until the suite is clean: `docs/rules/a-gate-piped-through-tail-never-stops-the-commit-chain.md`.
