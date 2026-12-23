---
title: "Wiring lines wait for the merge, and write-backs all use the Cell idiom"
kind: "decision"
summary: "Concurrent waves needing std-host wirings in another wave's file ship definitions plus a wiring checklist; the parent wires at merge. By-reference write-backs all use the Cell + walrus + written_after idiom."
tags: [pycxx, worktrees, merge, write-back, cells, orchestration]
created: "2026-12-19T00:51:46.318Z"
updated: "2026-12-19T00:51:46.318Z"
---
When a parallel wave's fix needs one-line `std`-host wirings in `containers.py` (`smatch = _stdlib.smatch`, in the `_Namespace` attribute block) but that file belongs to another wave running in its own worktree, the ruling is: **definitions in the owning module, wiring at the merge**. The worker ships everything in `stdlib.py`/`cmath.py` with module-level tests and records the exact wiring lines as a checklist; the parent adds them in one small commit on the merged tree. A same-file conflict between the two biggest waves is far costlier to reconcile than fifteen parent-owned wiring lines, and the merged-tree commit gets the translated-shape tests green as its own gate.

```text
wave A (owns containers.py)   wave B (owns stdlib.py)
        │                            │ definitions + module tests
        │                            │ "wiring checklist: 13 lines"
        ▼                            ▼
   parent merges both branches ──▶ one small commit wires the checklist
                                  into containers.py on the merged tree
                                  ──▶ translated-shape tests green
```

## The write-back idiom

Translated calls pass locals **by value** (`assign_call(ROOT.std.tie, (a, b), Pair(1, 2))`), so no runtime object can write back into a caller's variable — `tie(a, b)`, `std::getline` into a local, `sscanf`'s fields, `compare_exchange`'s `expected` and `unique_ptr::release` all share this. The engine's answer is one idiom, now proven in three seams: the call emitter wraps the by-reference argument in a `Cell` (`ref_1 := Cell(a)`), the runtime writes the observed value into the cell, and `written_after(...)` hands the cell's value back to the variable by walrus. The atomics wave (`633483d`) and the smart-pointer wave (`819c943`) both landed on it, and it is the known fix shape for the `tie` family the stdlib-cmath wave left open.
