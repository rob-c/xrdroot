---
title: "Loading objects follows the platform: cache keys, npos snapshots and container storage"
kind: "discovery"
summary: "Loading under a platform model: the cache key now carries the platform (an LP64-folded translation never loads for ILP32), and activate() rebinds the runtime's npos snapshots and swaps containers.NUMBERS so storage, reinterpret views and string arithmetic follow the switch."
tags: [pycxx, platform, loading, cache-key, npos, containers, reinterpret-cast, star-import]
created: "2026-12-19T17:07:36.794Z"
updated: "2026-12-19T17:07:36.794Z"
---
Loading objects under a platform model is a different job from sizing them:
the runtime reads state that was bound when the process started, and a
translate-time cache serves files written earlier. Both now follow
`pycxx.platform.activate()` (commits `0090dd7`, `7395741` on
`feat/platform-model`), and two snapshots that did not follow it were found
the hard way — by running a translated probe under a *second* activation, not
a fresh process, which is the only way either shows.

```text
a translated program's world        bound at process import   must be rebound on activate
─────────────────────────────────────────────────────────────────────────────────────
from pycxx.runtime import *   ──►   runtime.npos              runtime.npos = strings.npos
                                     runtime.strings.npos        (and strings.npos itself)
std::vector<long> storage      ──►   containers.NUMBERS       swapped in place (dtypes)
reinterpret_cast<long*> view   ──►   containers.NUMBERS       same table, same swap
std::string::npos arithmetic   ──►   strings._SIZE_T         rebound (a plain module int)
~/.cache/xrdroot/cint/*.json   ──►   cache.key(...)           platform name ADDED to the key
```

## The cache: one platform's translation must never load for another

`cache.key` hashed the translator's own source, the dialect and the program
— but not the platform, so an LP64-folded translation (its `sizeof` and
numeric-limit constants baked in) would have been served verbatim to a
`PYCXX_PLATFORM=ilp32` process. The platform's name is part of the key now:
save under LP64, load under ILP32 answers `None`, load back under LP64
answers the translation (tested in `tests/test_pycxx_platforms.py`).

## The star-import snapshot

The emitted program starts with `from pycxx.runtime import *`, and the runtime
package binds `npos` through two star-imports (`runtime/__init__.py` ←
`runtime/strings.py` ← `std/strings.py`). None of those re-reads anything, so
`std::string::npos` in a translated program kept the LP64 value after
`activate("ilp32")`. `activate()` rebinds both runtime attributes; a module
that star-imported *before* the switch keeps the old value, which is the same
licence a C++ program compiled for one platform has.

## Container stores wrap; numpy raises

A store of a wider Python int into a narrower platform's element
(`v.push_back(3000000000)` into an ILP32 `vector<long>`) raised numpy's
`OverflowError` where C++ wraps. The numeric vector's store chokepoint
(`_stored`) now wraps to the element's width, with the bounds precomputed per
instance (`_bounds`) since `push_back` is a hot fill path — floats still
truncate toward zero on conversion as C++ does. Out-of-range stores through a
`reinterpreted` view remain numpy's own behaviour, as they were.

## A test that codified the gap

`reinterpreted(block, "wchar_t") is block` asserted the hand-back — but the
emit layer excludes only the plain char spellings from reinterpretation
(`CType.is_char`), so it has always *emitted* `reinterpreted(x, 'wchar_t')`
for `reinterpret_cast<wchar_t*>`, and the runtime silently ignored it. The
storage table now carries the wide characters, runtime and emitter agree, and
the test asserts the reinterpretation instead.

## The discipline that found the bugs

Every layer was verified by translating a C++ probe that checks its own
numbers (`static_assert(sizeof...)`, `v[0] == wrapped`, `npos + 1 == 0`) and
running it under each platform, in one process, switching *back and forth* —
`tests/test_pycxx_platforms.py` keeps that battery. Two probe failures were
the probe's own errors (ILP16's `long` is 32 bits; LLP64's too) — always read
the model table before trusting a failing expectation.
