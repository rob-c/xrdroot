---
title: "A new test file shifts the xdist partition and can surface order-dependent neighbours"
kind: "gotcha"
summary: "A new test file shifts the xdist partition and can surface order-dependent neighbours; diagnose with the ignore-the-file rerun before calling your own change a regression."
tags: [pytest-xdist, flake, order-dependence, grandom, coverage-gate, blast-radius]
created: "2026-12-01T10:59:54.809Z"
updated: "2026-12-01T10:59:54.809Z"
---
A test that fails only in the full `-n 4` run and passes alone is not always
a flaky worker: adding any new test file shifts xdist's hash-based partition,
which changes which tests share a worker, which changes the global state (the
RNG stream above all) a later test starts from. Diagnose by rerunning the full
suite with `--ignore=` on the new file: if the failures vanish, the partition
moved them, and the new file is innocent — the order-dependent test is the
thing to fix (seed its own generator), not the feature.

```text
new test file ──> xdist re-partitions the suite ──> a gRandom-perturbing test
                        |                                moves into the same
                        |                                worker, before the
                        v                                toy-fit test
        failures appear in the full run that were not there before
                        |
                        v
        rerun full suite with --ignore=<the new file>
                        |
             same failures?  ── yes ──> yours: bisect the feature
                        |
                       no: the partition moved them — fix the
                       order-dependent test (seed its generator),
                       do not revert the feature
```

## The measurement that established it

Round 196 added `tests/test_pyminuit2_printing.py` (8 tests). The full
`pytest -n 4` run then failed `test_roofit_mcmodules`'s two toy-fit tests and
one `test_pyroot_painters` test — three tests the base passed. Each passed
alone. Rerunning the whole suite with `--ignore=tests/test_pyminuit2_printing.py`
reproduced the base's failure list byte for byte, with zero differences: the
new file's presence alone (not its content — those tests never import it)
decided whether `RooMCStudy`'s toys matched, because the study draws from the
unseeded `gRandom` and the partition decides which test perturbs the stream
before it.

## What to do with one

Do not revert the feature and do not chase the three as regressions: set-diff
first (mine vs base), then rerun the mine-only failures serially, then rerun
the full suite ignoring the new file. Only if the failures survive all three
are they yours. The fix for the surfaced test is its own queue row — in this
repo, `W0-185`'s shape: give the toy generator a seeded stream of its own.
