---
title: "An array of a string class indexes to its element, not to a character of it"
kind: "discovery"
summary: "An array of a string class indexes to its element (TString opts[6]; opts[i] is a TString), where an array of char indexes to a char number; drop dims from _characters' string-class arm or hist048 breaks on myopt[i].Data()."
tags: [translator, emit-expr, tstring, char-array, hist048]
created: "2026-12-05T16:00:56.980Z"
updated: "2026-12-05T16:00:56.980Z"
---
`emit_expr._characters` decides whether `x[i]` is emitted as `char_at(x, i)` — C's `char`, a number — or as a plain Python subscript. A `char` array is held here as a `str`, so `char[7] c; c[0] == 'W'` must compare numbers and the `char_at` arm is right. An **array of a string class is not text**: `TString myopt[6] = {"1000000", …}` holds six `TString`s, so `myopt[i]` is one of them and `myopt[i].Data()` is the string's.

```text
TString s;        s[0]        -> char_at(s, 0)      an int, C's char
char name[8];     name[0]     -> char_at(name, 0)   an int
TString opts[6];  opts[i]     -> opts[i]            a TString, not a char
std::string v;    v[1]        -> char_at(v, 1)      an int
```

## The shape that broke

The string-class test was `not ctype.pointer and ctype.name in active().string_classes`, true for `TString` *and* `TString[6]`. Dropping the old `if ctype.dims: return False` guard made `myopt[i]` a `char_at(...)` — an `int` — and hist048_Graphics_candle_hist.C failed with `AttributeError: 'int' object has no attribute 'Data'`.

The rule that holds both: `ctype.is_string` (a `char*`, a one-dimensional `char` array, a `std::string`) answers a character; a string class answers one only as a single object, no pointer and no dims.

## How to check

`{ TString opts[2] = {"a", "b"}; printf("%s", opts[0].Data()); }` prints `a` and must not raise, while `{ TString s = "ulong"; s[0] == 'u' }` still prints the codes `108 o` for `s[1], s[2]` (tests/test_cint_std_strings.py).
