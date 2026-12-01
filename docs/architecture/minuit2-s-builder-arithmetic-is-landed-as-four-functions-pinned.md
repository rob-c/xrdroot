---
title: "Minuit2's builder arithmetic is landed as four functions, pinned, and not yet wired"
kind: "architecture"
summary: "Minuit2's builder arithmetic now exists as four pure functions in src/pyminuit2/builder.py with nine formula-pinned tests, deliberately not yet driving MnMigrad; wiring them is the next commit that must move all five reds at once."
tags: [pyminuit2, minuit2, builder, architecture, port]
created: "2026-11-30T16:20:58.172Z"
updated: "2026-11-30T16:20:58.172Z"
---
The port of Minuit2's variable-metric builder has started as **`src/pyminuit2/builder.py`**: four pure functions, each checked against the formula it comes from, and nothing wired into `MnMigrad` yet. That split is deliberate — the wiring changes every number the suite measures, so the arithmetic is landed and pinned first, and the wiring becomes its own commit with its own before/after.

```text
  builder.py            seed_metric  parabola  davidon  nearest_positive_definite
  tests/…builder.py     9 tests      each asserts the formula, not a fit's output
  MnMigrad              still its own descent; unchanged, so 5 failed / 107 passed stays
```

## What each piece is, and the test that pins it

| function | Minuit2's own | pinned by |
|---|---|---|
| `seed_metric(errors, up)` | `MnSeedGenerator`: `2 * up * step**2` on the diagonal | `test_the_seed_metric_is_two_up_times_the_step_squared` |
| `parabola(value, slope, step, ahead)` | `MnLineSearch::Parabola`'s foot; `None` when the curvature is not positive | `test_the_line_search_finds_the_foot_of_a_known_parabola`, `test_a_line_that_does_not_turn_upward_has_no_foot` |
| `davidon(metric, moved, change)` | `DavidonErrorUpdater`, with Minuit's "not positively curved teaches nothing" skip | `test_an_update_on_the_right_curvature_leaves_the_metric_alone`, `test_a_wrong_curvature_is_brought_to_the_surfaces_own_one` |
| `nearest_positive_definite(metric, floor)` | `MnPosDef`: lift a direction the update took below zero | `test_a_negative_direction_is_lifted_back_to_positive_definite`, `test_a_healthy_metric_is_left_exactly_as_it_was` |

## The property that makes the Davidon test meaningful

For `f = x**2` the inverse Hessian is `0.5` and the gradient changes by twice the step, so the formula must return `0.5` **both** when it starts there and when it starts at `1.0`. That is a fixed-point check rather than a value copied from a run — and it caught my first attempt, which expected `3.0` from an arithmetic slip.

## What the wiring must then show

`MnMigrad` driven by these four instead of its own `_seeded`/`_search`/`_bfgs` must move, in one commit: `test_pyroot_minuit2.py::test_migrad_finds_the_minimum_in_the_calls_roots_minuit2_takes` (`NFcn` 247 → 74), the two `pol1` fits at `rtol=1e-9`, the Ifit example and the fraction fitter's degenerate first fraction. That is the criterion: **the five together, or the wiring is not Minuit2's.**

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_pyminuit2_builder.py
# 9 passed
```
