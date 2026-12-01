---
title: "A class is named by GetNormalizedName, which ShortType is not"
kind: "gotcha"
summary: "A class's registered name comes from GetNormalizedName, which moves a type's own const to the front; ShortType does not, and adding the rule there renames dictionaries."
tags: [type-names, reflection, tclassedit, const, oracle]
created: "2026-11-29T18:45:38.266Z"
updated: "2026-11-29T18:45:38.266Z"
---
The name `TClass::GetClass` answers with is `TClassEdit::GetNormalizedName`'s, not `ShortType`'s. The one rule the two disagree on is a type's **own** `const`, which `GetNormalizedName` moves to the front at every level of a template — so a class asked for as `vector<Data<int const> >` is *named* `vector<Data<const int> >`, and a reference that prints a name differs by exactly that.

## The rule, measured on the 6.40 oracle

`ROOT.TClassEdit.GetNormalizedName(ROOT.std.string(), name)` and `ROOT.TClassEdit.ShortType(name, 0)`:

| written | `GetNormalizedName` | `ShortType` |
|---|---|---|
| `int const` | `const int` | `int const` |
| `unsigned int const` | `const unsigned int` | `unsigned int const` |
| `vector<int> const` | `const vector<int>` | `vector<int> const` |
| `vector<Data<int const> >` | `vector<Data<const int> >` | unchanged |
| `Data<int const>` | `Data<const int>` | unchanged |
| `int* const` | `int*const` | unchanged |
| `const int` | `const int` | `int` |
| `const char*` | `const char*` | `char*` |
| `pair<const string,Data<int> >` | unchanged | unchanged |

Three cases a re-derivation gets wrong: a `const` after a `*` or `&` belongs to the **pointer** and stays there, written against the star with no space (`int*const`); a *leading* `const` never moves; and the rule recurses, so only the innermost node's trailing `const` moves out of *that* node.

```text
  vector<Data<int const> >        vector<Data<const int> >
     |        |                       |        |
     |        +-- node: int            +-- const int   (moved to the front of its node)
     +-- node: Data<...>                  Data<...>    (its own tail has no const)
```

## Where it lives here

`cppstd/typenames.normalize_name` is the whole rule (`_const_hoisted`, `_own_const`), `TClassEdit.GetNormalizedName(target, name)` is ROOT's signature — it writes into the `std::string` it is given, as `GetInterpreterTypeName` writes into its own — and `pyroot/core/reflection._known_as`, the name `TClass.GetClass` builds, goes through it. `roottest/root/io/tclass/InterpActualClass` compares that name and reads `vector<Data<const int> >`; before this it differed by one line.

## The trap

`short_type` is *not* the function to add this to. It is `TClassEdit::ShortType`, ROOT answers `int const` unchanged, and a change there would rename every class whose dictionary a `ShortType` call built. Two functions, two answers, one of them the name a class is registered under.
