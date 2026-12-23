---
title: "The stdlib campaign closed at 100% — 198 of 198 names, every runnable row clean"
kind: "discovery"
summary: "Closed at 100%: 198/198 public API names, 178/178 runnable campaign rows, engine 874 tests, released v2.9.0-v2.9.2 with xrdroot pinning v2.9.2 — Position answered the iterator design item and the measured-oracle discipline held throughout."
tags: [pycxx, v2.9.2, position, iterators, 100-percent, campaign, xrdroot-pin]
created: "2026-12-19T04:38:55.800Z"
updated: "2026-12-19T04:38:55.800Z"
---
The commission is closed at 100%: the survey reads **198 of 198** of the standard library's public API names (0 missing, 0 member, 0 refused), and the campaign's 185 report rows re-run **178 clean with zero failures** — the other 7 are corrupted in the reports by markdown backticks inside C++ comments, whose clean shapes the waves' own test suites cover. The engine suite stands at **874 passed** through the releases v2.9.0 → v2.9.2 on pycxx main `c023440`, and xrdroot pins v2.9.2 (`4c805d88`, pycint battery 164 passed).

## The Position design closed the iterator-results item

The campaign had recorded "range helpers answer indices, not iterators" as a design item. The closure: the algorithms that answer iterators now answer a `Position` — the container and the index — which `*it` dereferences, `!= end()` compares with an integer, subtraction gives the distance, `+`/`+=` step, and `[i]` indexes past itself. `find`/`find_if`/`find_if_not`, the bounds, `count`, `min_element`/`max_element` (the FIRST of equals), `std::next`/`prev` (over `a + n` forms too via the `_iterator` extraction), `std::begin`/`end` free functions all answer Positions; `std::advance` is a statement writer that rebinds the iterator variable; an array a pointer held advances as the slice it becomes. The regressions this surfaced — `extreme_element`'s deref needed `.__deref__()`, `_begin_or_end` must return the `(text, precedence)` pair — were caught by the engine suite, not the campaign rows.

## The measured-oracle discipline held to the end

`capacity()` is libc++'s own 22-buffer/growth-rounded model, measured; `sizeof(type_info)` 16, `sizeof(rep)` 8, measured; the mem writers' answers matched a compiled clang++ byte for byte before the test was written; `div(-7, 2)` truncates toward zero as C does. Three traps closed the run: the runtime's own division helper shadowed the C `div` (the dialect's `functions` table owns the host spelling), a speculative `__index__` on optional/variant poisoned the stream's `__index__` integer duck-check (dropped — nothing measured needed it), and `memcpy(&n, &x, 8)` of a cell is a BITWISE copy needing bit-faithful packing into the cell's whole number.

```text
v2.7.0 ──36 commits──┬─ merge with operator's main ──> v2.8.1
                    │                                      │
   the closing rows: string overloads, std::ref,          v2.9.0  198/198 names
   conditional_t, type_index, thread::id, std::function    v2.9.1  the C library rows
   valarray + slices                                       v2.9.2  Position + the last rows
                                                          xrdroot pin: v2.9.2
```
