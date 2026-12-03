---
title: "A full specialisation is keyed by the template its own parameters deduce against"
kind: "discovery"
summary: "A function specialisation's arguments live in its own parameters — `<>` deduces them — and its key must be the template those parameters deduce against, or every `<>` specialisation of one name overwrites the last and no instance ever finds any of them."
tags: [c, templates, specialisations, translation, roottest]
created: "2026-12-02T01:02:00.000Z"
updated: "2026-12-02T01:02:00.000Z"
---

ROOT's `roottest/root/io/cpp11Containers/commonUtils.h` writes its `IsSame` compare
helpers as one overload set of fifteen function templates plus seven specialisations:
five full ones written `template <> bool IsSame<>(const double&, const double&)` and two
with an explicit argument, `IsSame<double>(const unordered_set<double>&, ...)`. The
translator's registry keyed a specialisation by what it wrote: `<>` gives an empty
argument list, so all five full ones landed on the same key — `IsSame<>` — and each
overwrote the last; the lookup an instance makes — `IsSame<double>`, the spelled
arguments — never found any of them, and a `TH1F` compare fell back to the primary
template's `a == b`, which for two histograms is object identity and answers "not
identical" for equal ones.

Two rules fix it, both C++'s own:

1. **A full specialisation's arguments are carried in its parameters**, as C++ deduces
   them: `<>` with `(const TH1F&, const TH1F&)` is the specialisation for `T = TH1F`.
   `deduce_call` — the same deduction a call site's arguments run — reads them out.
2. **A specialisation is *of* the template its parameters deduce against**: the
   `unordered_set<double>` one belongs to the `unordered_set<T>` overload, not the
   primary a bare `same<double>` of doubles would specialise. Two templates of one name
   must be told apart in the key by their own parameter patterns — as C++'s mangling
   does — or their specialisations for the same spelled arguments collide again.

The instance lookup and the specialisation registry now build their keys the same way,
through the one `key()`/spelling machinery, so an instance of the right template for the
right arguments finds its specialisation's body — and the `sizeof` inside the generic
lambda such a body often carries (the bitwise-compare idiom) is answered at run from the
value, since a generic lambda's `operator()` is itself a template whose sizes are
per-call.

One more finding on the way: the prototype/definition merge that files parsed functions
keyed a type by its head alone, so `unordered_set<T>` and `unordered_set<vector<T>>`
were one "prototype and definition" and the plain one was silently dropped from the
overload set. The key now carries the template arguments a type is written with.
