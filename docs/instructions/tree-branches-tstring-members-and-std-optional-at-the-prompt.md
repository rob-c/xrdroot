---
title: "Tree branches, TString members and std::optional at the prompt"
kind: "instruction"
summary: "A variable whose address a later prompt line takes becomes a cell in every translation, TTree counts echo (long long), TString indexing is a char, and std::optional exists."
tags: [pycint, cppstd, pycxx, prompt, ttree, tstring, optional]
created: "2026-11-27T13:30:11.068Z"
updated: "2026-11-27T13:30:11.068Z"
---
Typing `TTree`/`TFile` loops, `TString`, `TList` and C++17's `std::optional` at the live prompt turned up five divergences from ROOT's cling; all are fixed and pinned by tests. Probes ran through `~/.local/root-oracle/bin/root -l -b` and `python -m xrdroot root -l`; the tree round trip (`g1b`) and the `TString`/`TList`/`TMath` battery (`g2`) now diff clean.

## A tree's branch address, taken after the variable was declared

```text
double e = 0;            e is a plain number in the session
t.Branch("e", &e, …);    the address is taken here - and this line is never kept in the unit,
                         since a caught statement's value line is not part of it
```

so every later translation read `e` as a plain number while `TTree` held the cell: `Fill` recorded zeros and `GetEntry` wrote into a cell nothing read. Two halves fix it:

- `Unit.addressed` remembers the names any input takes the address of (`_addressed`, a regex over the typed text), and `translate_declaring(..., addressed=…)` puts them into `program.global_cells`, so *every* translation of the session now emits `e = Cell(0.0, 'double')`.
- `Unit._upgraded` moves the value the session already holds into a `Cell` when a translation declares it as one.

An earlier attempt - keeping the caught statement as a declaration in the unit - recursed through `gROOT->ProcessLine`, which runs a line in the same unit; the addressed-names set has no such effect.

## Types and members

- `TTree::GetEntries`, `GetEntriesFast`, `GetEntriesFriend`, `Draw`, `GetSelectedRows` and `LoadTree` answer a `Long64_t`: `(long long)`, not `(int)` (`pycint/dialect.py::RETURNED`).
- `s[0]` of a `TString` is a `char` - `(char) 'h'` - which `infer._type_index` now knows from the dialect's `string_classes`, the same way it knows a `std::string`'s.
- `TString::ToUpper`, `ToLower`, `Strip`, `Chop`, `Resize` and `Clear` answer nothing, so a line holding one prints nothing; only `ReplaceAll`, `Replace`, `Insert`, `Prepend`, `Append` and `Remove` answer `TString &`.

## std::optional

`std::optional<T>`, `std::make_optional` and `std::nullopt` were refused by name. `cppstd/optional.py` has the value wrapper - `has_value`, `value` (throwing `std::bad_optional_access` as `CppOutOfRange`), `value_or`, `reset`, `emplace`, `swap`, `__deref__`/`__getitem__(0)` for `*o`, and equality with `nullopt` - and `cppstd.containers.TEMPLATES["optional"]` makes `std::optional<int>` a class whose element is `int`. `ROOT.std.optional` and `ROOT.std.make_optional` reach it, so `*m` of `std::make_optional(7)` is `(int) 7` and `none.value_or(3)` is `(int) 3`.

## Still different

cling's diagnostics (source line, caret and `note:` lines), and the spelled-out element types - `std::optional<std::basic_string<…>>::value_type` where this prints `(const char *)`, `std::vector<…>::value_type` where it prints `std::string`. ROOT's own `std::ref` shadowing (`auto &&ref = v;` is an error there) is not emulated.
