A writable argument that is a dialect reader's element must be handed over as the storage the
reader points into, never as a cell of the number it answers now. `TTreeReaderValue<T>`'s
`*value` and `TTreeReaderArray<T>`'s `values[i]` are pointers into the branch's own entry
buffer; a cell made from the value is a copy, and the callee's write reaches nothing.

## What went wrong

`add(*value)` of `void add(int &)` emitted `written_after(add(ref_1 := Cell(value.__deref__())),
value := ref_1.value)`. `TTreeReaderValue.__deref__()` answers a plain `int` (a fresh object each
call), so `Cell` wrapped a number that existed nowhere: after the call both the reader and the
fill storage still held the old entry. ROOT's `TTreeReaderValue::Get()` answers
`ReaderPointer`, whose `.value` setter writes the branch buffer and the original fill storage,
so the write lands where ROOT's does.

## The fix, and why it belongs to the engine

`pycxx`'s `_write_back` now asks `emit_expr.reader_reference` first — the one function that
already knows `*value` is `value.Get()`, `values[i]` is `values._cint_ref(i)` and
`values.At(i)` the same — and, when it answers, passes that spelling and writes nothing back:
the callee wrote through a live pointer. The arm precedes the `Cell` arm, so a reader is never
copied. Released as pycxx `v2.11.15` and pinned here.

```mermaid
flowchart LR
    A["add(*value)"] --> B{"reader_reference(*value)"}
    B -->|"value.Get()"| C["ReaderPointer: .value writes the buffer"]
    B -->|"None"| D["Cell(value) + written_after(...)"]
    C --> E["entry and fill storage both change"]
    D --> F["a copy changes; the entry does not"]
```

## What must stay as it was

A bare local keeps the cell it had: `int x` whose address a function takes is a `Cell` from its
declaration, so `add(x)` needs no write-back, and `*p` of a number pointer is still an
`ItemRef` stored back by index — `p[0]` is an element, not a reader's element.

A test dialect's reader is recognised only as a one-argument template instantiation
(`LabValue<int>`, as `TTreeReaderValue<int>` is), so a fixture that spells its reader as a bare
class never reaches the arm at all.
