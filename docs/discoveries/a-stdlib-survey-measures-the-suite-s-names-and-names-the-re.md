---
title: "A stdlib survey measures the suite's std:: names: 94.9% with the engine branch, and every remaining row was probed"
kind: "discovery"
summary: "tools/stdlib_survey.py measures the suite's std:: names: 92.9% at v2.7.0, 94.9% with the ios-base-state engine branch; every remaining row was probed — one real failure (fixed), the rest name-level or by design."
tags: [pycxx, stdlib, survey, tools, gaps, ios_base, iostate]
created: "2026-12-18T23:22:15.245Z"
updated: "2026-12-18T23:26:22.390Z"
---
`tools/stdlib_survey.py` (xrdroot branch `tools/stdlib-survey`, commit `2da2604`) reads every `std::` token out of ROOT's own sources, weighs each name by how often the suite uses it, and classifies it by asking the translator's layers in their own order: the parser's typedefs and dropped patterns (`std::enable_if_t`), the type traits, `numeric_limits`, the smart-pointer aliases, the runtime's `STD` names, its `chrono`/`this_thread` objects, the call emitter's `_LIBRARY` free functions (whose `_unsupported` cases are counted as *refused* — an honest stop, not a hole), and `ROOT.std` last of all. `--min-percent` makes it a ratchet; `--list` prints any kind; `HEADERS` in the tool is the committed name→header API table that defines the denominator.

```text
ROOT sources ──rglob──▶ std:: names, weighted ──▶ in HEADERS? ──no──▶ unlisted
                                          │ yes
                                          ▼
              emit_names.STD ┐
              traits/limits   │ first layer that answers, in the
              SMART aliases   │ translator's own order
              emit_calls._LIBRARY ┐
              ROOT.std walk   ┘
                    ├── resolved / refused (_unsupported) / missing
                    └── prefix answers, leaf does not ──▶ member
```

Measured against the released pair (`origin/main` × `pycxx@v2.7.0`): 234 distinct names, 198 of the public API, **92.9% resolved**. With the engine branch `rob-c/pycxx@ios-base-state` (commit `bfd7f98`, full engine suite 732 passed) on the path: **94.9%**.

## The gap list, and what each row turned out to be

Every remaining row was probed by translating and *running* the suite's real shapes — the classification below is measured, not guessed:

| gap | verdict from running the construct |
|---|---|
| `std::ios_base::{hex,dec,basefield,fmtflags,iostate,failbit}` + `setstate`/`rdstate` | **real failure — fixed** on pycxx branch `ios-base-state` (`in.setstate(failbit)` was a dead attribute; `hex` died on `std.ios`) |
| `std::type_info` (34), `std::copy` (11), `std::function` (11), `std::transform` (4), `chrono::high_resolution_clock::time_point` (1), `std::thread::id`, `std::string::size` | **name-level only**: every suite construct using them already translates and runs — inference drops the type, iterator/inference paths answer the algorithms. A name-level "fix" cannot be pinned by a test and must not be landed (the round-111 lesson) |
| `std::swap`, `std::strcpy` | refused by their own `_LIBRARY` cases, on purpose |
| `std::ios_base::setf`/`unsetf` on the ostreams' formatting (`cmspb_orig.C`) | still open, engine work: the ostream formatting model, not the constants |

## Where fixes belong

The ios_base fix belongs in the **pycxx engine** (`pycxx/std/streams.py` — `FMTFLAGS`/`IOSTATE` with libc++'s numbers from the reference machine's `<ios>` — and `istream.setstate`/`rdstate`), then a tag bump in xrdroot's pin. Not in `pycint`'s dialect or `pyroot/stl.py`, which are for ROOT-facing spellings only. The name-level rows are parity work: land a name only with a construct that fails first.
