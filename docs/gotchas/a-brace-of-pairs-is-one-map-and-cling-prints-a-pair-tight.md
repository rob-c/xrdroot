---
title: "A brace list of pairs is one map, not two, and cling prints a pair tight"
kind: "gotcha"
summary: "When a container of maps is braced, the pair braces are that one map's pairs - C++ refuses the two-map reading; and cling prints a pair as { 1, 2 } alone but {\"a\" , 1} inside a container."
tags: [cppstd, pycxx, pycint, cling, brace-elision, printing]
created: "2026-11-27T02:50:13.731Z"
updated: "2026-11-27T02:50:13.731Z"
---
Constructing a `std::map`, or a container of maps, from braces has one reading that C++, ROOT and xrdroot must agree on, and cling's printValue has two spellings for a pair. Both were found by diffing the live prompt against `~/.local/root-oracle/bin/root -l -b`.

## What C++ does with the braces

`std::vector<std::map<int,int>> v{{{1,2},{3,4}}}` is **one** vector element - one map of two pairs (`v.size()` 1, `v[0].size()` 2). The two-map reading `v{{1,2},{3,4}}` does not compile: libc++ tries `map<int>` (an iterator range from `{1,2}`) and fails with `indirection requires pointer operand ('int' invalid)`.

The parser keeps the whole brace list as one `InitList` and drops the depth, so the *element type* decides: `emit_vars._paired_element`/`_map_of` gather every brace of a container-of-maps into that single map, emitting `ROOT.std.map['int', 'int']([(1, 2), (3, 4)])`. `vector<vector<int>> vv{{1,2},{3}}` keeps its two elements, which is what C++ gives there.

```text
std::vector<std::map<int,int>> v{{{1,2},{3,4}}};
                                  |   |    |
                                  |   +----+-- the map's two pairs
                                  +---------- the vector's one element
   emit:  std.vector['std::map<int,int>']([ std.map['int','int']([(1,2), (3,4)]) ])
```

## What cling prints

- a pair on its own: `(std::pair<int, int> &) { 1, 2 }`
- a pair inside a container: `{"a" , 1}` - no space after the brace, a space **before** the comma
- a map inside a container keeps one brace: `{ { "a" => 1, "b" => 2 } }`

`pycint/interactive/values.py` has `_pair(value, tight=...)` for the two spellings and `_is_pair`, asked before the mapping and sequence printers.

## Still different

`auto p = std::make_pair(3, 4.5)` echoes `(Pair *) 0x...` where ROOT says `(std::pair<__unwrap_ref_decay_t<int>, __unwrap_ref_decay_t<double> > &) { 3, 4.5000000 }`: `make_pair`'s deduced element types are libc++'s alias, and the translator types the call as an unknown function's.
