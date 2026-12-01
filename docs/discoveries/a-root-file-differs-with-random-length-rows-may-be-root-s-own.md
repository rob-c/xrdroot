---
title: "A \"ROOT file differs\" with random-length rows may be ROOT's own nondeterminism"
kind: "discovery"
summary: "ntpl007/009/010's \"ROOT file differs\" DIFFs are TUUID-seeded randomness plus thread interleaving — ROOT's own runs differ, so they belong in flaky.json, not the writer's bugs."
tags: [rntuple, flaky, setseed, tuuid, record-flaky]
created: "2026-12-01T12:19:48.891Z"
updated: "2026-12-01T12:19:48.891Z"
---
Three RNTuple tutorials (`io/ntuple/ntpl007_mtFill.C`, `ntpl009_parallelWriter.C`, `ntpl010_skim.C`) showed as "ROOT file differs" with thousands of row-length mismatches — as if xrdroot's RNTuple writer were wrong. It is not: the tutorials generate their rows from randomness with no seed. `TRandom3::SetSeed()` (and `gRandom->SetSeed()`) with no argument draws a fresh per-process seed, and the two thread examples add a mutex's interleaving and an atomic's race on top. ROOT's own runs differ — the same tutorial wrote 7.1 MB one run and 6.0 MB the next, verified on the oracle.

## What to do

Before chasing a "ROOT file differs" DIFF whose rows are RVecs of random lengths, check the generator: if the tutorial seeds with `SetSeed()` (no argument) or interleaves threads, record it with `python -m tools.tutorials record-flaky --index tools/tutorials/flaky.json PATH --runs 3` and let the harness answer FLAKY with the draw. The machinery proves the variance empirically — it only records a tutorial after seeing two oracle runs that differ.

```text
"ROOT file differs", rows of random lengths
        |
   read the tutorial's generator
        |
   SetSeed() / threads?
   |             \
   yes: record-flaky   no: keep digging (real writer DIFF)
   |             \
   FLAKY, draw recorded   fix the writer
```

The recorded `draw` in `flaky.json` may be prose stating the cause rather than a quoted line; several existing entries already are. "a different file" (what the machinery says when only the file differs) is true but tells the next reader nothing.
