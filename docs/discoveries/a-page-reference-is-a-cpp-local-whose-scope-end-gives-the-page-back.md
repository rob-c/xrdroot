# A page reference is a C++ local, and its scope's end gives the page back

`ROOT::Internal::RPageRef` is what `RPagePool::GetPage` and `RegisterPage` answer, and ROOT's own
`ntuple_pages.cxx` holds one in a bare block: `{ auto pageRef = pool.GetPage(key, 0); }`. The
release happens in `~RPageRef`, so the reader's engine had to grow a `_destruct` — the translator
spells every C++ destructor that way — for anything to happen where the block ends.

## What the translator reaches

`src/xrdroot/pycint/dialect.py` answers `ROOT::Internal::RPageRef` for both pool methods and lists
the name among the guarded classes, so a translated `auto pageRef = pool.GetPage(...)` becomes a
Python local the translator closes with `pageRef._destruct()`. That call has to exist on the
engine's class: before pyrootfile v2.6.2 it did not, and `Pages.Pool` failed with
`'RPageRef' object has no attribute '_destruct'` thrown in the test body.

```mermaid
sequenceDiagram
    participant C as translated C++ block
    participant P as RPagePool (pyrootfile)
    participant R as RPageRef
    C->>P: RegisterPage(page, key)
    P->>R: RPageRef(page, pool, entry) with refs=1
    C->>C: block ends
    C->>R: _destruct()
    R->>P: _release(entry) - refs 1 -> 0
    P->>P: the unpinned entry leaves the pool
    C->>P: GetPage(key, 1)
    P-->>C: an empty reference
```

## Why `Release` is the destructor

`Release` already carries a `_released` flag, so a hand release followed by a scope's end gives one
reference back, not two — which is exactly what ROOT's `~RPageRef` does after an explicit
`Release()`. The engine therefore aliases the destructor to `Release` rather than counting.

## What pins it here

`tests/test_cint_scope_destructors.py` runs a translated `RPageAllocatorHeap` / `RPagePool` block: it
asserts the second look-up finds no page once the block has ended, and that removing `_destruct`
makes the same source raise ROOT's own message. The pin in `pyproject.toml` is the version that
carries the fix.
