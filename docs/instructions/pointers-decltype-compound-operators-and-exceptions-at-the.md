---
title: "Pointers, decltype, compound operators and exceptions at the prompt"
kind: "instruction"
summary: "Array elements and double pointers print and read correctly, decltype declares, a class's operator+= is called, and C++ exceptions carry what() and TRint's uncaught message."
tags: [pycint, pycxx, cppstd, cling, pointers, exceptions, prompt]
created: "2026-11-27T11:33:16.515Z"
updated: "2026-11-27T11:33:16.515Z"
---
Typing pointers, `decltype`, overloaded compound operators and `try`/`catch` at the live prompt turned up seven divergences from ROOT's cling; all are fixed and pinned by tests. The probes were run through `~/.local/root-oracle/bin/root -l -b` and `python -m xrdroot root -l`.

## What was wrong

- An array element printed an address: `arr[1]` of a `new int[3]` is a NumPy scalar, and `values._integer` only knew `int`/`float`/`bool`, so it fell through to `id()`. It now asks `numbers.Integral`.
- `int **pp = &pn; **pp` raised `'int' object is not subscriptable`. A scalar's address is its `Cell`, so `&pn` of a pointer *variable* is a cell **of** that cell: `cppstd.cells.pointer_cell` nests for a cell holding a number and wraps the array for one holding an array, and `emit_expr._name_address` uses it for a pointer-to-numbers name.
- `decltype(a) x = a;` declared nothing: the prompt's classifier read `decltype(...)` as a statement, so `x` became a function-local. `pycint/interactive/classify._Reader.decltype` skips the balanced parentheses.
- `v += 3` of a class defining `operator+=` raised `unsupported operand type(s) for +`: a compound assignment *expression* was emitted as `v := v + 3`. `emit_expr._compound_operator` calls the operator's Python method (`__iadd__` and its like through `operators.DUNDERS`) when the class has one.
- `sp.use_count()` printed `(int)`; cling prints `(long)` (`infer._smart_count`).
- `const_cast<int>(ci)` was accepted; clang refuses it, and so does `parse_expr._named_cast` now, worded as clang words it.
- `std::vector::at`/`std::map::at` threw Python's `IndexError`; libc++ throws `std::out_of_range("vector")` / `("map::at")`. `cppstd.objects.CppOutOfRange` (also an `IndexError`) is that exception, and `emit_names.STD_NAMES` maps the standard's exception classes to the runtime's (`CppRuntimeError`, `CppInvalidArgument`, `CppOutOfRange`, `CppException`), each with `what()`.

## Exceptions at the prompt

```text
try { throw MyErr{7}; } catch (const MyErr &e) { e.code }   binds the value (a program class or a number)
try { throw std::out_of_range("z"); } catch (...)           binds the exception, which answers what()
throw 1;            ->  Error in <TRint::HandleTermInput()>: Exception caught!
```

`emit_stmt._try` binds `caught_value(exception)` for a clause whose type is a program class, an enum or a number, and the exception itself otherwise; `Unit._failed` reports an uncaught one (`_THROWN`) with TRint's message, and `-x` ends the session on it as a failure does. GoogleTest reports name the C++ class now (`gtest.exceptions.thrown_name`), not the Python one.

## Still different

ROOT's multi-line clang diagnostics (source line and caret under the error) for the cases above, and its own broken static-member handling (`int Counter::made = 0;` at the prompt fails to JIT there, where this counts the objects correctly).
