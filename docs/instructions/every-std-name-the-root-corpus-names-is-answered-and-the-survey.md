---
title: "Every std:: name the ROOT corpus names is answered - and the survey reads four tables"
kind: "instruction"
summary: "The std survey reads four tables, not one: a name is provided by ROOT.std, by an emitter, by a trait, or by _WRITERS. NOT_STD holds the spellings that are not std members, each with its reason."
tags: [cppstd, std-survey, standard-library, emitters, coverage]
created: "2026-11-29T19:16:25.759Z"
updated: "2026-11-29T19:16:25.759Z"
---
`tools/std_survey.py` counts every `std::NAME` a corpus of ROOT's own sources names and asks whether a translated program has it; `--missing` is the work queue and `--ratchet tools/std_baseline.json` fails when a name grows. At the last round it read **213 names, 85 missing**; it now reads **0 missing**, and the repository's baseline is `{}` so any new gap fails.

## What "provided" means, and the three places a name comes from

A name is answered if **any** of these is true, and a round adding one must add it to the right place:

```text
  ROOT.std.<name>            a class, object or constant of the namespace    stdlib.py, streams.py,
                             (containers.py's _Namespace sets them)           containers.py
  an emitter                  std::sort, std::copy are written as a loop or  pycxx/emit_calls._LIBRARY
                             a runtime call, so ROOT.std.sort never exists    pycxx/emit_stmt._WRITERS
  a trait or typedef          std::is_same_v, std::int32_t, std::begin       pycxx/traits.py, ctype.py,
                                                                              emit_calls.FREE_ENDS
```

`provided_names()` reads all four tables. The `_WRITERS` table is the one that is easy to miss: `std::copy` and `std::transform` have been **implemented** since the translator was written and were still counted missing, because a *statement* emitter is not `_LIBRARY`.

## A name that is not the standard library's

`NOT_STD` in `tools/std_survey.py` lists the spellings the corpus writes that are *not* `std` members, each with its reason — CINT's compatibility macros (`G__CINT_DEC`), a roottest's own `#define TEST_MAP std::map`, libc++ internals (`std::__1`, `std::_Setw`), and words in comments (`std::moves`). They are reported as `not std`, never counted as gaps: a survey that counts a comment as a missing feature sends the next round chasing nothing.

## The two rules a fresh implementation breaks

- **A runtime helper the emitter writes must be re-exported twice**: `cppstd/objects.py` → `pycxx/runtime/objects.py`'s `__all__` → the star import a translation starts with. Missing the middle one is a `NameError` at run time and no test sees it.
- **A new name in `stdlib.py` shadows a builtin for that module.** `class hash` is `ROOT.std.hash`, so `hash(x)` inside `stdlib.py` became a call of the class; the module keeps `_builtin_hash = hash` at the top for its own uses.

## How to add the next one

```text
python tools/std_survey.py <corpus> --missing --top 40     # what is missing, worst first
# implement it, add it to the table that answers it, and to NOT_STD only if it is not std
pytest tests/cppstd/test_cppstd_standard_names.py          # every name asserted
python tools/std_survey.py <corpus> --json tools/std_baseline.json
```
