---
title: "A reader can open a truncated file while a captured traceback holds the writer's frames"
kind: "gotcha"
summary: "RNTupleWriter flushes in __del__, so a reader can open a 0-byte file when a captured traceback's frames keep the writer alive; instrumenting shifts the gc timing and hides it."
tags: [rntuple, writer, gc, pytest, flaky, traceback, frames]
created: "2026-12-21T19:32:30.489Z"
updated: "2026-12-21T19:32:30.489Z"
---
`RNTupleWriter` flushes in `__del__` (`_let_go`), so a reader opening the same path in the same process can meet a 0-byte file whenever Python has not yet finalised the writer. In a pytest batch of the RNTuple test files, `test_a_view_of_a_record_field_hands_out_an_object_of_its_class` failed 5/5 with `FormatError: rec.root ends at 0` — but the file was 1450 bytes after the run, i.e. flushed *after* the failed open.

An instrumented `pytest -p` plugin that weakrefs every `RNTupleWriter.Recreate` result and dumps referrers at the failed `Open` caught the writer **held by live `writing.py` frames** at failure time — a captured traceback keeps frames, frames keep locals, locals keep the writer. It is gc-timing sensitive: the six-file batch failed 5/5 uninstrumented but passed under the plugin, a two-test pair flaked, and the whole 170-test batch passed green after the wave's fixes — so it is latent, not deterministic.

```mermaid
flowchart LR
    E[entry machinery captures an exception] -->|keeps| T[traceback]
    T -->|keeps| F[writing.py frames]
    F -->|locals keep| W[RNTupleWriter not yet finalised]
    W -.flush happens only at __del__.-> File[rec.root still 0 bytes]
    R[RNTupleReader.Open] -->|reads header| File
    R -->|FormatError: ends at 0| X[test failure]
```

## Two traps found on the way

- `RNTupleReader` has no public `Close()` — the `def Close` at `reading.py:~1787` belongs to `RPageSourceFile`. Adding `reader.Close()` to a test "to be safe" breaks that test with an AttributeError and masks the real failure being chased.
- A held-writer probe must run under the *harness-shaped* environment (see "The venv is the gtest binaries' engine"): the translated code path is what closes the cycle.

## What to do if it recurs

The durable fix belongs in `writing.py`/the entry machinery: a stored exception must not keep the writer's frames (drop `__traceback__` where errors are captured), or the writer's commit should not depend on refcount finalisation alone. The evidence trail: `/tmp/wtrace2.py` (plugin), `/tmp/tb2.txt` (long traceback), `/tmp/bt-probe` (basetemp with the 0-then-1450 file).
