---
title: "A tutorial seeded from time(0) needs ROOT's clock pinned too"
kind: "gotcha"
summary: "A tutorial seeded from time(0) needs ROOT's clock pinned as well: add it to clock_seeds.json with \"clock\": true, which passes -e '#define time(timer) SEED' and makes run --seed answer time()."
tags: [tutorials, harness, oracle, seeds, time]
created: "2026-12-08T20:44:18.152Z"
updated: "2026-12-08T20:44:18.152Z"
---
The tutorial harness compares xrdroot's stdout with a *cached* ROOT run, number by number within 1e-6, so a tutorial that takes its seed from the wall clock can never pass unless both sides are given the same clock. `--seed` alone is not enough: it pins only what `gRandom->SetSeed()` answers with a zero, which is the `-e` line `PINNED_SEED` installs for ROOT, and a macro that writes `TRandom3 rndm((Long64_t)time(0))` never asks `gRandom` anything.

```mermaid
flowchart LR
  L["clock_seeds.json<br/>hist101: seed 1234567, clock true"] --> H["harness.oracle_command"]
  L --> X["xrdroot run --seed 1234567"]
  H --> R["root -e '#define time(timer) 1234567'<br/>-e PINNED_SEED macro"]
  X --> P["random.pinned_seed()"]
  P --> C["pycint runtime c_time<br/>(adapters wins the name)"]
  R --> O["cached ROOT stdout"]
  C --> M["xrdroot stdout"]
  O --> CMP{"compared line by line, 1e-6"}
  M --> CMP
```

## How it is pinned

- `xrdroot run --seed N` answers `time(0)` with `N` too: `xrdroot.random.pinned_seed()` holds the pin, and `c_time` in `xrdroot/pycint/runtime/adapters.py` returns it in place of the engine's clock (the adapters star-import wins the name over `pycxx.runtime`, as `delete` does).
- ROOT's own run is told the same, by a macro definition run before the macro: for an entry with `"clock": true` in `tools/tutorials/clock_seeds.json`, `harness.oracle_command` prepends `-e '#define time(timer) 1234567'`. Cling keeps a macro definition from one `-e` transaction in the next, and the tutorial's own `#include <ctime>` still parses because the definition expands the declaration to a matching call.
- `oracle_key` names whether the clock is pinned as well as the seed, so a cached ROOT run is never reused across a change of pinning.

## What it buys

`hist/hist101_TH1_autobinning.C` prints ROOT's five `OBJ: TStatistic` lines, `ent: 10010` and both `TH1.Print` sums character for character, and passes; the provenance of the numbers is `tests/test_pyroot_hist_autobinning.py`, which rebuilds the same histograms from `TRandom3(1234567)`.
