---
title: "The last standard-library names: allocator, bind, char_traits and enable_if"
kind: "instruction"
summary: "allocator, initializer_list, char_traits, bind/placeholders, the deprecated tags, ios_base, cin and enable_if are in cppstd, so the ROOT-corpus baseline is now empty."
tags: [cppstd, standard-library, allocator, bind, char-traits, enable-if, baseline]
created: "2026-11-28T14:05:06.306Z"
updated: "2026-11-28T14:05:06.306Z"
---
Every `std::` name that ROOT's own tutorials, `test/` and `roottest/` use in more than one file is now answered: `tools/std_baseline.json` regenerates **empty** (213 distinct names in the corpus, 60 still unanswered, all single-file - ROOT's own `G__CINT_*` shims, test-local `using` aliases, libc++ internals). The last batch was the standard's small utilities, and `tests/cppstd/cases/std_utility.cpp` pins them against clang++ (`4/4 cases identical`).

```mermaid
flowchart LR
  N["a std:: name in the corpus"] --> Q{"used in two files?"}
  Q -->|no| O["listed by --missing,<br/>not in the baseline"]
  Q -->|yes| R{"answered?"}
  R -->|no| B["tools/std_baseline.json<br/>the ratchet fails"]
  R -->|yes| D["nothing to do"]
  C["tests/cppstd/cases/std_utility.cpp"] --> K["clang++"] --> S{"same bytes?"}
  C --> X["xrdroot run"] --> S
```

## What the last batch added

- `cppstd/stdutil.py`: `allocator<T>` (a block of `n` empty values, `deallocate`/`construct`/`destroy`/`address`/`max_size`), `initializer_list<T>` (the braced list, `size`/`begin`/`end`), `char_traits<char>` (`length`, `compare` with and without a count, `find`, `eq`/`lt`, `copy`/`assign`, `to_char_type`/`to_int_type`, `eof`/`not_eof`), `placeholder`/`placeholders`/`bind`, `binary_function`/`unary_function` (the deprecated tags), `ios_base`'s constants, `std::cin` over empty standard input and `std::ends`.
- `cppstd/containers.py`: a template per name - `_AllocatorTemplate`, `_InitializerTemplate`, `_BasicStringTemplate` (which answers `std::string`), `_TagTemplate`, `_CharTraitsTemplate` - all in `TEMPLATES`, so the parser knows they begin an argument list, and in `_Namespace` for `ROOT.std`.
- `std::basic_string<char>` is a `std::string`: `CType.is_basic_string` makes `is_string` true for it, the interactive unit's `STRING_CLASSES`/`_is_string_class` keeps it out of a cell, and the library-return lookup falls back to `std::string`'s table so `size()` is an `unsigned long`.
- `std::enable_if_t<cond, T>` (and `enable_if<...>::type`) in a signature: `parse_types._enabled` answers the enabled type - the last type argument, or `auto` for the `::type` spelling, whose type arguments the parser does not see.
- The emitter knows `Tpl<T>::member` is an instance's member whenever `is_template(Tpl)` holds for the *standard's* templates, not only the dialect's, so `std::char_traits<char>::length("abc")` is 3 in-process as well as through `xrdroot run`.

## How to check the claim

```bash
python tools/std_survey.py rootsrc/tutorials rootsrc/test rootsrc/roottest --missing --top 20
python tools/std_survey.py rootsrc/tutorials rootsrc/test rootsrc/roottest --ratchet tools/std_baseline.json
python tools/cppdiff.py tests/cppstd/cases
```

The baseline is empty, so the ratchet only fails if a *new* name is used in two files and unanswered.
