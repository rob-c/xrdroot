---
title: "TTreeReader and its values were already implemented"
kind: "discovery"
summary: "TTreeReader, TTreeReaderValue and TTreeReaderArray already live in xrdroot.pyroot.trees.reader — check `getattr(R,name).__module__` before writing one; the dump lists only ROOT::Internal template machinery."
tags: [trees, reader, api-coverage, duplicate]
created: "2026-11-30T07:28:34.479Z"
updated: "2026-11-30T07:28:34.479Z"
---
`TTreeReaderValue`, `TTreeReaderArray` and `TTreeReader` are **already implemented** in `xrdroot.pyroot.trees.reader` — check with `getattr(R, name).__module__` before writing one. The coverage dump calls them missing because ROOT's dictionary lists the internal template families (`ROOT::Experimental::Internal::TTreeReaderValueFastBase`, `ROOT::Internal::TArrayProxy<…>`) that a Python kit has no counterpart for, not the user-facing class a macro instantiates.

```bash
python -c "
import xrdroot.pyroot as R
for n in ('TTreeReader','TTreeReaderValue','TTreeReaderArray'):
    o = getattr(R, n, None); print(n, '->', o.__module__, o.__qualname__)
"
# TTreeReader       -> xrdroot.pyroot.trees.reader TTreeReader
# TTreeReaderValue  -> xrdroot.pyroot.trees.reader TTreeReaderValue
# TTreeReaderArray  -> xrdroot.pyroot.trees.reader TTreeReaderArray
```

```mermaid
flowchart LR
    A["api-coverage says TTreeReaderValue missing"] --> B["getattr(R,'TTreeReaderValue').__module__"]
    B --> C["xrdroot.pyroot.trees.reader — implemented"]
    A --> D["what the dump really lists"]
    D --> E["ROOT::Internal::TArrayProxy<...> x14, ROOT::Experimental::Internal::TTreeReaderValueFastBase"]
    E --> F["C++ template machinery, no Python counterpart"]
```

## The cost of not checking

A `TTreeReaderValue` class was written into a new `pyroot/core/readervalues.py` with its own `CONVERTERS` table, registered in `SUBMODULES` — and then `R.TTreeReaderValue(r, "branch")` resolved to the **existing** class and raised `TypeError: _Read.__init__() takes 3 positional arguments but 4 were given`. The new module shadowed nothing, exported nothing, and was deleted. Twenty minutes for a class that has been in the kit the whole time.

## The check that catches this in one line

`grep -rln "class TTreeReaderValue\|def TTreeReaderValue" src/xrdroot/` — or the `getattr(...).__module__` above. Do it before writing any class the dump names; two of the nine I planned (`TEntryList`, `TTreeReaderValue`) and their neighbours (`TTreeReaderArray`, `TTreeReader`) were already there.
