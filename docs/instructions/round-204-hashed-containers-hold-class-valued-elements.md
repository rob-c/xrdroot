---
title: "Round 204: hashed containers hold class-valued elements"
kind: "instruction"
summary: "Round 204: how the hashed containers of class-valued items landed — the hash law, the no-`<` iteration, the printed-form branch, and the dispatcher's partial ordering."
tags: [containers, hash, unordered_set, overloads, w0-271, branches]
created: "2026-12-03T14:52:25.117Z"
updated: "2026-12-03T14:52:25.117Z"
---
Round 204 landed the hashed containers of class-valued items (W0-271's a-hashed arm): an `unordered_set<vector<TH1F>>` now constructs, iterates, branches and reads back, so ROOT's `execUnorderedSet.C` passes whole. Four root causes sat under one wall, and each has its own fix site.

```mermaid
flowchart LR
    A["unordered_set&lt;vector&lt;TH1F&gt;&gt;\nROOT's execUnorderedSet.C:45"] --> B["the elements must hash\ncontainers.__hash__ x6\n(hash what == compares)"]
    A --> C["iteration must not ask &lt;\n_renamed overrides _ordered/_flat\n(sorted when the elements order themselves)"]
    A --> D["the branch must be records\nCollection.members/type_name\n(was: Char_t of str(the_set))"]
    A --> E["the reader must decode it\ncxx.SEQUENCES += unordered_multiset"]
    A --> F["IsSame overload choice\ncppstd/objects._ranked\n(deduction refusal + pin count)"]
    B & C & D & E & F --> P["execUnorderedSet.C: exit 0,\nstdout byte-equal to the .ref"]
```

## A hashed container's elements must hash, and each container hashes what its `==` compares

`cppstd/containers.py` gives `_Vector`, `_ObjectVector`, `_Pair`, `_Map`, `_Set` and `_MultiMap` a `__hash__` — each the same projection its `__eq__` compares (a sequence its items' own hashes, a pair its two members, a map its pairs without an order, a set its elements). C++ gets the hash from the test's own `std::hash` specialisation; cppstd cannot reach test code (it is the bottom component), so the generic hash is the only design. `RVec` stays unhashable: its `==` answers NumPy's elementwise array, not a predicate a hash can agree with.

## An unordered spelling iterates without asking its elements to order themselves

`std::set<T>` promises order and C++ refuses to compile one whose `T` has no `operator<`; `unordered_set<T>` promises nothing and must not ask. `_renamed`'s made classes override `_ordered`/`_flat` with the hash table's own order, but only when the elements cannot order themselves (`_ordered_by_less`: a `<` any class in the kind's MRO before `object` wrote) — numbers, strings and `TObject`-derived classes keep the sorted iteration every existing pin records. `_Set.__repr__` routes through `_ordered` too; a repr that sorts is the same crash.

## A branch of a set of a class's objects was its printed form

`Collection`'s `text` flag was answered "is the element kind not a dtype", so `unordered_set<TH1F>` claimed text and the branch was one `Char_t` leaf of `str(the_set)`. `text` now means "the elements are strings"; the address carries the same members a vector of the element does, and `type_name` is the set's own honest class. The set classes (`_set_class`/`_multiset_class`) carry `value_type`/`element` like a vector's do, and `cxx.py`'s `SEQUENCES` gained `unordered_multiset` — the reader's decode table had the same hole R203 found in the translator's `STD_TYPES`/`KNOWN_TEMPLATES`.

## The dispatcher now orders templates that share a shape

`IsSame(unordered_set<T>, ...)` and `IsSame(unordered_set<vector<T>>, ...)` both fit a set of vectors, and the first-fit shape tier picked the generic. `cppstd/objects.py`'s `_ranked` now applies C++'s two steps: `_same_shape` refuses a pattern whose written-out template argument cannot be deduced (`_drew`: `unordered_set<vector<T>>` will not take a set of histograms), and among the survivors `_pins` — the count of templates the declared pattern writes out — prefers the more specialized. A call inside a template's own body reaches this tier because its `T` is opaque until the instance runs.
