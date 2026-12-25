---
title: "A member's layout name is the normalised spelling, so a std::unique_ptr is a pointer"
kind: "discovery"
summary: "GetNameForIO leaves a std::-qualified unique_ptr alone, but a TStreamerInfo member declared std::unique_ptr<T> is laid out as T*: ask the layout helper for the normalised spelling. Measured on 6.40.04."
tags: [classedit, streamer, unique_ptr, normalisation]
created: "2026-12-25T13:43:52.697Z"
updated: "2026-12-25T13:43:52.697Z"
---
Two ROOT functions answer a smart pointer's name differently, and xrdroot needs both: `TClassEdit::GetNameForIO` is handed a name as it was written and leaves one written `std::unique_ptr` alone, while the name a member is laid out under comes from the spelling normalised first, so the `std::` is already gone. Feeds the same declaration to both and only one of them unwraps it.

## What the oracle answered

An interpreted `namespace uq { class Holder { std::unique_ptr<TH1> h; std::vector<std::unique_ptr<const MyObj> > v; std::unique_ptr<std::list<std::unique_ptr<const MyObj> > > nested; std::map<std::unique_ptr<MyObj>, std::shared_ptr<MyObj> > m; }; }` gives these `TStreamerElement::GetTypeName()` answers on 6.40.04:

| member declared | laid out as |
|---|---|
| `std::unique_ptr<TH1> h` | `TH1*` |
| `std::vector<std::unique_ptr<const MyObj> > v` | `vector<const uq::MyObj*>` |
| `std::unique_ptr<std::list<std::unique_ptr<const MyObj> > > nested` | `list<unique_ptr<const uq::MyObj,default_delete<const uq::MyObj> > >*` |
| `std::map<std::unique_ptr<MyObj>, std::shared_ptr<MyObj> > m` | `map<uq::MyObj*,shared_ptr<uq::MyObj> >` |

`TClassEdit::GetNameForIO` on the same spellings answers "unchanged" for the first, the third and the fourth, and `vector<const MyObj*>` only when the inner pointer is written without its `std::`. On the short spellings it agrees row for row: `unique_ptr<const MyObj>` is `MyObj*`, `vector<unique_ptr<const MyObj> >` is `vector<const T*>`, `A<unique_ptr<T> >` keeps its name because `A` is not one of the standard containers ROOT reaches through.

So the rules are one function's, and the disagreement is entirely in the input: `_io_written` reaches a bare `unique_ptr` at any depth, keeps one a second `unique_ptr` holds, drops the outer `const` and keeps a nested one, and writes two closing brackets apart. The layout caller asks it with `qualified=True`, which lets `std::unique_ptr` and `::std::unique_ptr` count as the same pointer; the `GetNameForIO` caller does not, and so sees the name it was given.

## Why the writer cared

`declared._unwrap_unique_ptrs` decides whether a declared member is a pointer or a value. Left unchanged, a `std::unique_ptr<StreamerBase>` member was refused outright by `pyrootfile/wdeclared.py` ("which this writer does not know how to lay out in a ROOT file"), and a class whose members are nested pointer collections went down the `RowItem` path instead of being laid out — two test files' worth of behaviour resting on one flag.

```mermaid
flowchart TD
    decl["std::unique_ptr<TH1> h"] --> norm["normalised spelling: unique_ptr&lt;TH1&gt;"]
    norm --> layout["_io_written(..., qualified=True)"]
    layout --> lo["layout name TH1*"]
    written["same declaration as written"] --> io["_io_written(...)"]
    io --> ioAns["GetNameForIO: std::unique_ptr&lt;TH1&gt;"]
```
