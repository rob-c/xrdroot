---
title: "A wiring splice must be read back: attempt seven died of index ranges, not physics"
kind: "gotcha"
summary: "The seventh wiring attempt was reverted for a bad index-based splice, not a measurement; anchor edits by unique strings and read the diff back before running the suite."
tags: [pyminuit2, wiring, splice, reverted, port]
created: "2026-11-30T17:44:02.183Z"
updated: "2026-11-30T17:44:02.183Z"
---
The seventh attempt — the wholesale wiring of `MnMigrad` onto `seed_metric` → `line_search` → `davidon` — was **reverted for a different reason than the first six**: not measured red, but **spliced wrong**. A `t.index()`-based slice replaced 157 lines of the class body, silently deleting `_settled` and parts of the descent, and the first test run failed with `TypeError: MnMigrad.__init__() takes from 3 to 4 positional arguments`. `git checkout --` restored the file; 57 tests green again; `builder.py` (committed in `063c7050`) untouched.

```text
  attempts 1-6   measured red, each reverted            (see six-transplants doc)
  attempt 7     spliced wrong, reverted, NO measurement taken
  state after   5 failed / 119 passed; MnLineSearch landed and pinned
```

## The rule this adds

A text-splice that computes its range with `t.index(...)` **must be read back before the suite runs**. The working tree told the truth — `git diff --stat` said 157 lines changed where the edit was meant to touch a dozen — but the measurement ran first. The safe order, used by every change that did land this session: anchor by exact unique strings, print the diff, `import` the module, *then* measure.

## What the wiring commit must be

Everything is now in place except the splice itself: `seed_metric` (pinned), `line_search` (ported line for line, pinned: five calls to 1e-15), `davidon` (pinned), the two-point gradient step, and the acceptance criterion — `NFcn == 74` **and** the two `pol1` fits **and** Ifit **and** the fraction fitter, in one commit, green tree verified before any push. `MnUserTransformation`'s internal coordinates are the one piece not yet ported; for the unbounded fits among the five, internal == external, so the wiring can land for them first and the bounded transformations after.

```bash
PYTHONPATH=$PWD/src .venv/bin/python -c "import pyminuit2"   # before anything
git diff --stat                                                 # read it back
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit.py tests/test_pyminuit2_oracle.py tests/test_pyminuit2_builder.py
# 57 passed is the baseline the splice must not disturb.
```
