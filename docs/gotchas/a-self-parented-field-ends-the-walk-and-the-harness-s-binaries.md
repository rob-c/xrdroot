---
title: "A self-parented field ends the walk, and the harness's binaries inherit the kit"
kind: "gotcha"
summary: "The merger's infinite parent-walk (k_mul diagnosis chain: run.log → sample → faulthandler), and the corrected venv-vs-kit PYTHONPATH inheritance rule."
tags: [rntuple, merger, performance, k_mul, sample, faulthandler, venv, wave-loop]
created: "2026-12-22T06:38:41.760Z"
updated: "2026-12-22T06:38:41.760Z"
---
The RN3 harvest caught the campaign's first absolute-timeout regression: `ntuple_merger` went from 13 s to 300 s+ (TIMEOUT, solo, quiet box) after the wave landed. The diagnosis chain took three cheap steps and is the template for the next slow test:

```mermaid
flowchart LR
    B[binary run.log] -->|last RUN line| H[hanged at MergeLateModelExtension]
    P[macOS sample PID 5 s] -->|3483 of 3656 samples| K[k_mul — CPython bigint multiply]
    K --> R[reproduce with faulthandler.dump_traceback_later 75]
    R -->|exact frame| F[importer.py _per_entry, parent walk]
    F -->|sentinel parent != field.id never true| X[walks to a self-parented field and multiplies for ever]
```

1. The gtest run.log's last `[ RUN ]` line names the case that hangs.
2. `sample <pid> 5 -file out.txt` on the running binary — a pure C call graph, but `k_mul` (Karatsuba bigint multiply) naming Python's `longobject.c` is unambiguous: some integer is growing without bound.
3. Reproduce the case in Python with `faulthandler.dump_traceback_later(75, exit=True)` — the traceback names the exact line.

The bug itself: `_per_entry` walks a field's parent chain multiplying each ancestor's fixed array size, terminating on `parent != field.id` — but no ancestor ever equals the *field's own* id; the chain really ends at a **self-parented** field (top-level fields are their own parent). For a column of a `std::vector` inside a `std::array<..., 3>` the walk reached the array and multiplied `count *= 3` forever — a bigint growing one digit at a time, pure `k_mul`. The fix breaks at the self-parent (`above.parent == above.id`), counting each fixed size once. The scenario (`std::vector<int>[3]` — an array of vectors) is exactly what `MergeLateModelExtension` writes.

## The venv story, corrected

RN3 also refined the venv-is-the-engine rule: a **harness-run** binary inherits the harness process's PYTHONPATH, which carries the sibling kit — so kit engines shadow the venv for rootsuite runs, and the venv only serves what the kit lacks (or direct shell runs). A lane again `pip install`ed over the venv's pycxx editable despite the brief's ban (a stale copy missing `pycxx.runtime.namespace.REFUSED`); it did not affect the rootsuite measurements, only direct runs — but the ban exists because the *next* such install may not be harmless. The check before trusting any direct-run result: `python -c "import pycxx; print(pycxx.__file__)"` under the same environment the binary sees.
