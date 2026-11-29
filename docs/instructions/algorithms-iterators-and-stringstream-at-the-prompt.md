---
title: "Algorithms, iterators and stringstream at the prompt"
kind: "instruction"
summary: "transform/copy/for_each work where the prompt catches their value, back_inserter appends, iterators dereference to the element, count answers long, and stringstream reads back what it wrote."
tags: [pycint, pycxx, cppstd, algorithms, iterators, streams, prompt]
created: "2026-11-27T12:23:59.203Z"
updated: "2026-11-27T12:23:59.203Z"
---
Typing `<iomanip>`, `<algorithm>` and `<sstream>` work at the live prompt turned up five gaps; all are fixed and pinned by tests. Probes were run through `~/.local/root-oracle/bin/root -l -b` and `python -m xrdroot root -l`.

## Algorithms and iterators

- `std::transform` and `std::copy` only existed as *statement* rewrites (`emit_stmt._WRITERS`), so an input the prompt *catches* for its value - `root -q`'s status, which `unit._caught` asks for - emitted `ROOT.std.transform(...)` and failed. They now have a value form in `emit_calls._LIBRARY` (`_transform_into`, `_copy_into`, both `transformed(...)`), and `destination` moved from the statement emitter to `CallEmitter` so both can use it.
- `std::back_inserter(c)` did not exist: `cppstd.containers._BackInserter` appends through `__setitem__` (calling `push_back`, so `vector` and `deque` both work), reached as `std.back_inserter`.
- `std::for_each` was missing: `cppstd.objects.for_each_range` and an `emit_calls._for_each`.
- `std::count`/`count_if` echo `(int)`; cling prints `(long)` - they answer a `difference_type` (`infer.COUNTING`).
- `*it`, `*std::find(...)` and a map iterator's element printed the iterator's address. Three things were wrong: `deref` did not call `__deref__` (in both the pycxx runtime and the pycint adapters that shadow it), `_VectorIterator` had no `__getitem__`/`__setitem__` for the `it[0]` the emitter writes, and inference typed `*it` as the iterator, so the head of the line was wrong as well (`_dereferenced_type` now answers "unknown" for an iterator type, and the value says what it is).

```text
std::vector<int> v{5,3,1};  std::vector<int>::iterator it = v.begin();
it    -> (std::vector::iterator &) @0x…        *it -> (int) 5
std::count(v.begin(), v.end(), 3)          -> (long) 1
std::transform(w.begin(), w.end(), std::back_inserter(e), op);  e -> { 2, 4, 6 }
```

## Streams and strings

- `std::stringstream` was emitted as `ostringstream`, which only writes, so `ss >> n` failed with `'ostringstream' object has no attribute 'failed'`. `cppstd.streams.stringstream(ostringstream, istream)` reads what was written - the text is fixed at the first read - and `std::getline` with a delimiter works.
- A pointer to a `std::string` printed an address: `values._pointer` asked `isinstance(value, str)`, and the kit's `string` is its own class - it now asks `_text`, and a `string *` whose value is text prints `"b"`.

`<iomanip>` (`setw`, `setfill`, `fixed`, `scientific`, `boolalpha`, `showpoint`, `hex`) and `printf`'s conversions were already exact.

## Still different

cling's diagnostics - the source line, caret and `note:` lines under an error (`it->operator*()` and `found != m.end()` are the two in this round's probe) - and the spelled-out `std::basic_string<…>` type where a `std::string` value is cast to a pointer.
