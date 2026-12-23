---
title: "The stdlib commission closed at 4434be0 — 854 tests, and three traps the closing probes caught"
kind: "discovery"
summary: "The stdlib commission closed: every 739-probe gap landed on ios-base-state@4434be0 (854 tests) and the xrdroot dialect side at 6f85152c; wiring happens in a parent commit on the merged tree, and the closing probes caught three reusable traps."
tags: [pycxx, stdlib, wiring, regex-iterator, probe-escaping, stale-assertions, ios-base-state]
created: "2026-12-19T01:47:31.592Z"
updated: "2026-12-19T01:47:31.592Z"
---
The stdlib commission's closing state. Every measured gap from the 739-probe, 16-area audit is closed on `rob-c/pycxx@ios-base-state` through `4434be0` (35 commits from the v2.7.0 baseline `a05761e`, engine suite **854 passed**), and on `rob-c/xrdroot@tools/stdlib-survey` through `6f85152c`. The survey reads **97.5% of names resolved, 0 refused**; the residue (`std::type_info`, `std::function`, three members) is constructs the translator already runs but the survey's name-resolution probe can't see whole, and the wave probes verified each runs.

## The closing wiring pattern

A wave ships definitions in its own files; the parent wires them into the namespace where the translated program reads them, in one commit on the merged tree — never in the wave's branch, which would conflict with the wave that owns the namespace file. Wiring an engine name needs the full chain: the definition, its `__all__` entry, the runtime wrapper's explicit re-export, and the `_Namespace` class attribute. `std::get` on a variant answers by alternative name or count inside `_GetTemplate.got`; the regex iterators take the range rewrite in BOTH spellings — the `std::sregex_iterator(text.begin(), text.end(), re)` call (`emit_calls._regex_iterator`) and the template-spelled `std::regex_iterator<std::string::iterator>` declared in a for-init, whose begin/end lower to positions inside `emit_vars._ranged_constructor` before the runtime could ever see the text.

## Three traps the closing probes hit

1. **Probe escaping lies twice.** A C++ `"\w\d"` written single-escaped into a heredoc probe gives count 0 and looks like an iterator bug; the emission was correct. Always print the emitted Python before believing a runtime wrong-answer.
2. **`ctype.name` is qualified.** `std::regex_iterator<...>` arrives as `"std::regex_iterator"` — match on `ctype.name.split("::")[-1]`, as `class_expr` does.
3. **A stale negative assertion can hide behind a correct fix.** `test_noneligible_cpp_container_types_keep_the_original_assignment_route` listed `std::vector<double, std::allocator<double>>` as non-eligible, encoding the old model where the allocator spelling was unresolvable; in C++ it is the same type as `std::vector<double>`, so the honest fix moved it to the eligible parametrize — which asserts MORE (alias preservation, payload copy) than the old negative line.

```text
739 probes ──> 16 area reports ──> 9 waves ──> merged ios-base-state
                                   │              27 parent + 4+3+3 wave commits
                                   └─ 2 retries timed out at 30min, revived from
                                      their worktrees per resume-first, landed whole
```
