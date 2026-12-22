---
title: "A new runtime name in pycxx needs three files, and a parse gate in cursor.py"
kind: "gotcha"
summary: "A new pycxx runtime helper needs its definition, std/objects.__all__ AND an explicit per-name re-export in runtime/objects.py; a template-spelled name needs cursor.py's KNOWN_TEMPLATES or its <...> parses as comparisons."
tags: [pycxx, runtime, exports, known_templates, cursor, algorithms]
created: "2026-12-19T00:47:24.266Z"
updated: "2026-12-19T00:47:24.266Z"
---
Two gates in the pycxx engine bite when adding a standard-library name, and neither is where the name is used. A new runtime *helper* (a `find_range`-style function in `src/pycxx/std/objects.py`) must be declared in **three** places before translated code can call it: its definition and `std/objects.py`'s `__all__`; then an **explicit per-name re-export** in `src/pycxx/runtime/objects.py` (`from pycxx.std.objects import X as X` *and* the name in that file's `__all__` — it is not a star import, so the helper reaches the runtime namespace only by being listed); from there `runtime/__init__.py`'s `LIBRARY` spreads `*_objects` into the runtime `__all__` on its own. Miss the middle file and every probe dies with `NameError: name 'all_of_range' is not defined` while `pycxx.std.objects` plainly has it.

The second gate is parse-level: `src/pycxx/cursor.py`'s `KNOWN_TEMPLATES` frozenset is what makes the parser try template arguments after a name. A name missing from it has its `<...>` read as a comparison chain — `std::chrono::duration_cast<std::chrono::seconds>(m)` emitted as `(chrono.duration_cast < chrono.seconds) > m`. `duration_cast` joined the set; any future `*_cast` or template-spelled name in the runtime needs the same one line (or a dialect's `templates` field).

## Consuming the range helpers' answers

`find_range`, `lower_bound_range` and the compactions answer an **index** — the engine's iterator model — not an iterator or a pointer. A test that writes `std::lower_bound(...) - v.begin()` fails with `TypeError: unsupported operand type(s) for -: 'int' and '_VectorIterator'`; consume the index directly (`v[std::lower_bound(v.begin(), v.end(), 5)]`) or assign it to an `int`. The array-pointer forms (where C++ answers a `T*`) are the iterator-results design item and refuse by name rather than guessing.

```text
std/objects.py      def all_of_range + __all__ ──┐
runtime/objects.py  import X as X + __all__     ├─▶ runtime/__init__ LIBRARY (*_objects)
cursor.py           KNOWN_TEMPLATES ────────────┘     ▶ translated code's bare name
```
