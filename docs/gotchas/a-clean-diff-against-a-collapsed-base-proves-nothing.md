---
title: "A clean diff against a collapsed base proves nothing: read the ledger's own number"
kind: "gotcha"
summary: "cd781bc5's gSystem factory took ~240 of roottest/io's PASSes, and eight rounds measured their own areas against the collapsed tree without noticing - a set-diff only proves the rows a round touched, so an area's absolute count must be compared with the ledger's last figure too."
tags: [measurement, whole-kind-runs, baseline, ratchet, namespace, gsystem]
created: "2026-12-01T13:40:00.000Z"
updated: "2026-12-01T13:40:00.000Z"
---
On 30 November a session landed `gSystem` as a **factory** - `ROOT.gSystem` a function, with a second `TSystem` beside the one the library loader reads - and that single change took about **240 PASSes out of `roottest/root/io`** (the whole subtree reads 529 at round 187 and 290 from the next whole measurement of it, at round 197). Eight rounds worked between the two numbers, and every one of them measured honestly: each diffed its own rows against a base measured the same way, and every diff was clean. Not one noticed that the base itself had collapsed, because **a set-diff inside one round cannot see a change that happened before the round opened.**

## What the diff cannot see

A round's `--only` measurement compares its tree against its base - two states of the same collapsed trunk - so the rows it did not touch read identically broken on both sides. Round 197 even measured `roottest/root/io/*` whole for a translator change, read **290 PASS**, and called it "the base" in its own ledger row, one line after the ledger's own figure of **529** from rounds 186-187.

```text
round 186, 187      io measured whole:  529 PASS      <- the ledger's figure
    |
    |  cd781bc5 lands: gSystem becomes a factory
    v
rounds 189-197      per-area diffs, all clean          <- nothing to compare with
round 197           io measured whole:  290 PASS      <- read as "the base"
    |
    |  the repair: gSystem is the one object again
    v
round 198           io measured whole:  532 PASS       <- 241 back, 0 lost
```

The instrument that *would* have caught it - `rootsuite ratchet` over the committed baseline - never ran, because a whole-kind run takes half an hour and no round between 123 and 198 spent it. The ratchet is not decoration: it is the only check that compares today's tree with **every** PASS the project has ever banked, not just with yesterday's tree.

## What to do

- **Read an area's absolute count against the ledger's last figure for that area**, not only against the round's own base. A number that is 240 lower than the row above it in the ledger is a finding, whatever the diff says.
- **Run the ratchet on a whole-kind run** (`python -m tools.rootsuite ratchet RUN/results.json`); it is seconds, and it names every banked PASS the tree no longer produces. A `--only` run's ratchet is meaningless (`W0-158`).
- **A change to a namespace-level name** - a `g*` global, a class the runtime resolves, a module's `__all__` - is not a local change: run the whole kind that exercises it before pushing, and expect the ratchet to have an opinion.
- When the ratchet names stale rows, measure each at the round's **base** before correcting the baseline: a row the base no longer produces is the trunk's own state, and the correction carries the reason in the commit message (`W0-158`'s other half).
