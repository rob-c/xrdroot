---
title: "Structural RNTuple fields have no type name — the emulated check must not catch them"
kind: "gotcha"
summary: "ROOT writes four kinds of RNTuple field with an empty type name (collection headers, cardinalities, anonymous leaflist records, structural members); the emulated-class check must key on names, hold them as lists, and skip their name casts — or GetModel refuses whole files."
tags: [rntuple, structural-fields, collections, anonymous-records, emulation, importer, wave-rn4]
created: "2026-12-22T08:44:14.495Z"
updated: "2026-12-22T08:44:14.495Z"
---
The RN4 harvest found that ROOT's RNTuple on-disk format keeps four kinds of field with **no type name at all** — structural fields — and every one of them broke the emulated-class check the wave introduced: a collection's own header (`_collection0`), the cardinality it counts with (`_0`), the anonymous record a leaflist makes (`branch` with `a/I:b/I`), and the members of a structural record are all written with an empty `GetTypeName()`. `reader.GetModel()` refused such files with `unknown type: ` and the RNTupleImporter floor was lost over it.

## The rules that hold

In `src/xrdroot/pyroot/ntuple/reading.py`, `model.py` and `fields.py` (commit `432bd89`):

- A class nothing declares has a **name** — the name is what is undeclared. `_undeclared` requires a non-empty `kind.cxx`.
- A kind with an item and an empty name is a **structural collection**: its whole subtree is the file's own shape, which the model builds itself, so `_needs_emulation` returns False without walking it. A *named* collection (`std::vector<Event>`) still recurses and still needs emulation.
- `_refuse_a_different_field` skips the type-name cast when the file names no type — the structural role comparison is the whole of what ROOT asks of such a field.
- `_field_holder` gives a structural collection a `_ListHolder` (it would otherwise KeyError in `_container_class('')`), and `_put_item` fills it vector-style — `push_back`, not a set's one-arg `insert`, which is Python `list.insert` on `_ListHolder` and demands `(position, value)`.
- A vector of bitsets converts its items (`kind.item.value`) before push-back, or the holder keeps raw numpy arrays with no `to_string()`.

## Diagnosis

A gtest case dying at `RNTupleReader::Open` with `C++ exception "''"` is `str(KeyError(''))` — a dict lookup on the empty structural name, almost always `_container_class` or `HOLDERS` reached with an empty `kind.cxx`. And `GetPtr[RVec[float]]` in a *Python* probe means `RVec<double>` (Python `float` is C++ `double`); spell `RVec["float"]` to name C++ `float`. A traceback showing `/tmp/xr-gtree/pycxx/src/...` is not engine skew: the campaign worktree vendors all fourteen engines as its kit at their pinned tips, matching the editable engine worktrees — check `git -C <worktree>/<engine> log -1` before suspecting skew.

```mermaid
flowchart LR
    file["file: _collection0 '' / _0 '' / branch ''"] --> kinds["_readable kinds"]
    kinds --> undecl["_undeclared:<br/>record AND dict AND named?"]
    undecl -- unnamed --> structural["structural: no emulation<br/>holder = _ListHolder"]
    undecl -- "named, undeclared" --> emulated["needs emulation or refusal"]
    structural --> fill["_put_item: push_back(value(item))"]
    structural --> reconcile["name cast skipped"]
```
