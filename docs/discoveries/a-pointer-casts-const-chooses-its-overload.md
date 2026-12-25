---
title: "A pointer cast's const chooses its overload, and no type spelling writes it"
kind: "discovery"
summary: "`(const T *)0` and `(T *)0` reach different overloads, so both the cast's spelling and the parameter ranking must keep `const`; pycxx's generic `type_text` never writes it."
tags: [pycxx, overloads, translator, roottest, const]
created: "2026-12-25T14:31:00.000Z"
updated: "2026-12-25T14:31:00.000Z"
---

`roottest/cling/const/runConst.C` declares `const MyClass4 *g(const MyClass4 *)` and `MyClass4 *g(MyClass4 *)`, calls `g((const MyClass4 *)0)` and then `g((MyClass4 *)0)`, and its reference output is `with const MyClass4*` followed by `with MyClass4*`. We printed `with const MyClass4*` twice, and the reason took two separate defects in pycxx: the translator spelled both casts as the same class, and the dispatcher then treated `const T *` and `T *` as equally exact and let the first declaration take the call.

## C++ ranks the two calls differently

Qualifying a pointer is a standard conversion - `T *` converts to `const T *` - and nothing converts back. So `g(T *)` is an exact match for a `T *` argument, `g(const T *)` is not, and the reverse call has only one viable overload. A dispatcher that strips `const` before comparing parameters can never tell the two calls apart, and one that strips the `const` off the cast can never tell the two arguments apart either.

## What had to change, in pycxx v2.11.17

`emit_calls.null_class` spells a null's class with the `const` its cast wrote, so `(const MyClass4 *)0` is handed over as `null_of('const MyClass4')` and not `null_of('MyClass4')`. `std.objects._spelling_rank` then answers `_EXACT` for a parameter spelled the argument's own type, `_DROPPING_CONST` for one that matches only with its leading `const` dropped, and `_ELSEWHERE` otherwise; `_typed_candidates` keeps the exact group when it is non-empty and falls back to the const-dropped group only when it is empty. The fallback is still needed: a `str` argument spells `char*` and only `const char*` is ever declared.

```mermaid
flowchart LR
    A["(const MyClass4 *)0"] --> B["null_of('const MyClass4')"]
    C["(MyClass4 *)0"] --> D["null_of('MyClass4')"]
    B --> E["_spelling_rank: only constMyClass4* is EXACT"]
    D --> F["_spelling_rank: only MyClass4* is EXACT"]
    E --> G["with const MyClass4*"]
    F --> H["with MyClass4*"]
```

## Where the next person will trip

`pycxx.emit_names.type_text` writes a type as a *template argument* - `double`, `Box<int>`, `unsigned char[4]` - and deliberately writes no `const` and no `static`. Anything that needs a qualification in a spelling has to put it there itself, as `null_class` does; adding `const` to `type_text` would change every template-id the translator emits. A `NullPointer`'s own name is normalised by `_argument_type` (`_normal_signature`, so no spaces and no `std::`), because a parameter's spelling is normalised the same way and `const MyClass4 *` with its space would match nothing.

Two pycxx tests hold the rule in place: `test_a_null_pointer_cast_keeps_the_const_the_cast_wrote` reads the emitted source, and `test_the_overloads_a_const_and_a_plain_null_reach_print_their_own_legends` runs a program and asserts both printed lines. Removing either half of the fix makes both fail.
