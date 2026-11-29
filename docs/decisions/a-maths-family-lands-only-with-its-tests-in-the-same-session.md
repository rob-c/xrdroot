---
title: "A maths family lands only with its tests in the same session"
kind: "decision"
summary: "Maths batches fall to the 100% coverage gate, not to difficulty: land one family with its tests per session, and here is the order and size of each."
tags: [maths, coverage, minuit2, mathcore, mathmore, planning]
created: "2026-11-29T18:39:53.244Z"
updated: "2026-11-29T18:39:53.244Z"
---
The remaining maths classes do not fail for want of implementation — they fail the coverage gate. A batch of 39 MathCore classes was written and measured 88 % line-and-branch coverage against this repository's 100 % requirement, and a 1 900-line Minuit2-internals module could not be paired with a matching test pass in one session; both were reverted rather than turn CI red. So the unit of work is **one family, with its tests written in the same session**, not "all the classes".

```text
write the family  ->  write its tests in the same session  ->  coverage on that module
        |                          |                                  |
        v                          v                                  v
  39 MathCore classes         (skipped once)                   88 %  ->  reverted
  Minuit2 value types          (skipped once)             not measured  ->  reverted
  one family + its tests     every constructor called        100 %  ->  lands
```

| family | missing | size of the batch | what its tests must cover |
|---|---:|---|---|
| Minuit2 | 73 | value types (`LAVector`, `LASymMatrix`, `FunctionGradient`, `MinimumState/Seed/Error`), 3 transformations, `MnUserTransformation`, 5 calculators, 3 error updaters, 4 builders, 2 seed generators, `Minuit2Minimizer` | every constructor, every accessor, and the transforms' round-trip |
| MathCore | 123 | engines (`MixMaxEngine`, `RanluxppEngine`, `StdEngine`), `Random<Engine>`, `TRandomGen`, options classes, k-d tree, `FitResult`/`FitData` | the classes are mostly wrappers: one construction + one method each |
| MathMore | 26 | 16 GSL engines + 3 quasi-random + 6 Vavilov | the Vavilov family needs CERNLIB's `G100`, which is on `backup/core-primitives-local` |

## How to land a family

1. Write the module with the family's classes, keeping functions under the maintainability limits (CCN ≤ 10) as you go — splitting later is a second pass through the same code.
2. Write the test file *in the same session*: construct each class, call each method once with a value that means something, and assert one number per class that is not a smoke test.
3. `coverage run -p --source=src/xrdroot -m pytest tests/<file> && coverage combine && coverage report --include=<module>` before committing; the gate is per line and per branch.
4. Re-record `tools/maths_baseline.json` and say in the commit message which library's count moved.

The survey says where the mass is (`python tools/maths_survey.py --missing --library Minuit2`), and the baseline refuses a loss, so a family that lands stays landed.
