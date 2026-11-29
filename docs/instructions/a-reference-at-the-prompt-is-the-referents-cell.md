---
title: "A reference typed at the prompt is the referent's cell, not a copy"
kind: "instruction"
summary: "A top-level `int &r = x` must alias x both ways; give the referent a cell (program.global_cells) and emit `r = x` in emit_module, not a copy of the value."
tags: [pycxx, pycint, cells, references, which]
created: "2026-11-27T02:50:37.660Z"
updated: "2026-11-27T02:50:37.660Z"
---
A reference typed at the prompt was a copy of the referent, so `int &r = x; r = 5;` left `x` at 1 where ROOT's cling leaves it at 5. The local path already aliased; the namespace-scope path did not.

## The two halves of the fix

- `pycxx/program.py::_declared_escape` (reached from `_escaping`) yields the referent of `T &r = x`, so `x` joins `program.global_cells` - a global whose address is taken - and `_predeclare_globals` gives its symbol a cell.
- `pycxx/emit_module.py::_global_reference` writes `r = x` - the referent's **cell**, not `x.value` - and marks `r`'s symbol as a cell too, so every later read goes through `.value`.

Macro-level `int &gx` at namespace scope gets the same treatment, and function-local references were already handled by `emit_vars._borrowed_variable`.

```text
internally:  x = Cell(1, 'int')      r = x        (the same Cell)
C++:         int x = 1;   int &r = x;   r = 5  =>  x == 5, and x = 7 => r == 7
```

## Also fixed in the same pass

- `gPad` is a live proxy that is false while no canvas exists; `values._pointer` now prints `nullptr` for such a value instead of an address.
- `.files` asked an unrelated `gROOT`; it now lists `gROOT.GetListOfFiles()`, the files a macro's `gROOT` has open.
- `auto a = arr` decays to `double *` (C++'s array-to-pointer conversion) instead of raising while building a second array.
