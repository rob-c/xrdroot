---
title: "What a type means at the prompt: const, long double, string members, map entries"
kind: "instruction"
summary: "const scalars print their value, long double carries its L, std::string members answer basic_string/void as libc++ declares, and a by-reference map loop writes through its entries."
tags: [pycint, pycxx, cling, prompt, stdstring, size_type, ranges]
created: "2026-11-27T10:50:23.300Z"
updated: "2026-11-27T10:50:23.300Z"
---
Typing C++ at the live prompt turned up five places where the echo or the semantics differed from ROOT's cling - all fixed by comparing against `~/.local/root-oracle/bin/root -l -b`. Each is about what a *type* means at the prompt, so they belong to the echo (`pycint/interactive/values.py`), to inference (`pycxx/infer.py`), or to the dialect's method-return table (`pycint/dialect.py`).

## What was wrong, and where the fix lives

- A `const` scalar printed `(const int &) @0x…`: `values._unqualified` strips `const`/`volatile` before asking whether the type is a scalar or has a `FORMATS` printer, so `const int cx = 5; cx` is `(const int) 5`.
- A `long double` printed without the `L` cling adds: `FORMATS["long double"] = _long_double`.
- A `const std::string` printed `"Cell('x')"`: `values._unwrapped` asks a `Cell` for the value it holds.
- `std::string` members: `substr` answers the class libc++ declares, `std::basic_string<char, std::char_traits<char>, std::allocator<char> >` (a *value*, no `&`); `append`/`assign`/`insert`/`erase`/`replace` answer `*this`, so used as a value they become a walrus `(s := s + …)` and print with that class and `&`; `clear`/`push_back`/`pop_back`/`resize`/`reserve`/`swap`/`shrink_to_fit` answer nothing and are typed `void`, so the line prints nothing. The spellings are in `pycint/dialect.py::RETURNED`, the rewrites in `emit_stmt._STRING_STATEMENTS` (now returning the *new text*, so both the statement and the value form can use them).
- `size()`, `length()`, `find()` and the rest answer a `size_type`, which cling prints `unsigned long` - and so does a `std::vector`'s or `std::map`'s `size()`, where a `TList::GetSize()` answers `int` (`infer._string_member_type`, `infer._sized`).

## C++ semantics that were wrong, not just printed wrong

```text
for (auto &p : m) { p.second = 2; }     p.second is the map's own entry  -> m changes
for (auto p : m)  { p.second = 2; }     p is a copy                     -> m does not
for (auto &[k, v] : m) { v = 2; }       v is an alias of the entry       -> m changes
```

`std::map` iteration hands over copies (as `items()` does), so `cppstd` grew `_Map.entries()` - `_MapEntry` views whose `second` reads and writes the map - and the emitter wraps the iterable in `entries(…)` only for a by-reference loop `(emit_stmt.range_loop`, `_entries_of`). The parser used to swallow the `&` of a structured binding without recording it; `parse_stmt._binding_ahead` now sets `_binding_reference`, the declaration keeps `reference=True`, and `_bound_entries` binds each name as an alias of `first`/`second` of the entry.

## Still different

- clang's diagnostics: our error lines have no source line and caret block under them, and no `note:` lines (ROOT's `use '=' to turn this equality comparison into an assignment` for `t == s;` is one).
- libc++-internal spellings: `std::get<2>(t)` echoes `(std::tuple_element<2, std::tuple<…> >::type &) "s"` where this prints `(const char *) "s"`.
