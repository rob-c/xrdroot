---
title: "Aggregates, class templates and guarded blocks at the prompt"
kind: "instruction"
summary: "Braced aggregates convert their members, class templates instantiate at the prompt, #ifdef blocks of statements run, and ROOT's random draws answer their own wide integer types."
tags: [pycint, pycxx, cppstd, prompt, templates, aggregates, preprocessor]
created: "2026-11-27T12:51:49.404Z"
updated: "2026-11-27T12:51:49.404Z"
---
Typing ROOT's random and fit classes, aggregates, class templates and preprocessor blocks at the live prompt turned up six divergences from ROOT's cling; all are fixed and pinned by tests. Probes ran through `~/.local/root-oracle/bin/root -l -b` and `python -m xrdroot root -l` (`TF1`, `TGraph`, `TH2`, `TMath`, `TRandom3` already matched).

## What was wrong

- `rnd.Integer(10)` echoed `(int)`; ROOT prints `(unsigned int)` - `TRandom::Integer` answers a `UInt_t`, and `Binomial` a `ULong64_t`. Both are in `pycint/dialect.py::RETURNED` now, for `TRandom` and `TRandom3` (which `gRandom` is).
- `std::stof` echoed `(double)`; it answers a `float`, which cling prints `1.25000f` (`infer.RETURNS`).
- `s.count(2)` on a `std::set` (and `m.count(k)` on a map) echoed `(int)`; a container's `count` answers its `size_type`, an `unsigned long` (`infer._container_size`).
- An *aggregate* did not convert its members: `Point{1, 2}` of two `double`s stored two ints, so `p.x + p.y` was `3` and printed `(int) 3`. The generated `__init__` now converts each argument as C++ does (`emit_classes._as_member`: `float(x)` for a `double`, `i32`/`u32`/`i64`/`u64` by width, `cstr` for a string).
- A **class template** typed at the prompt was refused with `use of undeclared identifier 'T'`: the generic class translates to Python that names `ROOT.T`, and the prompt's undeclared-name check refused it. `Translation.parameters` now carries the names a `template <...>` clause declares (`translation.template_parameters`, filled by both `translation()` and `pycint.declaring.translate_declaring`), and `Unit._check_names` skips them. `Box<int>`, `Box<double>` and `Box<std::string>` then instantiate as they do in a macro.
- A **preprocessor block of statements** typed line by line (`#ifdef TWICE` … `#else` … `#endif`) failed to parse: the block went in as typed, so its `printf(...)` sat at namespace scope. `unit._guarded` now puts each branch's statements in a function *inside that branch* and calls it there, so the branch still guards them. A block of declarations - or one mixing the two - is still taken as typed.

```text
#ifdef TWICE                    #ifdef TWICE
printf("defined\n");      -->   void xrdroot_guarded_1() { printf("defined\n"); }
#else                           int xrdroot_guarded_1_ran = (xrdroot_guarded_1(), 0);
printf("no\n");                 #else
#endif                          ... the same in the other branch ...
                                #endif
```

One printing bug came with it: a container element that is a `std::string` printed as `{ "b" }`, because the kit's `string` class is iterable and the sequence printer saw it before any text printer did. `values._printers` asks `_text` before `_is_sequence` now - after `TString`, which keeps its own `"123ABC"[6]` spelling.

## Still different

cling's diagnostics (the source line, caret and `note:` lines under an error, e.g. `use '=' to turn this equality comparison into an assignment`), and the spelled-out `std::basic_string<…>` / `std::vector<…>::value_type` types where this prints the alias (`std::string`).
