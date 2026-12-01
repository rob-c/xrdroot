---
title: "Cherry-pick the plus, read main's decisions, and prove the flake on the unchanged tree"
kind: "discovery"
summary: "Landing on main: git cherry found 24 shadow commits in local main (merging them meant 85 red tests); origin had answered rows 2 and 4 with its own painters and gui engine; the TMVA dice are an unseeded shuffle proven pre-existing."
tags: [landing, merge, shadows, flake, tmva, unification, main]
created: "2026-12-01T01:47:38.674Z"
updated: "2026-12-01T01:47:38.674Z"
---
Landing a feature branch on main taught three things in one session, all about what "the source of truth" means when three lineages move at once. The landing pushed as `d221f698..ae8c1791` on origin/main: the `_xrd` seam and `Pad.picture()` cherry-picked (2884e02e, c4375b8b), the decision doc rewritten for main's reality (ebfcfc12, b11b7d07), and a sub-pad test that walks the one row-3 branch the canvas-level tests missed (ae8c1791). CI on the push fails on exactly the five tests the previous main push failed on — the operator's documented standing red — with the failure sets verified identical.

## `git cherry` finds the shadows before they bite

Local main carried 26 unpushed commits; 24 were pre-rebase shadows — same messages, same content, different hashes — of work origin/main already had, evolved further. Merging all 26 anyway mixed stale hunks over the evolved fit stack and 85 tests went red; the tell was one extra "top-level p.d.f evaluates to NaN" from RooFit's value cache. `git cherry -v origin/main main` marks each commit `+` (genuinely new) or `-` (patch-equivalent upstream); only PyFoam and one rename commit were `+`. Land the `+` commits, never the `-` ones.

```text
origin/main ──┬── rounds 192-193, gui engine, painters ──►  (the truth)
              └── (merge base)
local main ──── 24 shadow commits (pre-rebase copies) + PyFoam + 1 rename
                        ^ merge these = 85 red tests
feat branch ─── the four unification rows, written against a base
               that origin has since answered differently
```

## Read main's decisions before landing a parallel answer

The branch's rows 2 and 4 (collapsing `pyroot/painting.py` onto the seam; the Qt widget tree from the audit branch) were implemented against problems origin had meanwhile solved its own way: a painter interface (`docs/decisions/drawing-goes-through-a-painter-interface-not-a-wrapper.md`) and a recorded-widgets gui engine (`docs/architecture/both-backends-carry-the-pad-picture-and-what-is-really.md`, PySide6 as a dependency). Landing them would have shadowed origin's class names — its own tests (test_gui_render, structs_and_widgets) went red the moment the port's gather entry won. What landed: only the rows whose subjects were still missing on main.

## Prove a flake on the unchanged tree, never argue it

The landing's full-suite run failed six TMVA deep-network tests the branch never touched. The mechanism: `tmva/batches.py:161` `np.random.default_rng(set_seed or None)` — a `RandomSeed=0` option means an entropic shuffle, so validation splits (and everything trained on them) are per-process dice; `tmva/methods/dl.py` seeds weight init deterministically, so only the shuffle varies. The proof was running the same suite on pure origin/main twice: its second run failed four of the same tests. An unseeded `or None` in a shuffle is a loaded die in the suite; the tests that gamble on it are test_tmva_learn_networks's deep-network set.

## What is left where

Local main is now 24 shadows behind the truth plus one genuine PyFoam commit (`b6e628d1`) waiting to be rebased onto the new main. The branch `feat/tree-maths-tail` keeps its whole world — trees/tmva/painting extras and the Qt port — for the day main wants any of it; the plotly-interactive embed for LEGO/SURF/ISO remains a future row against `xrdroot.gui`, not a port of the audit branch's widgets.
