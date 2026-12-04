---
title: "Round 203: fill snapshots, readers honor their declared type, and the parse tables gate template calls"
kind: "instruction"
summary: "A fill snapshots a container column's rows; a TTreeReaderValue answers its declared container; the parser's STD_TYPES/KNOWN_TEMPLATES gate template-template calls; refusals must leave the tree clean."
tags: [xrdroot, round-203, tfill, ttree-readervalue, nested-containers, refusals, coverage-gate]
created: "2026-12-03T13:26:21.797Z"
updated: "2026-12-03T13:26:21.797Z"
---
Round 203 of the xrdroot Ralph loop closed with a rule the earlier rounds kept re-learning: a harness FAIL whose stdout shows the test's own comparison machinery running (ROOT's `IsSame` printing ERROR, a differ message) is not a feature wall — measure the DATA first. The `io/cpp11Containers` FAILs looked like missing nested-container support, but two of the three real bugs were elsewhere: `TTree::Fill` kept live references to a container column's items and packed the bytes at seal time, so every entry held the *final* state of a container refilled between fills (read-back event 0 answered `entries=20` where the fill-time state was 10); and a `TTreeReaderValue<std::list<double>>` answered `vector<double>` — the branch record's leaf spelling, asked before the declared type — so ROOT's own overload set fell through to the generic template and printed ERROR lines into the .ref diff. The probe chain that found them: run the macro standalone with `gVerboseComparison=true` (the harness's stdout/stderr split hides that the differ lines go to stderr and the ERRORs to stdout), then bisect the macro's own flow with a minimal `.C` that writes two events and prints both sides' bin contents per event.

```mermaid
flowchart TD
    A["harness FAIL: 'Objects differ!'"] --> B{"the comparison ran at all?"}
    B -- "yes: the overloads resolved" --> C["measure the data, not the feature"]
    C --> D["fill-time snapshot missing:<br/>every entry holds the final state"]
    C --> E["reader answered the wrong type:<br/>IsSame fell to the generic"]
    B -- "no: a TypeError in the macro" --> F["the parse tables:<br/>forward_list spelled a comparison"]
    D --> G["store.Slot.keep deep-copies ROWS items"]
    E --> H["reader._made asks the declared type first"]
    F --> I["STD_TYPES + KNOWN_TEMPLATES carry the name"]
    G & H & I --> J["both cpp11Containers walls become PASSes"]
```

## The round's three fill/read contracts, now pinned

- `store.Slot.keep` deep-copies a `ROWS` column's items at the fill (`_at_fill`): everything else is read as something nothing can change — a number, a string, an array the address copied. The same `TH1::AddDirectory(0)` rule as the read-side `containers._held` deepcopy applies.
- `reader._made` asks the `TTreeReaderValue`'s declared type before the branch's classname (`_container_of(self._type, value)` first); `_object_value` consults `_made` for values the branch dressed as kit containers too (`hasattr(type(value), "__cpp_name__")`).
- `pycxx.cursor`'s `STD_TYPES` and `KNOWN_TEMPLATES` must carry *every* standard container name a call's template arguments can spell: `forward_list`, `unordered_multimap`, `unordered_multiset` were missing and `check<std::forward_list>(...)` — a template-template call whose head carries `typename V=allocator<T>` — was emitted as a *comparison* and crashed at runtime.

## The refusal gates a nested branch needs (and the tree-cleanup bug they exposed)

`wcolumns._require_laid_out` is the *pair-member* gate — a map below the top of another container refuses in the reader's own words ("this kit's reader reads a map at the top of a branch or as a sequence's item"); `_require_item` is the *sequence-item* rule, recursing (`map<int,vector<vector<int>>>` refuses at Branch). The distinction matters: `vector<map<int,TH1F>>` is the harness's own shape — a sequence's item MAY be a map; a pair's member may not. Making the map arm land turned `_stl_extras`' number-content arm, `files._dressed_half`'s list-rebuild, and `_reached`'s/`_nested_column`'s None arms into dead code — all removed, not excused. And a refused `Branch` used to leave its slot in the tree, poisoning every later read with the old refusal (a probe's second, different, branch re-raised the first's sentence): `tree._branch_from` now takes the added slots back on failure.

## What is still open, priced in the queue

`W0-271`'s remaining arms: the hashed containers (`execUnorderedSet.C:45` — `unhashable type: 'vector<TH1F>'`, the kit's unordered set needs a hash for class-valued vector items) and arm (b)'s declared-class containers (`01/test1.cxx:125`). A `vector<vector<int>>` (a sequence of number sequences) is claimed by the `Nested` object path (`objects._nested` takes it when `nested_members` of the item answers none) and what it writes is unmeasured. `W0-310` opened: the branch records spell every sequence's class the `vector` way where ROOT's own file names the container it was declared as (measured on the oracle: a `std::list<double>` branch carries `list<double>` in both `GetClassName` and the leaf's type), with ten `startswith("vector<")` gates across the reader, selector and RDF named for the work.
