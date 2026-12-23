---
title: "Sixteen area probes measured the construct-level stdlib: 438 work, the fails priced into nine fix waves"
kind: "discovery"
summary: "16 workers, 739 probed constructs: 438 work, 146 fail, 31 wrong, 14 refused; six fix groups landed on pycxx@ios-base-state (743 tests green); the remaining fails priced into nine waves, recorded per area in /tmp/stdlib-probe/reports."
tags: [pycxx, stdlib, probes, workers, gaps, chrono, filesystem, cerrno]
created: "2026-12-19T00:28:40.221Z"
updated: "2026-12-19T00:28:40.221Z"
---
Sixteen parallel probe workers (workflow `3b42c2d3`, one per stdlib area) measured the *construct-level* truth of xrdroot's stdlib reflection: 739 individual C++ shapes, each translated through the ROOT dialect and run, classified works/fails/wrong/refused against libc++'s exact expected output. Result: **438 works, 146 fails, 31 wrong, 14 refused** (honest stops). One caveat a worker caught: the probe harness's `sys.path.insert` order was inverted, so 15 of the 16 reports measured the *released* pycxx 2.7.0 baseline — a valid measurement of what users run — and the iostream-formatting area re-ran against the branch after the fix. The reports live in `/tmp/stdlib-probe/reports/` (reproducible: `harness.py` + `stdlib16.js` + the venv python); each fails/wrong row stands alone as a failing case for its fix.

```text
16 areas, 739 probes                landed on rob-c/pycxx@ios-base-state (743 tests green)
┌───────────────────────┬──────────┐  ┌────────────────────────────────────────────┐
│ algorithms 37f 2w     │ memory 5f│  │ bfd7f98 ios_base flags + setstate/rdstate  │
│ containers 22f        │ threads 1w│ │ 59ca75f setf/unsetf/flags on the ostreams │
│ chrono 16f 2w ────────┤→ fixed    │  │ 686778c std::__cxx11/__1 + honest refusal │
│ fstream 12f 6w        │ string 5w │  │ e8fc778 filesystem ops (6 fails → 0)      │
│ functional 11f        │ tuple 8f  │  │ 5932a9c <cerrno>: errno, EDOM, strerror    │
│ cmath 11f             │ regex 7f  │  │ ba37ccf chrono common tick, literals, tp  │
│ traits 3f 8w          │ fs 6f ────│  └────────────────────────────────────────────┘
└───────────────────────┴──────────┘
```

## What the fails group into, priced

1. **Array-iterator lowering + iterator results** (the biggest): `std::find/count/find_if/distance/advance` over raw arrays die in the runtime helpers while their vector twins work, and `std::find` returns an index where C++ returns a pointer (`*it` breaks) — the same design item as `std::next/prev`, `path.begin()/end()`, and find's container form. One emitter+runtime design pass.
2. **Dead algorithm names** (30): `all_of/any_of/none_of/lower_bound/upper_bound/binary_search/clamp/next/prev/find_if_not/unique`, plus `remove`'s arity (a 1-arg Python `remove` binds a 3-arg call). Additive emitter cases once (1) lands.
3. **Container method surface** (22): `vector::emplace/erase/shrink_to_fit`, `array::fill`, `list::splice/remove_if`, `forward_list::insert_after`, `map::value_type/erase(it)/contains/lower_bound/upper_bound/equal_range/insert_or_assign/try_emplace`, `set::find` (map's works!), `span::front/subspan`.
4. **Template-argument arity** — one emitter fix covering `map<int,int,less<int>>` (functional), `vector<int,allocator<int>>` (memory) and `map`'s 4-arg form: extra defaulted/comparator template arguments are refused at the template count.
5. **Streams** (fstream 12f+6w, formatting 2f+4w): `std::ios::in|out` are strings that cannot be OR'd; `fstream` has no methods past construction; `stringstream` has no read side; member `getline(char*,n)` no-ops; `operator bool` ignores open state; failed extraction must leave `0` (C++11); `uppercase`; `quoted`.
6. **String overloads** (5 wrong, 1 fail): `erase(it)` truncates instead of removing one; `append(n, char)` swaps its arguments; `compare(pos,len,str)`; `at()` does not throw; `std::to_integer`; `npos` wraparound; the refused `insert(pos,n,char)`/`capacity()` mislabel their constructs in the message.
7. **`std::function` in containers** (`vector<std::function<...>>` unknown element), `placeholders::_1` via `using namespace` (qualified works), `std::ref` to `T&`, qualified typedef access (`Box::value_type`) — the last is what `unary_function/binary_function` deriving needs (cmspb_orig.C's shapes).
8. **traits/limits/typeinfo** (3f+8w): the alias forms `remove_const_t/decay_t/conditional_t/common_type_t` in `using` declarations, `integral_constant::value` as a member, `sizeof(std::type_info)`, `type_index` in a map.
9. **Smaller, each standalone**: chrono's `duration_cast` targs lower to a Python comparison (emitter defect) and `std::ratio`; `compare_exchange`'s failure path must write back into `expected` (the one threads defect, characterised); `tie(a,b) = make_pair`, `forward_as_tuple`, optional/variant/any shapes; regex's `smatch` positional access, `icase`, iterators, `\\d`, `$`-before-newline; cmath's complex `norm/conj/polar` and the whole `valarray` (absent); `unique_ptr::release()` leaves `get()` non-null (the one memory wrong); filesystem's `path.begin()/end()` (item 1 again).

`random` is clean (13/13, and `mt19937`'s draws are the standard's own reference values); `std::rand()` after `srand(1)` gives 16807 — the macOS libc value, a genuine cross-platform hazard against glibc, recorded for the suite's exact-output tests.
