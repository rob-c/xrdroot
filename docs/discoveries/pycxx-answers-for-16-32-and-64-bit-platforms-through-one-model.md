---
title: "pycxx answers for 16-, 32- and 64-bit platforms through one model"
kind: "discovery"
summary: "pycxx.platform (commit 0090dd7) is the single authority for 16/32/64-bit platform models; activate() mutates the engine's tables in place, and two caches — dialect.all_typedefs and the active-model slot — must be handled or a switch answers with the old platform."
tags: [pycxx, platform, ilp32, llp64, ilp16, lp64, sizeof, numeric-limits]
created: "2026-12-19T16:55:28.933Z"
updated: "2026-12-19T16:55:28.933Z"
---
pycxx now models the platform a translation is for: `pycxx/platform.py`
is the single authority (commit `0090dd7` on `feat/platform-model`), holding a
`Model` per family — `lp64` (the reference machine), `llp64` (win64), `ilp32`,
`ilp16` — and `activate(name)` switches the whole engine's numbers. The
reference platform's answers are bit-for-bit what they were before the layer
existed; the suite runs on it unchanged, and `PYCXX_PLATFORM=ilp32` (or
`activate()` before a translation) is the only way the numbers move.

```text
PYCXX_PLATFORM=ilp32      ┌──────────── pycxx.platform ────────────┐
or platform.activate()    │ Model: pointer_bits, int_bits,          │
        │                 │   long_bits, wchar_bits, char_unsigned  │
        v                 │   integral() typedefs() dtypes()        │
 _swap(): clear + update  └───┬──────────────┬──────────────┬───────┘
 the SAME dict objects        │              │              │
   ctype.INTEGRAL/SIZES/STD_TYPEDEFS   stdlib._KINDS   sizes.POINTER/STANDARD
   infer.RANKS (rebuilt)               (numeric limits)  (pointer-shaped classes)
```

## Why the tables are mutated in place, not rebound

The engine reads its width tables as module-level dicts bound at import
(`from .ctype import INTEGRAL`) and consults them at translate time *inside
functions*. Clear-and-update on the same dict object therefore updates every
consumer without a reload; rebinding would leave each module with the dict it
imported at birth. `sizes.POINTER` is the exception that is rebound — no other
module imports it — and `sizes.rebuild()` re-derives the pointer-shaped
standard-library classes (`std::string` is three words, `unordered_map` five)
from the new platform's word.

## Two traps the switch itself set

- **`dialect.all_typedefs` is a `cached_property`** merging `STD_TYPEDEFS`
  with the dialect's own: built once under the old platform, it kept answering
  with the old spellings after a switch (`numeric_limits<size_t>` emitted the
  LP64 maximum under ILP16). `activate()` drops it from the active dialect's
  `__dict__` so the next translation rebuilds it; a dialect object cached
  under one platform must not be reused for another without that drop.
- **Set `_ACTIVE` before rebuilding** whatever reads `active()`: the first cut
  called `sizes.rebuild()` before recording the new model, so every switch
  answered with the previous platform's numbers — each activation lagged one
  platform behind.

## Verifying a refactor of measured tables

The derived tables were compared entry-by-entry against the literals they
replaced (extracted from `git show HEAD:` with an `eval` over the braced
block, since `ast.literal_eval` cannot read `np.bool_` references) before any
behaviour was trusted: identical on the reference platform, plus two harmless
added spellings. The end-to-end check is a C++ program that static-asserts its
own platform's `sizeof` and limit numbers, translated and run under each
model — `tests/test_pycxx_platforms.py` keeps it for every switch in both
directions, because a stale-cache bug shows up only on the *second* switch.
