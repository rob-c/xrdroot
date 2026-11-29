---
title: "Typing `.L` macros, `.x`'s fallback, copy construction, and std::regex/std::variant"
kind: "instruction"
summary: "`.L` functions keep their C++ types, `.x` falls back to `.L` with ROOT's warning, copy-init calls the copy constructor, CompareTo differs by argument type, and std::regex/std::variant exist."
tags: [pycint, cppstd, prompt, regex, variant, dot-l, dot-x]
created: "2026-11-27T16:00:55.289Z"
updated: "2026-11-27T16:00:55.289Z"
---
A tenth round over the live prompt against `~/.local/root-oracle/bin/root -l -b` (`/tmp/repl8`, batteries `g1`–`h16`): six more divergences, all fixed and pinned by tests. The tree round trip, `TString`/`TList`/`TMath`, `CompareTo`, copy construction and the `std::regex` run now diff clean against ROOT.

## `.L` and `.x`

```text
.L f.C          the macro runs in a translation of its own - so `sq(3)` typed after it was
                `(int) 9`, with `double sq(double)` unknown to the session
.x only.C(1)    ROOT warns and falls back to `.L` when the file declares no `only()`
```

- `Unit.known_of(spec)` translates the macro declaration-only (`declared_functions`) and keeps each function's return and parameter types in `Unit.known`; `translate_declaring(..., known=…)` puts them in `Program.known_calls`, so `infer._undeclared` types the call and `emit_calls.library_call` converts each argument with `store(param, arg)` - `sq(3)` is `(double) 9.0000000` and `sq(3) / 2` is `4.5`. `.U` drops them again (`Unit.forget_known`).
- `.x` catches `NothingToRun` (`pycxx/errors.py`, a `MacroError`) and `NoEntry` (`TypeError`) and prints ROOT's two lines - ``warning: Failed to call `only(1)` to execute the macro.`` / ``Add this function or rename the macro. Falling back to `.L`.`` - then loads the file. A macro that *ran* and failed is still reported at its line.

## Calls and copies

- A call no overload can take is refused where cling refuses it: `no matching function for call to 'other'` (`emit_calls._arity`, `_takes`), instead of Python's `TypeError` from the call. `.x` reports it as `twice.C:1:1: error: no matching function for call to 'twice'`.
- `C b = a;` calls C's copy constructor where the class declares one (`emit_calls._copy_of`/`_copies`); without one it stays `value_copy` (member-wise). `C d(a);` already did.
- `TString::CompareTo` is two functions in ROOT: against text the *sign* of the first difference (`"ab".CompareTo("cd")` is -1), against a `TString` `memcmp`'s byte difference (`"za".CompareTo(TString("ab"))` is 25). Both are implemented (`pyroot/core/strings.py::_text_compare`/`_string_compare`).

## `std::regex` and `std::variant`

- `cppstd/regex.py`: `regex` (compiled Python `re`, `icase`/`multiline` honouring the C++ flags), `match_results`/`smatch` (`size`, `str(i)`, `position(i)`, `prefix`, `suffix`, `ready`, `empty`), `sub_match`, and `regex_search`/`regex_match`/`regex_replace` with `$1`/`$&`/`$$` formats. `std.regex`, `std.smatch`, `std.regex_constants` and the three functions are wired; `RETURNED` gives `size` `unsigned long` and `str` `std::string`.
- `cppstd/variant.py`: `variant` with `index()`, `holds_alternative`, `std::get<T>`/`std::get<i>` (throwing `bad_variant_access`), choosing the alternative by the value's Python type (`alternative_of`). `std.variant` is a variable-arity template (`_VariantTemplate` in `cppstd/containers.py`).

## Still different, deliberately

- `TString`'s `ToUpper` family answers nothing, `s[0]` is `(char)` (round 9).
- libc++'s spelled-out aliases: `std::basic_string<char, …>::value_type`, `std::sub_match<…>::string_type` where this prints `std::string`.
- cling's multi-line diagnostics (source line, caret, `note:`), and clang's `input_line_N` numbering for `.x`.
- Copy/destructor output of temporaries (`push_back(P())`, arrays of objects) is not emulated: Python's objects are shared, not copied.
- `.ls` with no argument: ROOT dumps its whole cling symbol table (2 486 lines of `#define`s and ROOT's headers); this lists the current directory's keys, as for a `TFile`.
- ROOT's own `std::ref` shadowing (`auto &&ref = v;` is an error there) is not emulated.
