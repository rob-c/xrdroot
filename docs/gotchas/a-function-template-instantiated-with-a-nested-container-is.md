---
title: "A function template instantiated with a nested container is named __N, and the call inside it is untyped"
kind: "gotcha"
summary: "An instantiation whose deduced type cannot be spelled is named `__N`, so its candidate declares unsubstituted source text and no call matches — and the untyped call then runs the generic body, which still names the template parameter."
tags: [translator, templates, overloads, cpp11containers, instantiation]
created: "2026-11-29T17:17:53.335Z"
updated: "2026-11-29T17:17:53.335Z"
---
A `function_template` whose instantiation cannot spell its deduced type is named `__1`, `__2`, … — and because the candidate's *declared* type is then unsubstituted source text, no call can be matched to it, so an argument-typed call runs the generic body, which still contains the template's own parameter names.

## The chain, measured on ROOT's own `roottest/root/io/cpp11Containers`

`commonUtils.h` has `template<class Cont> void fillHistoAssoCont(Cont&)` writing a `std::vector<contPair_t>` where `using contPair_t = std::pair<typename Cont::key_type, typename Cont::mapped_type>;`. The translated macro dies at `commonUtils.h:325` (`for (auto& el : cont) v.emplace_back(el);`) with

```
TypeError: xrdroot.cppstd.containers.pair<Cont::key_type,Cont::mapped_type>() argument after * must be an iterable, not int
```

The traceback names the whole path, and each step is emitted code you can read in `xrdroot.pycint.translate_file(FILE)`:

```text
fillHistoNestedAssoCont__1 calls  fillHistoAssoCont(hCont, n)      <- untyped: the loop variable has no type
fillHistoAssoCont   (the generic body) has
                  v = ROOT.vector['std::pair<Cont::key_type,Cont::mapped_type>']()
                  v.emplace_back(el)                                -> pair<Cont::key_type,...>(*el)
```

and the dispatch that chose `__1` is

```python
fillHistoNestedAssoCont = Overloaded('fillHistoNestedAssoCont',
    (fillHistoNestedAssoCont__1, 1, 2, (AN_OBJECT, INTEGRAL), ('NestedCont', None)),
    (fillHistoNestedAssoCont__2, 1, 2, (AN_OBJECT, INTEGRAL), ('unordered_set<T,HASH,EQ,ALLOC>', None)),
    ...)
```

so every candidate's declared type is **source text with a template parameter in it**. An exact-type rank (the one overload selection got in round 186) can never match it, and the shape rank cannot either — the actual argument is a `vector<...>` and no candidate's head is `vector` — so the first candidate that fits by Python kind wins.

## Why the instantiation is `__1`

`fillHistoNestedAssoCont` is instantiated twice in the macro, for a `vector<map<int,TH1F>>` and for a `map<int,vector<TH1F>>`, and both suffixes are **numeric**. A name is only spelled when the deduced type can be spelled; a nested container's spelling loses the argument, and the fall-back is a counter.

## What to build, in order

1. **Spell the deduced types.** An instantiation's suffix should be the mangled deduced types (`__std_vector_std_map_int_TH1F`), which makes the type available at all.
2. **Record them as the candidate's declared types** instead of the source spelling, so the exact-type rank can find them.
3. **Or refuse**: a call to a `function_template` whose generic body still mentions an unbound template parameter is not a program that can run, and a full-sentence refusal naming the type it could not instantiate is better than a `TypeError` from inside a body that was never substituted.

Step 3 alone turns a wrong answer into a named gap; steps 1-2 are what make the call **work**.

## Resolved, by deduction rather than by mangling (round 197)

The chain above was right about the symptom and wrong about the fix. The calls'
argument types were **known** - `check__int_std_map`'s body holds
`ROOT.map['int', 'std::vector<TH1F>'](...)` - and C++ does not choose between a name's
template overloads by declared text at all: it **deduces**, refusing any overload whose
pattern the argument cannot match. `_template_taking` refused to choose whenever a name
had more than one template and left the call to the run's dispatcher, whose kind rules
alone then picked the first candidate.

`emit_templates._template_taking` now keeps the templates whose `deduce_call` succeeds
and takes the most specialized where more than one does - so
`fillHistoNestedAssoCont(contHistoVec)` instantiates `__std_map_int_std_vector_TH1F`
with a body substituted whole: `ROOT.vector['std::pair<int,std::vector<TH1F>>']()`, the
alias through `MEMBER_TYPES`, the nested `fillHistoCont` call instantiated in its turn.
The emitted `__1`/`__2` stand-ins remain only for calls whose argument types the
translator cannot work out - an `auto` local - where the run's kind rules still pick the
first candidate, which is the fidelity gap the third of round 197's tests pins.
