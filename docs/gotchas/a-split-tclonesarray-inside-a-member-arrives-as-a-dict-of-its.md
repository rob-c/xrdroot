---
title: "A split TClonesArray inside a member arrives as a dict of its columns"
kind: "gotcha"
summary: "A TClonesArray nested in a member of a declared class reads back as a dict of columns unless converted() rebuilds it, so Clear()/At() on it fail; rebuild it from the columns at both bind.py and declared.py."
tags: [trees, tclonesarray, reading, history, declared-classes]
created: "2026-12-05T16:00:55.047Z"
updated: "2026-12-05T16:00:55.047Z"
---
ROOT splits a `TClonesArray` member into the array's own count leaf plus one branch per member of every object, and this reader hands that collection back as a **dict of columns under the collection's own name** — not as the array. Anything that merely assigns that dict replaces the `TClonesArray` the member's constructor made, so `fHits->Clear()` is called on a `dict` and the tutorial dies with `AttributeError: 'dict' object has no attribute 'Clear'` (tree131_clones_event.C, whose `TUsrHitBuffer::Clear` is `fHits->Clear()`).

```mermaid
flowchart LR
  B["branches fHitBuffer.fHits<br/>+ .fNumber .fTimes[2]"] --> R["reader: dict of columns"]
  R --> I["_Inside.put / converted"]
  I -->|"rebuilt(..., current)"| A["the TClonesArray the<br/>constructor made"]
  A --> C["Clear() and At() work"]
```

## Where it has to be handled

- `pyroot/trees/bind.py::_Inside.put` — a column of a member's own members, `fHitBuffer.fHits`, where the attribute already holds the constructor's `TClonesArray`: fill it with `rebuild.rebuilt("TClonesArray", value, current)`. A leaf *under* the array writes nothing, its columns were the objects'.
- `pyroot/core/declared.py::_clones_member` (reached from `converted`'s pointer arm) — a class-typed member of a record, e.g. `BindHits::fHits` filled by `_fill`.

`rebuild._objects` divides the row into one object's members at a time; a fixed array's column is named `fEventTime[3]`, the width coming from the bracket, and `rebuild._column` maps that key back onto the member `fEventTime`.

## The symptom looks like a translator bug

The first failing line is C++ (`event1->Clear()`) and the traceback names no Python, so it is easy to blame the translator. Print `type(event1.value.fHits.fHits)`: a dict there means the read, not the translation.
