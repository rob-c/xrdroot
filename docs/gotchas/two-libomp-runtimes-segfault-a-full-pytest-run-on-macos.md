---
title: "Two libomp runtimes in one pytest process segfault the deep-network tests on macOS"
kind: "gotcha"
summary: "On a macOS venv with both the tmva and fit extras, xgboost's Homebrew libomp and torch's bundled libomp in one pytest process crash the deep-network tests; run tests/test_tmva_learn_networks.py in a process of its own."
tags: [pytest, xdist, torch, xgboost, libomp, macos, tmva]
created: "2026-12-04T23:18:29.157Z"
updated: "2026-12-04T23:18:29.157Z"
---
A full `pytest` run on this Mac loses its xdist workers with `Fatal Python error: Segmentation fault` as soon as they reach `tests/test_tmva_learn_networks.py`, and the eight `test_a_deep_network_...` tests are reported failed. The cause is two OpenMP runtimes in one process, not a test or an xrdroot defect: `torch/lib/libtorch_cpu.dylib` links the copy torch ships beside it, while `xgboost/lib/libxgboost.dylib` resolves `@rpath/libomp.dylib` through its `LC_RPATH` to Homebrew's `/opt/homebrew/opt/libomp/lib`. Whichever initiallises second takes the process down, and a torch `backward()` in a process that has imported xgboost hangs instead. Reproduced on the branch's pristine HEAD, where no particles code exists at all.

## What to do

- Run that file on its own: `pytest -q tests/test_tmva_learn_networks.py` passes, 18 tests.
- To hold the whole suite, `pytest --ignore=tests/test_tmva_learn_networks.py` with coverage, then append a second run of that one file (`--cov-append`); together they reach 100%.
- See the two runtimes with `otool -L .../torch/lib/libtorch_cpu.dylib | grep omp` and `otool -l .../xgboost/lib/libxgboost.dylib | grep -A2 LC_RPATH`.
