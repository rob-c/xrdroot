---
title: "The stdlib gaps closed — engine released as v2.8.1, and xrdroot pins it"
kind: "discovery"
summary: "Gaps closed and released: valarray + reference tuples on 0a986c1, the operator's in-flight main merged (865 tests) into v2.8.1 — never moving his v2.8.0 tag — and the xrdroot pin bumped; moved_in confirmed as his pre-wiring, not a gap."
tags: [pycxx, v2.8.1, valarray, forward_as_tuple, merge, tag, pin-bump, ls-remote]
created: "2026-12-19T03:06:46.060Z"
updated: "2026-12-19T03:06:46.060Z"
---
"Close the gaps" ended with the engine release itself. pycxx main now sits at `8a35e82`, tagged **v2.8.1**, and xrdroot pins it (`8e7ef7bd` on the survey branch). The last three gaps — valarray, the reference-tuple write-through, and the merge/tag/pin sequence — each taught something reusable.

## The merge race and the tag that was not mine to move

The worktree's `remote.origin.fetch` was tag-only, so `origin/main` was a stale snapshot: the push to main was rejected while every local read said fast-forward. `git ls-remote origin refs/heads/main` is the only truth worth trusting before pushing main. The server's main had moved to `1ce43fd` — the operator's own two engine commits (braced initialisers, swappable stream buffers) — and a true merge followed: one conflict in `streams.py`, resolved by adopting his `streambuf` as the parts holder (redirection needs it) with the wave's `_read` reading side riding on top; **865 tests passed** on the merged tree. His `v2.8.0` tag already pointed at `1ce43fd`, so the merged release — a strict superset — tagged as **v2.8.1**, and a release commit made pyproject's version match. Never rewrite a tag someone else pushed: bump the patch instead.

## valarray and the reference tuple

`std::valarray<T>` (engine `0a986c1`) is a plain-list class — Python's own arithmetic, never a vectorised library's rounding — with both operand orders (the reflected operators shipped with `b` where `other` belonged, caught only when a test pinned `2 - v`: a bug the row set didn't reach), and `std::slice`/`gslice`/`slice_array` refused in a full sentence. `auto t = std::forward_as_tuple(x, d); std::get<0>(t) = 9;` closes the design item: the stored tuple keeps a cell in each declared name's place (the `std::tie` idiom), `std::get`'s `_Got` reads through cells and `__setcall__` writes them, and the emitter's `reference_tuples` record gives the name the cell's value back — `x` prints 9.

## `moved_in` is not a gap

The operator's unpushed xrdroot main imports an engine name `moved_in` that exists in **no** engine version anywhere — not v2.7.0, not his main, not this branch. It is pre-wiring for engine work he has not pushed. Inventing it would collide with his definition; it closes at his pin bump, by his semantics.

```text
v2.7.0 a05761e ──> 36 campaign commits ──┐
                    operator's main 1ce43fd ──┴─> merge 07953fd ──> 8a35e82 = v2.8.1
                                                          xrdroot pin: v2.7.0 -> v2.8.1
```
