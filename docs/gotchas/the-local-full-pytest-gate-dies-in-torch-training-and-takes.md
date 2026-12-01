---
title: "The local full pytest gate dies in torch training and takes coverage with it"
kind: "gotcha"
summary: "A full pytest -n 4 gate on this Mac segfaults workers inside test_tmva_learn_networks (torch under fork), sinks the coverage total, and fails tests that were merely in flight; deselect that file locally."
tags: [pytest, xdist, torch, tmva, coverage, segfault, local-machine]
created: "2026-12-01T11:56:17.534Z"
updated: "2026-12-01T11:56:17.534Z"
---
On this Mac, a full `pytest -n 4 --cov=xrdroot` run segfaults one or more xdist workers while they run `tests/test_tmva_learn_networks.py` (PyTorch training): "Fatal Python error: Segmentation fault", then "worker gwN crashed while running tests/test_tmva_learn_networks.py::..." for each worker that picks one up. This is not a defect in the tree under test — a clean worktree at HEAD shows the same crash (`git worktree add /tmp/xrdhead HEAD`, run the suite there), and the same tests pass in isolation and in CI. It is a local torch-under-fork condition of this machine.

The damage is worse than the failed tests: a dead worker's `.coverage.*` data is lost, so the coverage total collapses (79%, 27% observed) and the gate reports a coverage failure that is really the crash. The 8-9 "failed" tests in such a run are the ones that were in flight in the crashed workers, not assertion failures.

## What to do

- Deselect the file for the local full gate: `--deselect tests/test_tmva_learn_networks.py`. Everything else passes, and the coverage total is then meaningful. The file's own tests (18 of them) pass serially and with `-n 4` in isolation.
- Before calling a local full-suite failure a regression, reproduce it at HEAD in a throwaway worktree; if HEAD shows it too, it is environment, and CI is the arbiter.
- Do not chase the coverage number of a run that had `node down` lines in it.

```mermaid
flowchart TD
    A[full pytest -n 4 gate] --> B{node down lines?}
    B -- yes --> C[crashed worker lost its coverage data]
    C --> D[rerun with --deselect tests/test_tmva_learn_networks.py]
    B -- no --> E[the failure is real - fix it]
    D --> F{still fails at HEAD worktree?}
    F -- yes --> G[environment - CI is the arbiter]
    F -- no --> E
```
