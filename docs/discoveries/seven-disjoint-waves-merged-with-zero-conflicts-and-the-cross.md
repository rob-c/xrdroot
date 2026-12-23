---
title: "Seven disjoint waves merged with zero conflicts — and one fix needed a word in the other repo"
kind: "discovery"
summary: "The nine-lane wave pattern merged seven branches into ios-base-state with zero conflicts (794 tests, 97.5% name resolution); left-overs close cross-wave, and an engine fix can need a word in xrdroot's dialect instead."
tags: [pycxx, waves, merge, stdlib, buffer_methods, dialect, worktrees]
created: "2026-12-19T01:13:22.088Z"
updated: "2026-12-19T01:13:22.088Z"
---
The nine-lane wave pattern worked: seven implementation branches — each in its own engine worktree with hard file ownership — merged into `ios-base-state` with **zero conflicts**, including the two `emit_calls.py` seams that had forked before the parent's own commits to that file (git auto-merged them because the granted regions were disjoint, exactly as the boundaries intended). Merged tree: **794 engine tests passed**, ruff clean, pushed as `rob-c/pycxx@0b3ee8a`; the stdlib survey against it reads **97.5%** of the suite's stdlib names resolved, 0 refused.

```text
ios-base-state after the merge (7 waves + parent lanes)
├─ 40d38d0 containers   24 cases: vector/list/map/set/span methods + addressof + CRTP
├─ ab1f49f strings      at() throws libstdc++'s sentence; npos wraps size_t-width
├─ 5b0f0f6 traits       trait aliases answer; integral_constant; ratio folds
├─ fdbc003 functional   qualified typedefs (Box::value_type); placeholders via using
├─ 3384bce templ         defaulted template args accepted; std::function elements
├─ 633483d atomics      compare_exchange writes back (Cell idiom); weak added
├─ 819c943 smartptr     release() answers and empties
└─ parent: algorithms wave, duration_cast, next/prev, tie + forward_as_tuple
```

## Cross-wave closures — verify the left-overs after merging

A wave's "left open, needs another file" row may already be closed by the merge: the template-arity fix (`3384bce`) closed functional's `map<K,V,less<K>>` and `vector<std::function<...>>` rows AND memory's allocator rows — verified by re-running each shape against the merged tree, not assumed. Probe the left-overs before pricing them.

## The two-repo seam

An engine-side fix can need a word in the *other* repository: `in.getline(buf, 80)` could never work while `char buf[80]` lowered to a plain `str`, and the switch that keeps it a buffer is `buffer_methods` in **xrdroot's** `pycint/dialect.py` (one word: `"getline"`, landed as `b1324fa8` on the survey branch) — the engine worker could not edit that file and neither may any worker: the xrdroot checkout is the operator's in-flight branch; the word goes in from the parent's own worktree of `origin/main`.
