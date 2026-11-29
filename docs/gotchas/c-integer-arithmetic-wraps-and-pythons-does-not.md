---
title: "C++ integer arithmetic wraps; Python's does not"
kind: "gotcha"
summary: "Translated `int`/`unsigned`/`long` arithmetic must be wrapped by `i32`/`u32`/`i64`/`u64` (and compound assignments expanded), or overflows and negatives come out as Python's unbounded numbers."
tags: [pycxx, arithmetic, int, translation]
created: "2026-11-27T00:11:21.377Z"
updated: "2026-11-27T00:11:21.377Z"
---
C++ `int` arithmetic is 32-bit and wraps, and `unsigned` that goes below zero comes round to its top; Python's unbounded integers do neither. The translator therefore writes the runtime's `i32`/`u32`/`i64`/`u64` conversion around arithmetic in a fixed-width type, and folds a sum of constants instead of emitting the call.

```text
a = a + a            int      -> a = i32(a + a)          -294967296, not 4000000000
u = u + u            unsigned -> u = u32(u + u)          3705032704
v = v - 1            unsigned -> v = u32(v - 1)          4294967295, not -1
p *= 2               int      -> p = i32(p * 2)          the store and the operation
sizeof(A*) + sizeof(a)        -> 32                      folded, both are constants
```

## Where it lives

`ARITHMETIC_WRAPS` and `OVERFLOWING` in `pycxx/emit_expr.py` say which types wrap and on which operators (`+ - * <<`; `& | ^ >>` cannot overflow, and Python's `>>` is already C's arithmetic shift). `_plain_operation` writes the call, `_folded` keeps two constants a constant, and `_compound_wrap` in `emit_stmt.py` does the same for `p *= 2`, expanding it to `p = i32(p * 2)` because `i32(p *= 2)` is not Python.

The width comes from `arithmetic_result`, so `int + long` wraps at 64 bits and `short + int` computes in `int` and is narrowed again by the store: `p[0] = u16(i32(p[0] + 1))`, which is exactly what C++ does.

## What it costs

One function call per integer operation (~0.3 µs). Double arithmetic - ROOT's fill loops and fits - is untouched; the wraps only reach integral expressions. Signed overflow is undefined behaviour in C++, so matching one compiler's wrap is a choice, not a rule, but a macro that relies on it now matches `-O0` clang and `ROOTS_MACHINE`.
