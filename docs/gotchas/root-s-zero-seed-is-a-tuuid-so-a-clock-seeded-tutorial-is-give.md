---
title: "ROOT's zero seed is a TUUID, so a clock-seeded tutorial is given one seed on both sides"
kind: "gotcha"
summary: "`gRandom->SetSeed()` with no argument is a different stream every run; the harness gives ROOT's run and xrdroot's the same number instead."
tags: [tutorials, seeds, random, harness, flaky]
created: "2026-12-08T13:00:00.000Z"
updated: "2026-12-08T13:00:00.000Z"
---

`gRandom->SetSeed()` with no argument is a zero seed, and ROOT answers zero with a seed from a fresh `TUUID`: `TRandom3::SetSeed` fills its 624 words from a `TRandom2(0)`, whose own zero seed is the first sixteen bytes of a UUID made from the clock and the process id (`math/mathcore/src/TRandom.cxx`, `core/base/src/TUUID.cxx`). ROOT reads no environment variable and no `.rootrc` entry that could pin it, so a tutorial that seeds itself so writes different numbers every run, and `tools/tutorials` cannot compare xrdroot's run of it with ROOT's at all - `io/tree/tree121_hvector.C` differed in 99 of 102 `hpx` bins for that reason alone.

## What to do

- Put the tutorial in `tools/tutorials/clock_seeds.json` with a seed and a sentence saying why. Nothing else is pinned, and a tutorial that names its own seed is not there.
- The harness gives ROOT's run `-e '<a TRandom3 whose SetSeed(0) is that seed>'` before the macro (`harness.PINNED_SEED`), and xrdroot's run `--seed N`, which `xrdroot run` hands to `xrdroot.random.pin_clock_seed`. Neither prints anything, so neither side's stdout or working directory changes.
- The seed is part of `oracle_key`, so a ROOT run cached before the pin is never reused for a pinned one - else the comparison would still be against the clock's numbers.
- A `.py` tutorial cannot be given one this way: the pin is a C++ line before a macro, and `oracle_command` says so rather than silently comparing two different streams.
