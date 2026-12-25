---
title: "A null pointer constant fits a pointer parameter and a number alike"
kind: "discovery"
summary: "An overload set must be narrowed by the argument that is an address before the one that is a 0, because a 0 fits `int` and `int *` both; ROOT's `TheClass::a` proves the choice."
tags: [pycxx, overloads, translator, roottest]
created: "2026-12-25T13:58:36.000Z"
updated: "2026-12-25T13:58:36.000Z"
---

The translator narrows an overload set one argument at a time, and a `0` fits an `int` parameter as well as C++'s null pointer constant fits a pointer one. So `t.a(0, &i)` narrowed itself to `a(int, int)` on its first argument and threw `a(int *, int *)` away before the argument that names it was ever asked - because `&i` reaches the dispatcher as a `Cell`, whose *value* is what gets ranked, and a value of `(int, np.integer)` fits an `int` parameter too. `roottest/cling/function/runoverloadResolution` printed `11651121` where its reference says `11654121`, exactly one digit apart, at the call `a(0, &i)`.

## What ROOT does, and what decides it

ROOT's own `TheClass` (in `rootsrc-6.40/roottest/cling/function/TheClass.h`) declares `int a(int, int = 9)`, `int a(float, float = 9)`, `int a(int *, int *)`, `int a(float *, int)` and `int a(const char *, int)`. Each prints its own digit, so the macro's eight calls spell one eight-digit number: `11654121`. The fifth digit is `4`, from `a(int *, int *)`.

An `int *` does not convert to an `int`, so C++ has only one viable overload for that call. The dispatcher cannot use that fact as written, because `_fits` unwraps a `Cell` to the number it holds - which it must, since a `Cell` handed to a `T &` parameter is also how a reference argument arrives. What separates the two cases is the *spelling*: `&i` answers `int *` and a `T &` parameter never does.

## The rule that fixes it

`pycxx.std.objects._pointers_first` offers the arguments to the narrowing with the pointer-shaped ones first - a `Cell`, an array, a buffer or a `NullPointer`, anything whose `_argument_type` ends in `*`. Those can only bind to a pointer parameter, so one of them says which overload the call is; a bare number fits everything and decides nothing. `_typed_candidates` then walks that order instead of the argument order.

Measured on 6.40.04 and pinned in pycxx v2.11.16 by `test_an_overload_set_asks_the_argument_that_is_an_address_before_the_number`: `a(0, &i)` answers `4` and `a(-1, 3)` answers `1`, so the same set still picks the plain `a(int, int)` when no argument is an address. The roottest went DIFF to PASS with no other cling test changing status. The neighbouring rule - which overload a `const` pointer cast reaches - is `a-pointer-casts-const-chooses-its-overload.md`.

```mermaid
flowchart TD
    A["t.a(0, &i)"] --> B["_pointers_first: [1, 0]<br/>the Cell spells int *"]
    B --> C["i = 1: keep the candidates whose<br/>second parameter is int *"]
    C --> D["a(int *, int *)"]
    D --> E["i = 0: the 0 is a null pointer<br/>constant here, so nothing narrows"]
    E --> F["answers 4, as ROOT does"]
```

## Where this is easy to get wrong again

Reordering to a plain "narrow by every argument" walk brings the bug straight back, so a test that removes `_pointers_first` must fail. And a `Cell` whose `ctype` is empty answers no spelling at all, which is why `_pointers_first` drops unspelled arguments rather than ranking them: an unnamed cell must not narrow anything.
